#!/usr/bin/env python3
"""Refresh Repo Pet state from real GitHub activity.

Reads ``GITHUB_TOKEN`` (required) and ``PET_USERNAME`` (default
``GeltraxGT``) from the environment, fetches activity, builds state,
updates history, renders the SVG and writes, relative to the repo root
regardless of the current working directory:

    data/state.json    data/history.json    assets/pet.svg

Prints a one-line summary. Exit code 0 on success, 1 on any error.
The token is never logged or written anywhere.
"""

from __future__ import annotations

import json
import os
import sys
from datetime import datetime, timezone
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

STATE_PATH = REPO_ROOT / "data" / "state.json"
HISTORY_PATH = REPO_ROOT / "data" / "history.json"
SVG_PATH = REPO_ROOT / "assets" / "pet.svg"

HISTORY_CAP = 365
DEFAULT_USERNAME = "GeltraxGT"


def update_history(history, state):
    """Return a new history list with ``state`` folded in (pure).

    One entry per UTC date (derived from ``state["generated_at"]``),
    deduped by date — a same-date entry is replaced — oldest first,
    capped at the most recent ``HISTORY_CAP`` entries. The input list
    is not mutated.
    """
    generated_at = str(state.get("generated_at") or "")
    date = generated_at[:10]
    if len(date) != 10 or date[4] != "-" or date[7] != "-":
        raise ValueError(
            f"state generated_at {generated_at!r} does not start with a YYYY-MM-DD date"
        )
    pet = state["pet"]
    entry = {
        "date": date,
        "health": pet["health"],
        "xp": pet["xp"],
        "stage": pet["stage"],
        "mood": pet["mood"],
    }
    by_date = {}
    for existing in history or []:
        if isinstance(existing, dict) and existing.get("date"):
            by_date[existing["date"]] = dict(existing)
    by_date[date] = entry
    ordered = [by_date[d] for d in sorted(by_date)]
    return ordered[-HISTORY_CAP:]


def load_history(path=HISTORY_PATH):
    """Load existing history; a missing file means an empty history."""
    path = Path(path)
    if not path.exists():
        return []
    try:
        history = json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        raise ValueError(f"history file {path} is not valid JSON: {exc}") from None
    if not isinstance(history, list):
        raise ValueError(f"history file {path} must contain a JSON list")
    return history


def _write_json(path, payload):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")


def main():
    token = os.environ.get("GITHUB_TOKEN", "").strip()
    if not token:
        print(
            "error: GITHUB_TOKEN environment variable is not set; "
            "a GitHub token is required to fetch activity",
            file=sys.stderr,
        )
        return 1
    username = os.environ.get("PET_USERNAME", "").strip() or DEFAULT_USERNAME

    # Imported lazily: slices A/B provide these modules, and importing
    # this script (e.g. for update_history) must not require them.
    try:
        from pet import activity, model, render
    except ImportError as exc:
        print(f"error: could not import pet modules: {exc}", file=sys.stderr)
        return 1

    now = datetime.now(timezone.utc)
    generated_at = now.isoformat().replace("+00:00", "Z")
    try:
        fetched = activity.fetch_activity(token, username, now)
        state = model.build_state(
            username,
            fetched["totals"],
            fetched["recent"],
            fetched["feeding_log"],
            generated_at,
        )
        history = update_history(load_history(), state)
        svg = render.render_svg(state)
        if not isinstance(svg, str) or not svg.strip():
            raise ValueError("pet.render.render_svg returned no SVG")
    except Exception as exc:
        print(f"error: refresh failed: {exc}", file=sys.stderr)
        return 1

    try:
        _write_json(STATE_PATH, state)
        _write_json(HISTORY_PATH, history)
        SVG_PATH.parent.mkdir(parents=True, exist_ok=True)
        SVG_PATH.write_text(
            svg if svg.endswith("\n") else svg + "\n", encoding="utf-8"
        )
    except OSError as exc:
        print(f"error: could not write refresh outputs: {exc}", file=sys.stderr)
        return 1

    pet = state["pet"]
    print(
        f"{pet['name']}: stage={pet['stage']} level={pet['level']} "
        f"health={pet['health']} mood={pet['mood']} xp={pet['xp']} "
        f"for {username} -> data/state.json, data/history.json, assets/pet.svg"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
