"""GitHub activity fetching for Repo Pet (Slice A, core).

Three real data sources, per ``CONTRACT.md``:

* GraphQL ``contributionsCollection(from, to)`` over the trailing 365
  calendar days (ending today, UTC) for commit / opened-PR / review /
  opened-issue totals plus the contribution calendar.  The recent
  figures (``commits_7d``, ``commits_28d``, ``active_days_28d``,
  ``last_active_date``, ``days_since_active``) derive from calendar
  days, so despite their names the ``commits_*d`` figures are
  GitHub-reported *contribution* counts per day, summed over the
  window -- that is what the calendar exposes.
* GraphQL ``search(type: ISSUE)`` ``issueCount`` for merged PRs and
  closed issues authored in the same window (the contributions
  collection has no merged/closed totals).
* REST ``GET /users/{username}/events/public`` for the feeding log
  (pushes, merged PRs, closed issues; newest first, max 30).

The token is passed in by the caller (which reads ``GITHUB_TOKEN`` from
the environment); it is only ever placed in the ``Authorization``
header, never logged and never included in error messages.  A falsy
token performs unauthenticated requests (public data, lower rate
limit).  Only :mod:`urllib` from the standard library is used.

Parsing is split into pure functions (:func:`parse_contributions`,
:func:`parse_events`) so it is fully testable without the network.
"""

from __future__ import annotations

import json
import re
import urllib.error
import urllib.parse
import urllib.request
from datetime import date, datetime, timedelta, timezone
from typing import Any, Callable, Dict, List, Mapping, Optional, Sequence

__all__ = [
    "ActivityError",
    "fetch_activity",
    "parse_contributions",
    "parse_events",
]

_GRAPHQL_URL = "https://api.github.com/graphql"
_REST_BASE = "https://api.github.com"
_USER_AGENT = "repo-pet (GeltraxGT/repo-pet)"
_API_VERSION = "2022-11-28"
_TIMEOUT_SECONDS = 30

# Trailing window: 365 calendar days ending today (UTC), inclusive.
_WINDOW_DAYS = 365
# When no active day exists inside the window, days_since_active is
# reported as the window length (a floor: the true value is >= 365 or
# the user has never been active -- the calendar cannot distinguish).
_DAYS_SINCE_ACTIVE_CAP = _WINDOW_DAYS

_FEEDING_LOG_MAX = 30
_EVENTS_PER_PAGE = 100
_EVENTS_MAX_PAGES = 3
_LABEL_TITLE_MAX = 80

# GitHub login rules: alphanumeric or single hyphens, no leading/trailing
# hyphen, max 39 chars.  Validating also keeps the search query safe.
_USERNAME_RE = re.compile(r"^[A-Za-z0-9](?:[A-Za-z0-9-]{0,37}[A-Za-z0-9])?$")

_GRAPHQL_QUERY = """
query RepoPetActivity(
  $login: String!
  $from: DateTime!
  $to: DateTime!
  $mergedQuery: String!
  $closedQuery: String!
) {
  user(login: $login) {
    contributionsCollection(from: $from, to: $to) {
      totalCommitContributions
      totalPullRequestContributions
      totalPullRequestReviewContributions
      totalIssueContributions
      contributionCalendar {
        totalContributions
        weeks {
          contributionDays {
            date
            contributionCount
          }
        }
      }
    }
  }
  mergedPullRequests: search(query: $mergedQuery, type: ISSUE, first: 0) {
    issueCount
  }
  closedIssues: search(query: $closedQuery, type: ISSUE, first: 0) {
    issueCount
  }
}
""".strip()


class ActivityError(Exception):
    """Raised when GitHub activity cannot be fetched or parsed.

    Messages never contain the API token.
    """


# ---------------------------------------------------------------------------
# Pure parsing: contributions
# ---------------------------------------------------------------------------


def _as_int(value: Any) -> int:
    """Best-effort non-negative int from an API payload value."""
    if isinstance(value, bool) or value is None:
        return 0
    try:
        return max(0, int(value))
    except (TypeError, ValueError):
        return 0


def _calendar_days(collection: Mapping[str, Any]) -> List[Dict[str, Any]]:
    """Flatten ``contributionCalendar.weeks[].contributionDays[]``."""
    calendar = collection.get("contributionCalendar") or {}
    days: List[Dict[str, Any]] = []
    for week in calendar.get("weeks") or []:
        if not isinstance(week, Mapping):
            continue
        for day in week.get("contributionDays") or []:
            if isinstance(day, Mapping) and day.get("date"):
                days.append(day)
    return days


