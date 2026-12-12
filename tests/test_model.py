"""Tests for pet.model -- pure, deterministic, no network."""

import unittest
from datetime import date, datetime, timedelta, timezone

from pet.model import (
    STAGES,
    build_state,
    compute_health,
    compute_xp,
    level_for_xp,
    mood_for,
    stage_for_xp,
)


def make_totals(**overrides):
    totals = {
        "commits_12m": 0,
        "pull_requests_opened_12m": 0,
        "pull_requests_merged_12m": 0,
        "reviews_12m": 0,
        "issues_opened_12m": 0,
        "issues_closed_12m": 0,
        "contributions_12m": 0,
    }
    totals.update(overrides)
    return totals


def make_recent(**overrides):
    recent = {
        "commits_7d": 0,
        "commits_28d": 0,
        "active_days_28d": 0,
        "last_active_date": None,
        "days_since_active": 0,
    }
    recent.update(overrides)
    return recent


class TestStagesTable(unittest.TestCase):
    def test_stages_match_contract(self):
        self.assertEqual(
            STAGES,
            [
                (0, "egg", 0),
                (1, "hatchling", 50),
                (2, "juvenile", 250),
                (3, "adult", 1000),
                (4, "elder", 3000),
                (5, "legendary", 8000),
            ],
        )


class TestComputeXp(unittest.TestCase):
    def test_zero_totals(self):
        self.assertEqual(compute_xp(make_totals()), 0)

    def test_formula_weights(self):
        totals = make_totals(
            commits_12m=100,  # 100 * 1
            pull_requests_merged_12m=10,  # 10 * 15
            issues_closed_12m=5,  # 5 * 8
            reviews_12m=4,  # 4 * 5
            pull_requests_opened_12m=20,  # 20 * 3
            issues_opened_12m=7,  # 7 * 2
            contributions_12m=9999,  # no XP of its own
        )
        self.assertEqual(compute_xp(totals), 100 + 150 + 40 + 20 + 60 + 14)

    def test_missing_keys_count_as_zero(self):
        self.assertEqual(compute_xp({}), 0)
        self.assertEqual(compute_xp({"commits_12m": 3}), 3)

    def test_negative_rejected(self):
        with self.assertRaises(ValueError):
            compute_xp(make_totals(commits_12m=-1))


class TestStageForXp(unittest.TestCase):
    def test_threshold_boundaries(self):
        cases = [
            (0, (0, "egg", 50)),
            (49, (0, "egg", 50)),
            (50, (1, "hatchling", 250)),
            (249, (1, "hatchling", 250)),
            (250, (2, "juvenile", 1000)),
            (999, (2, "juvenile", 1000)),
            (1000, (3, "adult", 3000)),
            (2999, (3, "adult", 3000)),
            (3000, (4, "elder", 8000)),
            (7999, (4, "elder", 8000)),
            (8000, (5, "legendary", None)),
            (10**9, (5, "legendary", None)),
        ]
        for xp, expected in cases:
            with self.subTest(xp=xp):
                self.assertEqual(stage_for_xp(xp), expected)

    def test_negative_rejected(self):
        with self.assertRaises(ValueError):
            stage_for_xp(-1)


class TestLevelForXp(unittest.TestCase):
    def test_level_formula(self):
        # level = 1 + floor(sqrt(xp / 25))
        cases = [
            (0, 1),
            (24, 1),
            (25, 2),
            (99, 2),
            (100, 3),
            (224, 3),
            (225, 4),
            (2500, 11),  # sqrt(100) = 10
            (8000, 18),  # floor(sqrt(320)) = 17
        ]
        for xp, expected in cases:
            with self.subTest(xp=xp):
                self.assertEqual(level_for_xp(xp), expected)


