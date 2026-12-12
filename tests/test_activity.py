"""Tests for pet.activity -- pure parsing, no network.

fetch_activity is exercised through an injected fake opener, so the
suite never touches the network or a real token.
"""

import io
import json
import unittest
import urllib.error
from datetime import date, datetime, timezone

from pet.activity import (
    ActivityError,
    fetch_activity,
    parse_contributions,
    parse_events,
)

TODAY = date(2026, 12, 12)


def calendar_payload(days, **collection_overrides):
    """Build a GraphQL envelope with one week holding ``days``.

    ``days`` is a list of (iso_date, contribution_count).
    """
    collection = {
        "totalCommitContributions": 500,
        "totalPullRequestContributions": 40,
        "totalPullRequestReviewContributions": 10,
        "totalIssueContributions": 12,
        "contributionCalendar": {
            "totalContributions": 601,
            "weeks": [
                {
                    "contributionDays": [
                        {"date": day, "contributionCount": count}
                        for day, count in days
                    ]
                }
            ],
        },
    }
    collection.update(collection_overrides)
    return {
        "data": {
            "user": {"contributionsCollection": collection},
            "mergedPullRequests": {"issueCount": 30},
            "closedIssues": {"issueCount": 9},
        }
    }


class TestParseContributions(unittest.TestCase):
    def test_totals_mapping(self):
        parsed = parse_contributions(calendar_payload([]), TODAY)
        self.assertEqual(
            parsed["totals"],
            {
                "commits_12m": 500,
                "pull_requests_opened_12m": 40,
                "pull_requests_merged_12m": 30,
                "reviews_12m": 10,
                "issues_opened_12m": 12,
                "issues_closed_12m": 9,
                "contributions_12m": 601,
            },
        )

    def test_accepts_inner_data_mapping(self):
        payload = calendar_payload([])
        parsed = parse_contributions(payload["data"], TODAY)
        self.assertEqual(parsed["totals"]["commits_12m"], 500)

    def test_recent_windows(self):
        # TODAY = 2026-12-12. 7d window: 12-06..12-12.
        # 28d window: 11-15..12-12.
        days = [
            ("2026-12-12", 3),   # today: in both windows
            ("2026-12-06", 2),   # 6 days ago: in both (7d edge)
            ("2026-12-05", 4),   # 7 days ago: 28d only
            ("2026-11-15", 1),   # 27 days ago: 28d edge
            ("2026-11-14", 5),   # 28 days ago: neither window
            ("2026-11-20", 0),   # inactive day inside 28d
            ("2026-06-01", 7),   # old but inside 365d window
        ]
        recent = parse_contributions(calendar_payload(days), TODAY)["recent"]
        self.assertEqual(recent["commits_7d"], 3 + 2)
        self.assertEqual(recent["commits_28d"], 3 + 2 + 4 + 1)
        self.assertEqual(recent["active_days_28d"], 4)
        self.assertEqual(recent["last_active_date"], "2026-12-12")
        self.assertEqual(recent["days_since_active"], 0)

    def test_last_active_and_days_since(self):
        days = [("2026-12-09", 2), ("2026-12-12", 0)]
        recent = parse_contributions(calendar_payload(days), TODAY)["recent"]
        self.assertEqual(recent["last_active_date"], "2026-12-09")
        self.assertEqual(recent["days_since_active"], 3)
        self.assertEqual(recent["commits_7d"], 2)
        self.assertEqual(recent["active_days_28d"], 1)

    def test_future_and_pre_window_days_ignored(self):
        days = [
            ("2026-12-13", 9),   # future calendar padding
            ("2025-12-12", 9),   # before trailing-365d window start
            ("2025-12-13", 1),   # window start (today - 364)
        ]
        recent = parse_contributions(calendar_payload(days), TODAY)["recent"]
        self.assertEqual(recent["last_active_date"], "2025-12-13")
        self.assertEqual(recent["days_since_active"], 364)
        self.assertEqual(recent["commits_28d"], 0)

    def test_no_activity_in_window(self):
        days = [("2026-12-12", 0), ("2026-12-01", 0)]
        recent = parse_contributions(calendar_payload(days), TODAY)["recent"]
        self.assertIsNone(recent["last_active_date"])
        self.assertEqual(recent["days_since_active"], 365)
        self.assertEqual(recent["commits_7d"], 0)
        self.assertEqual(recent["active_days_28d"], 0)

    def test_contributions_fallback_sums_calendar(self):
        payload = calendar_payload([("2026-12-12", 3), ("2026-12-11", 4)])
        calendar = payload["data"]["user"]["contributionsCollection"][
            "contributionCalendar"
        ]
        del calendar["totalContributions"]
        parsed = parse_contributions(payload, TODAY)
        self.assertEqual(parsed["totals"]["contributions_12m"], 7)

    def test_missing_search_aliases_default_zero(self):
        payload = calendar_payload([])
        del payload["data"]["mergedPullRequests"]
        del payload["data"]["closedIssues"]
        parsed = parse_contributions(payload, TODAY)
        self.assertEqual(parsed["totals"]["pull_requests_merged_12m"], 0)
        self.assertEqual(parsed["totals"]["issues_closed_12m"], 0)

    def test_graphql_errors_raise(self):
        payload = {"errors": [{"message": "Field 'x' doesn't exist"}]}
        with self.assertRaises(ActivityError) as ctx:
            parse_contributions(payload, TODAY)
        self.assertIn("doesn't exist", str(ctx.exception))

    def test_missing_user_raises(self):
        with self.assertRaises(ActivityError):
            parse_contributions({"data": {"user": None}}, TODAY)