def _recent_from_calendar(
    days: Sequence[Mapping[str, Any]], today: date
) -> Dict[str, Any]:
    """Derive recent-activity figures from contribution-calendar days.

    Windows are inclusive calendar-day ranges ending ``today``:
    7d = today-6..today, 28d = today-27..today.  Days after ``today``
    (calendar padding) and days before the trailing-365-day window are
    ignored.
    """
    window_start = today - timedelta(days=_WINDOW_DAYS - 1)
    start_7d = today - timedelta(days=6)
    start_28d = today - timedelta(days=27)

    commits_7d = 0
    commits_28d = 0
    active_days_28d = 0
    last_active: Optional[date] = None

    for day in days:
        try:
            day_date = date.fromisoformat(str(day.get("date")))
        except ValueError:
            continue
        if day_date > today or day_date < window_start:
            continue
        count = _as_int(day.get("contributionCount"))
        if day_date >= start_28d:
            commits_28d += count
            if count > 0:
                active_days_28d += 1
            if day_date >= start_7d:
                commits_7d += count
        if count > 0 and (last_active is None or day_date > last_active):
            last_active = day_date

    if last_active is None:
        last_active_date = None
        days_since_active = _DAYS_SINCE_ACTIVE_CAP
    else:
        last_active_date = last_active.isoformat()
        days_since_active = (today - last_active).days

    return {
        "commits_7d": commits_7d,
        "commits_28d": commits_28d,
        "active_days_28d": active_days_28d,
        "last_active_date": last_active_date,
        "days_since_active": days_since_active,
    }


def parse_contributions(payload: Mapping[str, Any], today: date) -> Dict[str, Any]:
    """Parse a GraphQL activity payload into ``{"totals", "recent"}``.

    ``payload`` may be the full GraphQL envelope (``{"data": {...}}``)
    or the inner ``data`` mapping.  ``today`` is the injected UTC date
    the trailing windows end on.  Merged-PR / closed-issue totals come
    from the ``mergedPullRequests`` / ``closedIssues`` search aliases
    and default to 0 when absent.

    Raises :class:`ActivityError` on GraphQL errors or a missing user.
    """
    if not isinstance(payload, Mapping):
        raise ActivityError("GitHub GraphQL response was not a JSON object")

    errors = payload.get("errors")
    if errors:
        messages = [
            str(error.get("message", "unknown error"))
            for error in errors
            if isinstance(error, Mapping)
        ]
        raise ActivityError(
            "GitHub GraphQL error: " + ("; ".join(messages) or "unknown error")
        )

    data = payload.get("data", payload)
    if not isinstance(data, Mapping):
        raise ActivityError("GitHub GraphQL response had no data object")

    user = data.get("user")
    if not isinstance(user, Mapping):
        raise ActivityError("GitHub user not found in GraphQL response")
    collection = user.get("contributionsCollection")
    if not isinstance(collection, Mapping):
        raise ActivityError("GraphQL response had no contributionsCollection")

    days = _calendar_days(collection)
    calendar = collection.get("contributionCalendar") or {}
    if isinstance(calendar, Mapping) and calendar.get("totalContributions") is not None:
        contributions_12m = _as_int(calendar.get("totalContributions"))
    else:
        contributions_12m = sum(_as_int(day.get("contributionCount")) for day in days)

    def _search_count(alias: str) -> int:
        node = data.get(alias)
        if isinstance(node, Mapping):
            return _as_int(node.get("issueCount"))
        return 0

    totals = {
        "commits_12m": _as_int(collection.get("totalCommitContributions")),
        "pull_requests_opened_12m": _as_int(
            collection.get("totalPullRequestContributions")
        ),
        "pull_requests_merged_12m": _search_count("mergedPullRequests"),
        "reviews_12m": _as_int(collection.get("totalPullRequestReviewContributions")),
        "issues_opened_12m": _as_int(collection.get("totalIssueContributions")),
        "issues_closed_12m": _search_count("closedIssues"),
        "contributions_12m": contributions_12m,
    }
    return {"totals": totals, "recent": _recent_from_calendar(days, today)}


# ---------------------------------------------------------------------------
# Pure parsing: public events -> feeding log
# ---------------------------------------------------------------------------


def _truncate(text: str, limit: int = _LABEL_TITLE_MAX) -> str:
    text = " ".join(str(text).split())
    if len(text) <= limit:
        return text
    return text[: limit - 1].rstrip() + "…"


