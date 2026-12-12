"""Command-line interface for Repo Pet.

Usage:
    python -m pet status [--state PATH] [--json]
    python -m pet render [--state PATH] [--out PATH]

Exit codes: 0 success, 1 runtime error (missing/invalid state, render
failure), 2 usage error (argparse default).

``status`` works from a state file alone: the renderer (``pet.render``,
built in a parallel slice) is imported lazily, only for ``render``.
"""

from __future__ import annotations

import argparse
import importlib
import json
import sys
from pathlib import Path

DEFAULT_STATE = "data/state.json"
DEFAULT_OUT = "assets/pet.svg"


class CliError(Exception):
    """A runtime error to report cleanly (exit code 1)."""


def load_state(path):
    """Load and minimally validate a state file, or raise CliError."""
    state_path = Path(path)
    try:
        text = state_path.read_text(encoding="utf-8")
    except FileNotFoundError:
        raise CliError(
            f"state file not found: {state_path} "
            "(run scripts/refresh.py to generate it)"
        ) from None
    except OSError as exc:
        raise CliError(f"could not read state file {state_path}: {exc}") from None
    try:
        state = json.loads(text)
    except json.JSONDecodeError as exc:
        raise CliError(f"state file {state_path} is not valid JSON: {exc}") from None
    if not isinstance(state, dict):
        raise CliError(f"state file {state_path} must contain a JSON object")
    pet = state.get("pet")
    if not isinstance(pet, dict):
        raise CliError(f"state file {state_path} is missing the 'pet' object")
    for field in ("name", "stage", "level", "health", "mood", "xp"):
        if field not in pet:
            raise CliError(
                f"state file {state_path} is missing pet field '{field}'"
            )
    return state


def format_status(state):
    """Human-readable one-screen summary of the pet."""
    pet = state["pet"]
    recent = state.get("recent") or {}

    stage = pet["stage"]
    if pet.get("stage_index") is not None:
        stage = f"{stage} (stage {pet['stage_index']})"

    xp_line = f"XP: {pet['xp']}"
    xp_next = pet.get("xp_next_stage")
    if xp_next is not None:
        xp_line += f" (next stage at {xp_next})"
    else:
        xp_line += " (final stage)"

    last_active = recent.get("last_active_date")
    if last_active:
        last_line = f"Last active: {last_active}"
        days = recent.get("days_since_active")
        if days is not None:
            unit = "day" if days == 1 else "days"
            last_line += f" ({days} {unit} ago)"
    else:
        last_line = "Last active: unknown"

    lines = [
        f"{pet['name']} — {stage}, level {pet['level']}",
        f"Health: {pet['health']}/100",
        f"Mood: {pet['mood']}",
        xp_line,
        last_line,
    ]
    return "\n".join(lines)


def _cmd_status(args):
    state = load_state(args.state)
    if args.json:
        print(json.dumps(state, indent=2))
    else:
        print(format_status(state))
    return 0


def _cmd_render(args):
    state = load_state(args.state)
    try:
        render = importlib.import_module("pet.render")
    except ImportError as exc:
        raise CliError(f"could not import pet.render: {exc}") from None
    try:
        svg = render.render_svg(state)
    except Exception as exc:  # renderer failure is a runtime error
        raise CliError(f"rendering failed: {exc}") from None
    if not isinstance(svg, str) or not svg.strip():
        raise CliError("rendering failed: pet.render.render_svg returned no SVG")
    out_path = Path(args.out)
    try:
        out_path.parent.mkdir(parents=True, exist_ok=True)
        out_path.write_text(
            svg if svg.endswith("\n") else svg + "\n", encoding="utf-8"
        )
    except OSError as exc:
        raise CliError(f"could not write {out_path}: {exc}") from None
    print(f"Wrote {out_path}")
    return 0


def build_parser():
    parser = argparse.ArgumentParser(
        prog="pet", description="Repo Pet — a pixel creature fed by real GitHub activity."
    )
    subparsers = parser.add_subparsers(dest="command", required=True)

    status = subparsers.add_parser("status", help="print pet status from a state file")
    status.add_argument(
        "--state", default=DEFAULT_STATE,
        help=f"path to state JSON (default: {DEFAULT_STATE})",
    )
    status.add_argument(
        "--json", action="store_true", help="print the full state as JSON"
    )
    status.set_defaults(func=_cmd_status)

    render = subparsers.add_parser("render", help="render the pet SVG from a state file")
    render.add_argument(
        "--state", default=DEFAULT_STATE,
        help=f"path to state JSON (default: {DEFAULT_STATE})",
    )
    render.add_argument(
        "--out", default=DEFAULT_OUT,
        help=f"path to write the SVG to (default: {DEFAULT_OUT})",
    )
    render.set_defaults(func=_cmd_render)

    return parser


def main(argv=None):
    """Entry point. Returns 0 on success, 1 on runtime error.

    Usage errors exit with code 2 via argparse (SystemExit).
    """
    parser = build_parser()
    args = parser.parse_args(argv)
    try:
        return args.func(args)
    except CliError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
