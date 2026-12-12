"""Deterministic pet model for Repo Pet (Slice A, core).

Pure functions only: no randomness, no network, no clock access.  Every
date/time value is injected by the caller, so the same inputs always
produce the same pet.

The formulas and the state schema are binding per ``CONTRACT.md``:

* ``xp = commits*1 + merged_prs*15 + closed_issues*8 + reviews*5
  + opened_prs*3 + opened_issues*2`` (trailing 12 months)
* ``stage`` = highest stage whose XP threshold is ``<= xp``
* ``level = 1 + floor(sqrt(xp / 25))``
* ``health = clamp(round(recency + week + consistency), 0, 100)`` where
  ``recency = max(0, 40 - 10 * days_since_active)``,
  ``week = min(40, commits_7d * 2)`` and
  ``consistency = round(active_days_28d / 28 * 20)``
* ``mood`` = ``sleeping`` if ``days_since_active >= 4``, else ``thriving``
  if ``health >= 80``, else ``content`` if ``health >= 50``, else
  ``hungry``.
"""

from __future__ import annotations

import math
from datetime import date, datetime, timezone
from typing import Any, Mapping, Optional, Sequence, Tuple

__all__ = [
    "STAGES",
    "PET_NAME",
    "SCHEMA_VERSION",
    "SOURCE",
    "compute_xp",
    "stage_for_xp",
    "level_for_xp",
    "compute_health",
    "mood_for",
    "build_state",
]

PET_NAME = "Pip"
SCHEMA_VERSION = 1
SOURCE = "github-graphql+public-events"

# (stage_index, stage_name, xp_threshold), ascending by threshold.
STAGES = [
    (0, "egg", 0),
    (1, "hatchling", 50),
    (2, "juvenile", 250),
    (3, "adult", 1000),
    (4, "elder", 3000),
    (5, "legendary", 8000),
]

# XP weights per totals key (binding, see CONTRACT.md).
_XP_WEIGHTS = {
    "commits_12m": 1,
    "pull_requests_merged_12m": 15,
    "issues_closed_12m": 8,
    "reviews_12m": 5,
    "pull_requests_opened_12m": 3,
    "issues_opened_12m": 2,
}

# Canonical key order for the state schema.
_TOTALS_KEYS = (
    "commits_12m",
    "pull_requests_opened_12m",
    "pull_requests_merged_12m",
    "reviews_12m",
    "issues_opened_12m",
    "issues_closed_12m",
    "contributions_12m",
)

_FEEDING_LOG_MAX = 30


def _non_negative_int(value: Any, field: str) -> int:
    """Coerce ``value`` to a non-negative ``int`` or raise ``ValueError``.

    ``None`` is treated as 0 so partially-populated mappings from the
    activity layer do not crash the model; booleans are rejected because
    they are almost certainly a caller bug.
    """
    if value is None:
        return 0
    if isinstance(value, bool):
        raise ValueError(f"{field} must be a non-negative integer, got {value!r}")
    try:
        number = int(value)
    except (TypeError, ValueError):
        raise ValueError(
            f"{field} must be a non-negative integer, got {value!r}"
        ) from None
    # Reject non-integral floats such as 1.5 instead of silently truncating.
    if isinstance(value, float) and not value.is_integer():
        raise ValueError(f"{field} must be a non-negative integer, got {value!r}")
    if number < 0:
        raise ValueError(f"{field} must be non-negative, got {number}")
    return number


def compute_xp(totals: Mapping[str, Any]) -> int:
    """Return XP for trailing-12-month ``totals`` per the contract formula.

    Missing keys count as 0.  ``contributions_12m`` is reported in the
    state but deliberately contributes no XP (its components already do).
    """
    return sum(
        _non_negative_int(totals.get(key), key) * weight
        for key, weight in _XP_WEIGHTS.items()
    )


def stage_for_xp(xp: int) -> Tuple[int, str, Optional[int]]:
    """Return ``(stage_index, stage_name, xp_next_stage)`` for ``xp``.

    ``xp_next_stage`` is the XP threshold of the next stage, or ``None``
    at the final (legendary) stage.
    """
    xp = _non_negative_int(xp, "xp")
    current = STAGES[0]
    for stage in STAGES:
        if xp >= stage[2]:
            current = stage
        else:
            break
    index, name, _threshold = current
    xp_next_stage = STAGES[index + 1][2] if index + 1 < len(STAGES) else None
    return index, name, xp_next_stage