def _repo_name(event: Mapping[str, Any]) -> str:
    repo = event.get("repo")
    if isinstance(repo, Mapping) and repo.get("name"):
        return str(repo["name"])
    return "unknown repository"


def _push_entry(event: Mapping[str, Any]) -> Optional[Dict[str, Any]]:
    payload = event.get("payload") or {}
    commits = payload.get("commits") or []
    if "distinct_size" in payload or "size" in payload:
        # Distinct commits preferred (re-pushed duplicates should not
        # double-feed); an explicit zero means no feeding, even if a
        # stale commits array is present.
        count = _as_int(payload.get("distinct_size")) or _as_int(
            payload.get("size")
        )
    else:
        count = len(commits) if isinstance(commits, list) else 0
    if count == 0:
        return None
    noun = "commit" if count == 1 else "commits"
    label = f"Pushed {count} {noun} to {_repo_name(event)}"
    if isinstance(commits, list) and commits:
        first = commits[0]
        if isinstance(first, Mapping) and first.get("message"):
            message = _truncate(str(first["message"]).splitlines()[0])
            if message:
                label = f"{label}: {message}"
    return {
        "date": str(event.get("created_at")),
        "kind": "commit",
        "label": label,
        "count": count,
    }


def _merged_pr_entry(event: Mapping[str, Any]) -> Optional[Dict[str, Any]]:
    payload = event.get("payload") or {}
    if payload.get("action") != "closed":
        return None
    pull_request = payload.get("pull_request") or {}
    if not isinstance(pull_request, Mapping):
        return None
    if not (pull_request.get("merged") or pull_request.get("merged_at")):
        return None
    number = pull_request.get("number", payload.get("number"))
    label = f"Merged PR #{number} in {_repo_name(event)}"
    if pull_request.get("title"):
        label = f"{label}: {_truncate(str(pull_request['title']))}"
    return {
        "date": str(event.get("created_at")),
        "kind": "merged_pr",
        "label": label,
        "count": 1,
    }


def _closed_issue_entry(event: Mapping[str, Any]) -> Optional[Dict[str, Any]]:
    payload = event.get("payload") or {}
    if payload.get("action") != "closed":
        return None
    issue = payload.get("issue") or {}
    if not isinstance(issue, Mapping):
        return None
    # IssuesEvent also fires for pull requests in some payloads; a
    # closed PR belongs to the merged_pr kind, never closed_issue.
    if issue.get("pull_request"):
        return None
    label = f"Closed issue #{issue.get('number')} in {_repo_name(event)}"
    if issue.get("title"):
        label = f"{label}: {_truncate(str(issue['title']))}"
    return {
        "date": str(event.get("created_at")),
        "kind": "closed_issue",
        "label": label,
        "count": 1,
    }


_EVENT_PARSERS = {
    "PushEvent": _push_entry,
    "PullRequestEvent": _merged_pr_entry,
    "IssuesEvent": _closed_issue_entry,
}


def parse_events(events: Sequence[Any]) -> List[Dict[str, Any]]:
    """Parse REST public events into feeding-log entries.

    Only real feeding events are kept: pushes (``commit``, with the
    pushed commit count), merged PRs (``merged_pr``) and closed issues
    (``closed_issue``).  Everything else -- opened PRs/issues, stars,
    forks, reviews, unmerged PR closes -- is ignored.  Entries are
    newest first (stable for equal timestamps) and capped at 30.
    Malformed events are skipped rather than raising.
    """
    entries: List[Dict[str, Any]] = []
    for event in events or []:
        if not isinstance(event, Mapping):
            continue
        parser = _EVENT_PARSERS.get(str(event.get("type")))
        if parser is None or not event.get("created_at"):
            continue
        entry = parser(event)
        if entry is not None:
            entries.append(entry)
    entries.sort(key=lambda item: item["date"], reverse=True)
    return entries[:_FEEDING_LOG_MAX]


# ---------------------------------------------------------------------------
# Fetching (urllib only; token from the caller, never logged)
# ---------------------------------------------------------------------------

# An opener takes (request, timeout) and returns a response context
# manager whose read() yields bytes -- urllib.request.urlopen's shape.
_Opener = Callable[..., Any]