class TestComputeHealth(unittest.TestCase):
    def test_max_health(self):
        recent = make_recent(
            commits_7d=50, active_days_28d=28, days_since_active=0
        )
        # recency 40 + week min(40, 100) + consistency 20 = 100
        self.assertEqual(compute_health(recent), 100)

    def test_zero_health(self):
        recent = make_recent(
            commits_7d=0, active_days_28d=0, days_since_active=30
        )
        self.assertEqual(compute_health(recent), 0)

    def test_formula_components(self):
        # recency: 40 - 10*2 = 20; week: 5*2 = 10;
        # consistency: round(14/28*20) = 10 -> 40
        recent = make_recent(
            commits_7d=5, active_days_28d=14, days_since_active=2
        )
        self.assertEqual(compute_health(recent), 40)

    def test_recency_floors_at_zero(self):
        # days_since_active=4 already zeroes recency; beyond stays 0.
        for days in (4, 5, 365):
            with self.subTest(days=days):
                recent = make_recent(
                    commits_7d=0, active_days_28d=0, days_since_active=days
                )
                self.assertEqual(compute_health(recent), 0)

    def test_week_capped_at_40(self):
        recent = make_recent(
            commits_7d=1000, active_days_28d=0, days_since_active=10
        )
        self.assertEqual(compute_health(recent), 40)

    def test_consistency_rounding(self):
        # round(1/28*20) = round(0.714) = 1; round(7/28*20) = 5
        self.assertEqual(
            compute_health(
                make_recent(active_days_28d=1, days_since_active=10)
            ),
            1,
        )
        self.assertEqual(
            compute_health(
                make_recent(active_days_28d=7, days_since_active=10)
            ),
            5,
        )

    def test_clamped_to_100(self):
        # Even impossible inputs cannot exceed the component caps, but
        # the clamp is part of the contract -- verify the ceiling.
        recent = make_recent(
            commits_7d=10**6, active_days_28d=28, days_since_active=0
        )
        self.assertEqual(compute_health(recent), 100)


class TestMoodFor(unittest.TestCase):
    def test_thresholds(self):
        self.assertEqual(mood_for(100, 0), "thriving")
        self.assertEqual(mood_for(80, 0), "thriving")
        self.assertEqual(mood_for(79, 0), "content")
        self.assertEqual(mood_for(50, 0), "content")
        self.assertEqual(mood_for(49, 0), "hungry")
        self.assertEqual(mood_for(0, 0), "hungry")

    def test_sleeping_overrides_health(self):
        self.assertEqual(mood_for(100, 4), "sleeping")
        self.assertEqual(mood_for(0, 4), "sleeping")
        self.assertEqual(mood_for(100, 365), "sleeping")
        # Three inactive days is not yet sleeping.
        self.assertEqual(mood_for(100, 3), "thriving")