def level_for_xp(xp: int) -> int:
    """Return ``1 + floor(sqrt(xp / 25))``, computed with integer math."""
    xp = _non_negative_int(xp, "xp")
    # floor(sqrt(xp / 25)) == isqrt(xp // 25); integer math avoids any
    # floating-point edge cases at perfect squares.
    return 1 + math.isqrt(xp // 25)


def compute_health(recent: Mapping[str, Any]) -> int:
    """Return health in ``[0, 100]`` from recent-activity figures.

    ``recent`` must provide ``commits_7d``, ``active_days_28d`` and
    ``days_since_active`` (missing keys count as 0).
    """
    days_since_active = _non_negative_int(
        recent.get("days_since_active"), "days_since_active"
    )
    commits_7d = _non_negative_int(recent.get("commits_7d"), "commits_7d")
    active_days_28d = _non_negative_int(
        recent.get("active_days_28d"), "active_days_28d"
    )

    recency = max(0, 40 - 10 * days_since_active)
    week = min(40, commits_7d * 2)
    consistency = round(active_days_28d / 28 * 20)
    return max(0, min(100, round(recency + week + consistency)))


def mood_for(health: int, days_since_active: int) -> str:
    """Return the mood for ``health`` and ``days_since_active``.

    Sleeping takes precedence over health: four or more inactive days
    always means ``sleeping``, however healthy the pet otherwise is.
    """
    health = _non_negative_int(health, "health")
    days_since_active = _non_negative_int(days_since_active, "days_since_active")
    if days_since_active >= 4:
        return "sleeping"
    if health >= 80:
        return "thriving"
    if health >= 50:
        return "content"
    return "hungry"


def _format_generated_at(generated_at: Any) -> str:
    """Normalise ``generated_at`` to an ISO-8601 UTC timestamp string.

    Accepts an already-formatted string (passed through unchanged) or a
    ``datetime``.  Naive datetimes are assumed to be UTC; aware ones are
    converted to UTC.  Output uses a trailing ``Z`` and second precision.
    """
    if isinstance(generated_at, str):
        if not generated_at:
            raise ValueError("generated_at must not be empty")
        return generated_at
    if isinstance(generated_at, datetime):
        moment = generated_at
        if moment.tzinfo is None:
            moment = moment.replace(tzinfo=timezone.utc)
        else:
            moment = moment.astimezone(timezone.utc)
        return moment.strftime("%Y-%m-%dT%H:%M:%SZ")
    raise ValueError(
        "generated_at must be an ISO-8601 string or datetime, "
        f"got {type(generated_at).__name__}"
    )


def _format_last_active_date(value: Any) -> Optional[str]:
    """Normalise ``last_active_date`` to ``YYYY-MM-DD`` or ``None``."""
    if value is None:
        return None
    if isinstance(value, datetime):
        return value.date().isoformat()
    if isinstance(value, date):
        return value.isoformat()
    if isinstance(value, str):
        return value or None
    raise ValueError(
        "last_active_date must be a date, ISO date string or None, "
        f"got {type(value).__name__}"
    )


def _normalise_feeding_log(
    feeding_log: Optional[Sequence[Mapping[str, Any]]],
) -> list:
    """Return feeding-log entries newest first, capped at 30.

    Each entry is reduced to exactly the schema keys
    ``date``/``kind``/``label``/``count``.  Sorting is by the ISO-8601
    ``date`` string, which orders correctly for the UTC timestamps the
    activity layer emits; the sort is stable, so entries sharing a
    timestamp keep their caller-provided order.
    """
    entries = []
    for entry in feeding_log or []:
        entries.append(
            {
                "date": str(entry.get("date", "")),
                "kind": str(entry.get("kind", "")),
                "label": str(entry.get("label", "")),
                "count": _non_negative_int(entry.get("count", 1), "count"),
            }
        )
    entries.sort(key=lambda item: item["date"], reverse=True)
    return entries[:_FEEDING_LOG_MAX]


def build_state(
    username: str,
    totals: Mapping[str, Any],
    recent: Mapping[str, Any],
    feeding_log: Optional[Sequence[Mapping[str, Any]]],
    generated_at: Any,
) -> dict:
    """Build the ``data/state.json`` dict (schema_version 1) exactly.

    ``totals``/``recent`` are mappings as produced by
    :func:`pet.activity.fetch_activity` (missing numeric keys count as
    0); ``feeding_log`` is a sequence of real public-event entries;
    ``generated_at`` is an ISO-8601 string or an injected ``datetime``.
    The result contains exactly the contract keys, in contract order.
    """
    if not username:
        raise ValueError("username must not be empty")

    normalised_totals = {
        key: _non_negative_int(totals.get(key), key) for key in _TOTALS_KEYS
    }
    normalised_recent = {
        "commits_7d": _non_negative_int(recent.get("commits_7d"), "commits_7d"),
        "commits_28d": _non_negative_int(recent.get("commits_28d"), "commits_28d"),
        "active_days_28d": _non_negative_int(
            recent.get("active_days_28d"), "active_days_28d"
        ),
        "last_active_date": _format_last_active_date(recent.get("last_active_date")),
        "days_since_active": _non_negative_int(
            recent.get("days_since_active"), "days_since_active"
        ),
    }

    xp = compute_xp(normalised_totals)
    stage_index, stage_name, xp_next_stage = stage_for_xp(xp)
    health = compute_health(normalised_recent)

    return {
        "schema_version": SCHEMA_VERSION,
        "generated_at": _format_generated_at(generated_at),
        "username": username,
        "source": SOURCE,
        "totals": normalised_totals,
        "recent": normalised_recent,
        "pet": {
            "name": PET_NAME,
            "stage": stage_name,
            "stage_index": stage_index,
            "level": level_for_xp(xp),
            "xp": xp,
            "xp_next_stage": xp_next_stage,
            "health": health,
            "mood": mood_for(health, normalised_recent["days_since_active"]),
        },
        "feeding_log": _normalise_feeding_log(feeding_log),
    }
