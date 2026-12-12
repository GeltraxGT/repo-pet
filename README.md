# Repo Pet

**Pip, the commit sprite** — a pixel pet fed by real GitHub activity.
Commits are food, merged pull requests are treats, closed issues are play,
and quiet days make Pip sleepy.

![Pip evolving through all six stages](docs/screenshots/pet-evolution.gif)

*Evolution GIF: fixture states rendered by the real renderer (egg → legendary).
Pip's actual current state is below.*

## Pip right now

![Pip, the commit sprite](assets/pet.svg)

At first recording (2026-12-12) Pip is an **elder, level 15, health 89/100,
thriving**, with 4,916 XP — fed by 3,867 commits, 40 merged PRs and 30 closed
issues in the trailing 12 months. The SVG above is regenerated daily from
live data, so it may already have moved on; the
[pet home](https://geltraxgt.github.io/repo-pet/) shows the current state,
health history and feeding log.

![Repo Pet home](docs/screenshots/pet-home.png)

## How it works

Everything derives from `data/state.json`, which derives from the GitHub API.
Nothing is scripted, backdated or farmed.

- **Activity** (`pet/activity.py`): GraphQL `contributionsCollection` over
  the trailing 365 days (commit/PR/review/issue totals + contribution
  calendar), GraphQL search counts for merged PRs and closed issues, and the
  public-events feed for the feeding log.
- **Model** (`pet/model.py`): pure, deterministic functions. Same activity
  always produces the same pet; no randomness anywhere.
- **Render** (`pet/sprites.py`, `pet/render.py`): original pixel art drawn in
  code — six evolution stages (egg, hatchling, juvenile, adult, elder,
  legendary), four moods (thriving, content, hungry, sleeping) — rendered as
  a standalone animated SVG for README embedding.
- **Refresh** (`.github/workflows/refresh.yml`): a daily GitHub Actions job
  re-fetches activity, recomputes state, appends to `data/history.json`,
  re-renders `assets/pet.svg`, and commits only when something changed —
  honest bot commits with real dates.

### Health model (honest version)

Health is 0–100 from three parts:

| Part | Points | Rule |
| --- | --- | --- |
| Recency | up to 40 | Active today earns 40; each quiet day since the last contribution costs 10, down to 0 |
| This week | up to 40 | 2 points per commit in the last 7 days, capped at 20 commits |
| Consistency | up to 20 | Share of the last 28 days with any contribution, scaled to 20 |

Mood: **sleeping** after 4+ quiet days; otherwise **thriving** at health 80+,
**content** at 50+, **hungry** below that.

XP (trailing 12 months): commit 1, opened issue 2, opened PR 3, review 5,
closed issue 8, merged PR 15. Level grows with the square root of XP.
Evolution thresholds: egg 0, hatchling 50, juvenile 250, adult 1,000,
elder 3,000, legendary 8,000 XP.

One honesty note: the "commits, last 7/28 days" figures derive from the
contribution calendar, so they are GitHub-reported *contribution* counts per
day — that is what the calendar exposes. Totals are labelled the same way on
the pet home.

## Quickstart

```bash
git clone https://github.com/GeltraxGT/repo-pet.git
cd repo-pet
./bin/pet status            # Pip's current state from data/state.json
./bin/pet render            # re-render assets/pet.svg
python -m pet status --json # machine-readable state

# Refresh from live GitHub data (your own account works too):
GITHUB_TOKEN=<token> PET_USERNAME=GeltraxGT python scripts/refresh.py
```

Exit codes: 0 ok, 1 runtime error (e.g. missing state), 2 usage error.
Tests: `python -m unittest discover -s tests -v` (88 tests, Python 3.10+,
standard library only).

## Integration proposal (pending owner approval)

Pip is **not** on the GeltraxGT profile README yet — that is the owner's call.
If approved, the embed is one line, and the daily refresh keeps it current:

```markdown
[![Pip, the commit sprite](https://raw.githubusercontent.com/GeltraxGT/repo-pet/main/assets/pet.svg)](https://geltraxgt.github.io/repo-pet/)
```

Suggested placement: under the panels, above Current projects, or as a small
companion beside the "Now building" panel. Nothing changes on the profile
until the owner says so.

## Honest limits

- One pet, one account (`GeltraxGT` by default; `PET_USERNAME` retargets the
  refresh, but sprites/health tuning assume a human-scale commit rate).
- Health history starts at first recording and grows one entry per day; the
  chart is honest about having a single point until it doesn't.
- The feeding log only sees public events, newest 30; private work feeds XP
  totals via contributions but never appears by name.
- SMIL animation in the SVG cannot honour `prefers-reduced-motion` when
  embedded as an image; the pet home page does.

## What it could become

- A pet per repo, fed by that repo's activity, evolving independently.
- Seasonal scenes and accessories unlocked by real milestones (first merged
  PR of the year, 100-day streaks) — earned, never bought.
- A tiny "feed Pip" interaction on the pet home that opens a real issue or
  PR template — interaction through genuine contribution, not clicks.
- Multi-pet households for collaborators, with a shared feeding log.

## Crazy Concepts

Part of the Crazy Concepts series — real working demos, honestly labelled:
[#1 Ask My Repos](https://github.com/Geltrax69/ask-my-repos) ·
[#2 Commit Archaeologist](https://github.com/Geltrax69/commit-archaeologist) ·
[#3 CI Healer](https://github.com/GeltraxGT/ci-healer) ·
[#4 Paper-to-Playable](https://github.com/GeltraxGT/paper-to-playable) ·
[#5 Agent Swarm Theatre](https://github.com/GeltraxGT/agent-swarm-theatre) ·
Repo Pet.

MIT licensed. Pip is original pixel art, drawn in code.