def push_event(created_at, repo="GeltraxGT/repo-pet", size=3, message="feat: pet"):
    return {
        "type": "PushEvent",
        "created_at": created_at,
        "repo": {"name": repo},
        "payload": {
            "size": size,
            "distinct_size": size,
            "commits": [{"message": message}],
        },
    }


def pr_event(created_at, action="closed", merged=True, number=7, title="Add pet"):
    return {
        "type": "PullRequestEvent",
        "created_at": created_at,
        "repo": {"name": "GeltraxGT/repo-pet"},
        "payload": {
            "action": action,
            "number": number,
            "pull_request": {
                "number": number,
                "title": title,
                "merged": merged,
                "merged_at": created_at if merged else None,
            },
        },
    }


def issue_event(created_at, action="closed", number=3, title="Pet is hungry"):
    return {
        "type": "IssuesEvent",
        "created_at": created_at,
        "repo": {"name": "GeltraxGT/repo-pet"},
        "payload": {
            "action": action,
            "issue": {"number": number, "title": title},
        },
    }


class TestParseEvents(unittest.TestCase):
    def test_kinds_and_labels(self):
        events = [
            push_event("2026-12-12T10:00:00Z", size=3),
            pr_event("2026-12-11T10:00:00Z"),
            issue_event("2026-12-10T10:00:00Z"),
        ]
        log = parse_events(events)
        self.assertEqual(
            [entry["kind"] for entry in log],
            ["commit", "merged_pr", "closed_issue"],
        )
        self.assertEqual(log[0]["count"], 3)
        self.assertEqual(
            log[0]["label"],
            "Pushed 3 commits to GeltraxGT/repo-pet: feat: pet",
        )
        self.assertEqual(log[1]["label"], "Merged PR #7 in GeltraxGT/repo-pet: Add pet")
        self.assertEqual(log[1]["count"], 1)
        self.assertEqual(
            log[2]["label"], "Closed issue #3 in GeltraxGT/repo-pet: Pet is hungry"
        )

    def test_singular_commit_and_distinct_size_preferred(self):
        event = push_event("2026-12-12T10:00:00Z", size=5)
        event["payload"]["distinct_size"] = 1
        log = parse_events([event])
        self.assertEqual(log[0]["count"], 1)
        self.assertIn("Pushed 1 commit to", log[0]["label"])

    def test_non_feeding_events_ignored(self):
        events = [
            pr_event("2026-12-12T10:00:00Z", action="opened"),
            pr_event("2026-12-12T09:00:00Z", action="closed", merged=False),
            issue_event("2026-12-12T08:00:00Z", action="opened"),
            {"type": "WatchEvent", "created_at": "2026-12-12T07:00:00Z",
             "repo": {"name": "GeltraxGT/repo-pet"}, "payload": {}},
            {"type": "PullRequestReviewEvent",
             "created_at": "2026-12-12T06:00:00Z",
             "repo": {"name": "GeltraxGT/repo-pet"}, "payload": {}},
            push_event("2026-12-12T05:00:00Z", size=0),
        ]
        self.assertEqual(parse_events(events), [])

    def test_newest_first_ordering(self):
        events = [
            issue_event("2026-12-10T10:00:00Z"),
            push_event("2026-12-12T10:00:00Z"),
            pr_event("2026-12-11T10:00:00Z"),
        ]
        log = parse_events(events)
        self.assertEqual(
            [entry["date"] for entry in log],
            [
                "2026-12-12T10:00:00Z",
                "2026-12-11T10:00:00Z",
                "2026-12-10T10:00:00Z",
            ],
        )

    def test_capped_at_30(self):
        events = [
            push_event(f"2026-12-{(index % 28) + 1:02d}T{index % 24:02d}:00:00Z")
            for index in range(45)
        ]
        log = parse_events(events)
        self.assertEqual(len(log), 30)
        dates = [entry["date"] for entry in log]
        self.assertEqual(dates, sorted(dates, reverse=True))

    def test_malformed_events_skipped(self):
        events = [
            None,
            "not-a-dict",
            {"type": "PushEvent"},  # no created_at
            {"type": "PushEvent", "created_at": "2026-12-12T10:00:00Z",
             "payload": {}},  # no repo, no commits -> skipped (count 0)
            push_event("2026-12-12T09:00:00Z", size=2),
        ]
        log = parse_events(events)
        self.assertEqual(len(log), 1)
        self.assertEqual(log[0]["count"], 2)

    def test_empty_input(self):
        self.assertEqual(parse_events([]), [])
        self.assertEqual(parse_events(None), [])

    def test_determinism_same_input_twice_equal(self):
        events = [push_event("2026-12-12T10:00:00Z"), pr_event("2026-12-11T10:00:00Z")]
        self.assertEqual(parse_events(events), parse_events(events))


