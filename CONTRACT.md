# Repo Pet — binding contract

Crazy Concepts sibling build. A pixel creature fed by **real** GitHub
activity. Everything displayed derives from `data/state.json`, which derives
from the GitHub API. Nothing is scripted, backdated or farmed. Bot refresh
commits use real dates and the `github-actions[bot]` identity.

## Product

- Commits are food, merged PRs are treats, closed issues are play,
  inactivity makes the pet sleepy/hungry.
- Health, level, XP, evolution stage and mood are computed deterministically
  from real GeltraxGT activity (GraphQL + public events).
- Animated SVG (`assets/pet.svg`) for README embedding, plus a Pages home
  (`web/`) with state, history chart and feeding log.
- Daily GitHub Actions refresh commits updated state when it changes.
- The live profile README is **not** modified by this project; integration is
  a proposal in the README only, pending owner approval.

## Pet identity

- Name: **Pip**, a commit sprite. Original pixel art, drawn in code.
- Evolution stages (index, name, XP threshold):
  `0 egg (0)`, `1 hatchling (50)`, `2 juvenile (250)`, `3 adult (1000)`,
  `4 elder (3000)`, `5 legendary (8000)`.
- Moods: `thriving`, `content`, `hungry`, `sleeping`.

## Health / XP model (binding formulas, pure functions, date injected)

Inputs are the trailing-12-month totals and recent-activity figures in the
state schema below.

```
xp    = commits_12m*1 + pull_requests_merged_12m*15 + issues_closed_12m*8
        + reviews_12m*5 + pull_requests_opened_12m*3 + issues_opened_12m*2
stage = highest stage whose threshold <= xp
level = 1 + floor(sqrt(xp / 25))

health = clamp(round(recency + week + consistency), 0, 100)
  recency     = max(0, 40 - 10 * days_since_active)
  week        = min(40, commits_7d * 2)
  consistency = round(active_days_28d / 28 * 20)

mood  = sleeping  if days_since_active >= 4
        thriving  elif health >= 80
        content   elif health >= 50
        hungry    otherwise
```

Same inputs always produce the same pet. No randomness anywhere.

## State schema (`data/state.json`, schema_version 1)

```json
{
  "schema_version": 1,
  "generated_at": "ISO-8601 UTC timestamp",
  "username": "GeltraxGT",
  "source": "github-graphql+public-events",
  "totals": {
    "commits_12m": 0, "pull_requests_opened_12m": 0,
    "pull_requests_merged_12m": 0, "reviews_12m": 0,
    "issues_opened_12m": 0, "issues_closed_12m": 0,
    "contributions_12m": 0
  },
  "recent": {
    "commits_7d": 0, "commits_28d": 0, "active_days_28d": 0,
    "last_active_date": "YYYY-MM-DD or null", "days_since_active": 0
  },
  "pet": {
    "name": "Pip", "stage": "adult", "stage_index": 3, "level": 1,
    "xp": 0, "xp_next_stage": 3000, "health": 0, "mood": "content"
  },
  "feeding_log": [
    {"date": "ISO-8601", "kind": "commit|merged_pr|closed_issue|review",
     "label": "human label from a real public event", "count": 1}
  ]
}
```

- `xp_next_stage` is `null` at the final stage.
- `feeding_log`: newest first, max 30, from real public events only
  (pushes, merged PRs, closed issues). May be empty; never invented.
- `data/history.json`: list of `{"date","health","xp","stage","mood"}`,
  one entry per UTC date, deduped by date, capped at 365, oldest first.

## Activity data (Slice A)

- GraphQL `contributionsCollection(from, to)` for the trailing 365 days:
  commit / PR / review / issue totals + contribution calendar.
  `commits_7d`, `commits_28d`, `active_days_28d`, `last_active_date` and
  `days_since_active` derive from calendar days (contribution counts).
  Note honestly in README: calendar counts are GitHub-reported contributions.
- GraphQL `search(type: ISSUE)` `issueCount` for merged PRs and closed
  issues authored in the window.
- REST `GET /users/{username}/events/public` for the feeding log.
- Token comes from `GITHUB_TOKEN` env only. Never logged or committed.

## Rendering (Slice B)

- `pet/sprites.py`: original pixel maps per stage, palette dict, mood
  variations (eyes, Zzz, heart, sweat drop) applied in code.
- `pet/render.py`: `render_svg(state) -> str` — standalone animated SVG
  (SMIL bobbing, blink), pet + name/stage/level, health bar, mood label,
  `<title>`/`<desc>` for accessibility, valid XML, no external resources.
- `web/` home: loads `../data/state.json`, `../data/history.json`,
  `../assets/pet.svg`; immediate loading state, designed error state,
  history chart as inline SVG, feeding log, health-model explainer.
  Vanilla HTML/CSS/JS, no external resources, keyboard accessible,
  `prefers-reduced-motion` respected, status never colour-only.
- Root `index.html` redirects to `web/`.

## CLI + automation (Slice C)

- `python -m pet status [--state PATH] [--json]` — print pet status.
- `python -m pet render [--state PATH] [--out PATH]` — write the SVG.
- `bin/pet` executable wrapper. Exit codes: 0 ok, 1 runtime error
  (e.g. missing state), 2 usage error.
- `scripts/refresh.py`: fetch activity, build state, append history,
  render SVG, write `data/state.json`, `data/history.json`,
  `assets/pet.svg`; print a one-line summary.
- `.github/workflows/refresh.yml`: daily cron + manual dispatch,
  `permissions: contents: write`, commits only when files changed,
  bot identity, real dates.
- `.github/workflows/ci.yml` (scaffold): unittest on Python 3.10 + 3.12.

## Slice ownership

- **A (core):** `pet/model.py`, `pet/activity.py`,
  `tests/test_model.py`, `tests/test_activity.py`.
- **B (render + web):** `pet/sprites.py`, `pet/render.py`, `web/`,
  `tests/test_render.py`.
- **C (CLI + automation):** `pet/cli.py`, `pet/__main__.py`, `bin/pet`,
  `scripts/refresh.py`, `.github/workflows/refresh.yml`,
  `tests/test_cli.py`.
- **Coordinator:** scaffold, contract, issues, PR sequencing/merging,
  first real state generation, screenshots/GIF, README, Pages,
  final verification.

Workers work in `~/workspace/repo-pet-a|b|c` clones on branches
`slice-a-core`, `slice-b-render-web`, `slice-c-cli-automation`, commit
locally with identity `GeltraxGT <88043201+GeltraxGT@users.noreply.github.com>`,
and never push (plain git push cannot work for GeltraxGT; coordinator
replays via the Git Data API helper).

## Verification bar

- unittest suite green locally and in CI (3.10 + 3.12) before merge.
- Fresh-clone test run + CLI smoke on final main.
- Pet home replays error-free in headless Chromium; live Pages 200.
- State spot-checked against the real API (totals match GraphQL).
- Real screenshots/GIF only, captured from the running UI/SVG.