def _request_json(
    url: str,
    token: Optional[str],
    opener: _Opener,
    body: Optional[Mapping[str, Any]] = None,
) -> Any:
    headers = {
        "Accept": "application/vnd.github+json",
        "X-GitHub-Api-Version": _API_VERSION,
        "User-Agent": _USER_AGENT,
    }
    if token:
        headers["Authorization"] = f"Bearer {token}"
    data = None
    if body is not None:
        data = json.dumps(body).encode("utf-8")
        headers["Content-Type"] = "application/json"
    request = urllib.request.Request(url, data=data, headers=headers)

    try:
        with opener(request, timeout=_TIMEOUT_SECONDS) as response:
            raw = response.read()
    except urllib.error.HTTPError as exc:
        detail = ""
        try:
            parsed = json.loads(exc.read().decode("utf-8", "replace"))
            if isinstance(parsed, Mapping) and parsed.get("message"):
                detail = f": {_truncate(str(parsed['message']), 200)}"
        except Exception:
            pass
        raise ActivityError(
            f"GitHub API request failed with HTTP {exc.code}{detail}"
        ) from None
    except urllib.error.URLError as exc:
        raise ActivityError(f"GitHub API request failed: {exc.reason}") from None

    try:
        return json.loads(raw.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError):
        raise ActivityError("GitHub API returned invalid JSON") from None


def _normalise_now(now: Any) -> datetime:
    """Normalise the injected ``now`` to an aware UTC ``datetime``."""
    if isinstance(now, datetime):
        moment = now
    elif isinstance(now, date):
        moment = datetime(now.year, now.month, now.day)
    else:
        raise ValueError(
            f"now must be a datetime or date, got {type(now).__name__}"
        )
    if moment.tzinfo is None:
        return moment.replace(tzinfo=timezone.utc)
    return moment.astimezone(timezone.utc)


def fetch_activity(
    token: Optional[str],
    username: str,
    now: Any,
    *,
    _opener: Optional[_Opener] = None,
) -> Dict[str, Any]:
    """Fetch real GitHub activity for ``username`` as of ``now``.

    Returns ``{"totals": ..., "recent": ..., "feeding_log": ...}`` in
    the contract shapes, ready for :func:`pet.model.build_state`.
    ``now`` is injected (``datetime`` or ``date``, UTC assumed when
    naive) so the trailing-365-day window is deterministic in tests.
    ``token`` comes from the caller (``GITHUB_TOKEN`` env); a falsy
    token means unauthenticated public requests.  The token is never
    logged or included in errors.

    Raises :class:`ActivityError` on API/transport/parse failures and
    ``ValueError`` on an invalid username or ``now``.
    """
    if not username or not _USERNAME_RE.match(username):
        raise ValueError(f"invalid GitHub username: {username!r}")
    opener = _opener or urllib.request.urlopen
    moment = _normalise_now(now)
    today = moment.date()
    window_start = today - timedelta(days=_WINDOW_DAYS - 1)

    graphql_payload = _request_json(
        _GRAPHQL_URL,
        token,
        opener,
        body={
            "query": _GRAPHQL_QUERY,
            "variables": {
                "login": username,
                "from": f"{window_start.isoformat()}T00:00:00Z",
                "to": moment.strftime("%Y-%m-%dT%H:%M:%SZ"),
                "mergedQuery": (
                    f"author:{username} type:pr is:merged "
                    f"merged:{window_start.isoformat()}..{today.isoformat()}"
                ),
                "closedQuery": (
                    f"author:{username} type:issue is:closed "
                    f"closed:{window_start.isoformat()}..{today.isoformat()}"
                ),
            },
        },
    )
    parsed = parse_contributions(graphql_payload, today)

    # Public events: page until we have a full feeding log, the feed
    # runs out, or the page cap is hit (the API only retains ~90 days).
    raw_events: List[Any] = []
    feeding_log: List[Dict[str, Any]] = []
    quoted = urllib.parse.quote(username, safe="")
    for page in range(1, _EVENTS_MAX_PAGES + 1):
        url = (
            f"{_REST_BASE}/users/{quoted}/events/public"
            f"?per_page={_EVENTS_PER_PAGE}&page={page}"
        )
        page_events = _request_json(url, token, opener)
        if not isinstance(page_events, list):
            raise ActivityError("GitHub public-events response was not a list")
        raw_events.extend(page_events)
        feeding_log = parse_events(raw_events)
        if len(feeding_log) >= _FEEDING_LOG_MAX or len(page_events) < _EVENTS_PER_PAGE:
            break

    return {
        "totals": parsed["totals"],
        "recent": parsed["recent"],
        "feeding_log": feeding_log,
    }