class FakeResponse(io.BytesIO):
    def __enter__(self):
        return self

    def __exit__(self, *exc):
        self.close()
        return False


class FakeOpener:
    """Records requests and serves queued JSON payloads by URL match."""

    def __init__(self, graphql_payload, event_pages):
        self.graphql_payload = graphql_payload
        self.event_pages = list(event_pages)
        self.requests = []

    def __call__(self, request, timeout=None):
        self.requests.append(request)
        if request.full_url.endswith("/graphql"):
            payload = self.graphql_payload
        else:
            payload = self.event_pages.pop(0) if self.event_pages else []
        return FakeResponse(json.dumps(payload).encode("utf-8"))


class TestFetchActivity(unittest.TestCase):
    NOW = datetime(2026, 12, 12, 12, 0, 0, tzinfo=timezone.utc)

    def test_fetch_combines_sources(self):
        opener = FakeOpener(
            calendar_payload([("2026-12-12", 3)]),
            [[push_event("2026-12-12T10:00:00Z", size=2)]],
        )
        result = fetch_activity("secret-token", "GeltraxGT", self.NOW, _opener=opener)
        self.assertEqual(result["totals"]["commits_12m"], 500)
        self.assertEqual(result["totals"]["pull_requests_merged_12m"], 30)
        self.assertEqual(result["recent"]["commits_7d"], 3)
        self.assertEqual(len(result["feeding_log"]), 1)
        self.assertEqual(result["feeding_log"][0]["kind"], "commit")

        # GraphQL variables carry the trailing-365-day window and the
        # authored merged/closed search queries.
        graphql_request = opener.requests[0]
        body = json.loads(graphql_request.data.decode("utf-8"))
        variables = body["variables"]
        self.assertEqual(variables["login"], "GeltraxGT")
        self.assertEqual(variables["from"], "2025-12-13T00:00:00Z")
        self.assertEqual(variables["to"], "2026-12-12T12:00:00Z")
        self.assertIn("author:GeltraxGT type:pr is:merged", variables["mergedQuery"])
        self.assertIn("merged:2025-12-13..2026-12-12", variables["mergedQuery"])
        self.assertIn("author:GeltraxGT type:issue is:closed", variables["closedQuery"])
        self.assertIn("closed:2025-12-13..2026-12-12", variables["closedQuery"])

        # Token travels only in the Authorization header.
        for request in opener.requests:
            self.assertEqual(
                request.get_header("Authorization"), "Bearer secret-token"
            )
        self.assertNotIn("secret-token", json.dumps(result))

    def test_fetch_without_token_is_unauthenticated(self):
        opener = FakeOpener(calendar_payload([]), [[]])
        result = fetch_activity(None, "GeltraxGT", self.NOW, _opener=opener)
        self.assertEqual(result["feeding_log"], [])
        for request in opener.requests:
            self.assertIsNone(request.get_header("Authorization"))

    def test_fetch_pages_events_until_full_or_exhausted(self):
        full_page = [
            {"type": "WatchEvent", "created_at": "2026-12-12T00:00:00Z",
             "repo": {"name": "GeltraxGT/repo-pet"}, "payload": {}}
            for _ in range(100)
        ]
        opener = FakeOpener(
            calendar_payload([]),
            [full_page, [push_event("2026-12-11T10:00:00Z", size=1)]],
        )
        result = fetch_activity("tok", "GeltraxGT", self.NOW, _opener=opener)
        self.assertEqual(len(result["feeding_log"]), 1)
        event_urls = [r.full_url for r in opener.requests[1:]]
        self.assertIn("page=1", event_urls[0])
        self.assertIn("page=2", event_urls[1])

    def test_invalid_username_rejected_before_network(self):
        opener = FakeOpener(calendar_payload([]), [[]])
        for bad in ("", "-bad", "bad-", "bad name", "a" * 40, "x;DROP"):
            with self.subTest(username=bad):
                with self.assertRaises(ValueError):
                    fetch_activity("tok", bad, self.NOW, _opener=opener)
        self.assertEqual(opener.requests, [])

    def test_http_error_becomes_activity_error_without_token(self):
        def failing_opener(request, timeout=None):
            raise urllib.error.HTTPError(
                request.full_url,
                403,
                "Forbidden",
                hdrs=None,
                fp=io.BytesIO(b'{"message": "API rate limit exceeded"}'),
            )

        with self.assertRaises(ActivityError) as ctx:
            fetch_activity("secret-token", "GeltraxGT", self.NOW, _opener=failing_opener)
        message = str(ctx.exception)
        self.assertIn("403", message)
        self.assertIn("rate limit", message)
        self.assertNotIn("secret-token", message)

    def test_network_error_becomes_activity_error(self):
        def failing_opener(request, timeout=None):
            raise urllib.error.URLError("connection refused")

        with self.assertRaises(ActivityError):
            fetch_activity("tok", "GeltraxGT", self.NOW, _opener=failing_opener)


if __name__ == "__main__":
    unittest.main()