class TestBuildState(unittest.TestCase):
    def build(self, **kwargs):
        defaults = dict(
            username="GeltraxGT",
            totals=make_totals(
                commits_12m=500,
                pull_requests_opened_12m=40,
                pull_requests_merged_12m=30,
                reviews_12m=10,
                issues_opened_12m=12,
                issues_closed_12m=9,
                contributions_12m=601,
            ),
            recent=make_recent(
                commits_7d=21,
                commits_28d=80,
                active_days_28d=20,
                last_active_date="2026-12-12",
                days_since_active=0,
            ),
            feeding_log=[
                {
                    "date": "2026-12-12T10:00:00Z",
                    "kind": "commit",
                    "label": "Pushed 3 commits to GeltraxGT/repo-pet",
                    "count": 3,
                }
            ],
            generated_at="2026-12-12T12:00:00Z",
        )
        defaults.update(kwargs)
        return build_state(**defaults)

    def test_schema_keys_exact_and_ordered(self):
        state = self.build()
        self.assertEqual(
            list(state.keys()),
            [
                "schema_version",
                "generated_at",
                "username",
                "source",
                "totals",
                "recent",
                "pet",
                "feeding_log",
            ],
        )
        self.assertEqual(state["schema_version"], 1)
        self.assertEqual(state["username"], "GeltraxGT")
        self.assertEqual(state["source"], "github-graphql+public-events")
        self.assertEqual(state["generated_at"], "2026-12-12T12:00:00Z")
        self.assertEqual(
            list(state["totals"].keys()),
            [
                "commits_12m",
                "pull_requests_opened_12m",
                "pull_requests_merged_12m",
                "reviews_12m",
                "issues_opened_12m",
                "issues_closed_12m",
                "contributions_12m",
            ],
        )
        self.assertEqual(
            list(state["recent"].keys()),
            [
                "commits_7d",
                "commits_28d",
                "active_days_28d",
                "last_active_date",
                "days_since_active",
            ],
        )
        self.assertEqual(
            list(state["pet"].keys()),
            [
                "name",
                "stage",
                "stage_index",
                "level",
                "xp",
                "xp_next_stage",
                "health",
                "mood",
            ],
        )
        self.assertEqual(
            list(state["feeding_log"][0].keys()),
            ["date", "kind", "label", "count"],
        )

    def test_pet_values_derived(self):
        pet = self.build()["pet"]
        # xp = 500 + 30*15 + 9*8 + 10*5 + 40*3 + 12*2 = 500+450+72+50+120+24
        self.assertEqual(pet["xp"], 1216)
        self.assertEqual(pet["name"], "Pip")
        self.assertEqual(pet["stage"], "adult")
        self.assertEqual(pet["stage_index"], 3)
        self.assertEqual(pet["xp_next_stage"], 3000)
        self.assertEqual(pet["level"], level_for_xp(1216))
        # health = 40 + min(40, 42) + round(20/28*20)=14 -> 94
        self.assertEqual(pet["health"], 94)
        self.assertEqual(pet["mood"], "thriving")

    def test_final_stage_xp_next_is_null(self):
        state = self.build(totals=make_totals(commits_12m=8000))
        self.assertEqual(state["pet"]["stage"], "legendary")
        self.assertIsNone(state["pet"]["xp_next_stage"])

    def test_sleeping_pet(self):
        state = self.build(
            recent=make_recent(
                commits_7d=0,
                commits_28d=0,
                active_days_28d=0,
                last_active_date="2026-12-01",
                days_since_active=11,
            )
        )
        self.assertEqual(state["pet"]["health"], 0)
        self.assertEqual(state["pet"]["mood"], "sleeping")

    def test_generated_at_datetime_normalised_to_utc(self):
        aware = datetime(
            2026, 12, 12, 17, 30, 0,
            tzinfo=timezone(timedelta(hours=5, minutes=30)),
        )
        state = self.build(generated_at=aware)
        self.assertEqual(state["generated_at"], "2026-12-12T12:00:00Z")
        naive = datetime(2026, 12, 12, 12, 0, 0)
        state = self.build(generated_at=naive)
        self.assertEqual(state["generated_at"], "2026-12-12T12:00:00Z")

    def test_last_active_date_accepts_date_object(self):
        state = self.build(
            recent=make_recent(last_active_date=date(2026, 12, 12))
        )
        self.assertEqual(state["recent"]["last_active_date"], "2026-12-12")

    def test_feeding_log_sorted_newest_first_and_capped(self):
        log = [
            {
                "date": f"2026-12-{day:02d}T00:00:00Z",
                "kind": "commit",
                "label": f"day {day}",
                "count": 1,
            }
            for day in range(1, 32)
        ]
        log += [
            {
                "date": f"2026-11-{day:02d}T00:00:00Z",
                "kind": "commit",
                "label": f"nov {day}",
                "count": 1,
            }
            for day in range(1, 10)
        ]
        state = self.build(feeding_log=log)
        self.assertEqual(len(state["feeding_log"]), 30)
        dates = [entry["date"] for entry in state["feeding_log"]]
        self.assertEqual(dates, sorted(dates, reverse=True))
        self.assertEqual(dates[0], "2026-12-31T00:00:00Z")

    def test_empty_feeding_log_and_missing_totals(self):
        state = self.build(totals={}, recent={}, feeding_log=None)
        self.assertEqual(state["feeding_log"], [])
        self.assertEqual(state["pet"]["stage"], "egg")
        self.assertEqual(state["pet"]["xp"], 0)
        self.assertEqual(state["pet"]["level"], 1)
        self.assertIsNone(state["recent"]["last_active_date"])

    def test_extra_input_keys_are_dropped(self):
        totals = make_totals(commits_12m=10)
        totals["surprise"] = 123
        state = self.build(totals=totals)
        self.assertNotIn("surprise", state["totals"])

    def test_determinism_same_input_twice_equal(self):
        self.assertEqual(self.build(), self.build())

    def test_empty_username_rejected(self):
        with self.assertRaises(ValueError):
            self.build(username="")


if __name__ == "__main__":
    unittest.main()
