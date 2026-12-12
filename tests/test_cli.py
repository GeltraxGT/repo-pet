"""Tests for slice C: CLI, bin/pet wrapper, refresh history logic.

The renderer (slice B) may not be present in this clone, so render
tests inject a stub ``pet.render`` module via ``sys.modules``.
"""

import contextlib
import importlib.util
import io
import json
import os
import sys
import tempfile
import types
import unittest
from pathlib import Path
from unittest import mock

REPO_ROOT = Path(__file__).resolve().parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from pet import cli  # noqa: E402


def fixture_state(**pet_overrides):
    pet = {
        "name": "Pip",
        "stage": "adult",
        "stage_index": 3,
        "level": 12,
        "xp": 1234,
        "xp_next_stage": 3000,
        "health": 85,
        "mood": "thriving",
    }
    pet.update(pet_overrides)
    return {
        "schema_version": 1,
        "generated_at": "2026-12-12T00:30:00Z",
        "username": "GeltraxGT",
        "source": "github-graphql+public-events",
        "totals": {
            "commits_12m": 900,
            "pull_requests_opened_12m": 20,
            "pull_requests_merged_12m": 15,
            "reviews_12m": 10,
            "issues_opened_12m": 5,
            "issues_closed_12m": 4,
            "contributions_12m": 950,
        },
        "recent": {
            "commits_7d": 21,
            "commits_28d": 80,
            "active_days_28d": 20,
            "last_active_date": "2026-12-12",
            "days_since_active": 0,
        },
        "pet": pet,
        "feeding_log": [],
    }


def load_refresh():
    spec = importlib.util.spec_from_file_location(
        "refresh", REPO_ROOT / "scripts" / "refresh.py"
    )
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def run_cli(argv):
    stdout, stderr = io.StringIO(), io.StringIO()
    with contextlib.redirect_stdout(stdout), contextlib.redirect_stderr(stderr):
        code = cli.main(argv)
    return code, stdout.getvalue(), stderr.getvalue()


class CliTestCase(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.dir = Path(self.tmp.name)
        self.state_path = self.dir / "state.json"
        self.state_path.write_text(json.dumps(fixture_state()), encoding="utf-8")


class TestStatus(CliTestCase):
    def test_status_human_summary(self):
        code, out, err = run_cli(["status", "--state", str(self.state_path)])
        self.assertEqual(code, 0)
        self.assertEqual(err, "")
        for expected in (
            "Pip", "adult", "level 12", "Health: 85/100",
            "Mood: thriving", "XP: 1234", "next stage at 3000",
            "Last active: 2026-12-12", "0 days ago",
        ):
            self.assertIn(expected, out)

    def test_status_json_prints_state(self):
        code, out, _ = run_cli(
            ["status", "--state", str(self.state_path), "--json"]
        )
        self.assertEqual(code, 0)
        self.assertEqual(json.loads(out), fixture_state())

    def test_status_final_stage_and_no_last_active(self):
        state = fixture_state(stage="legendary", stage_index=5, xp_next_stage=None)
        state["recent"] = {
            "commits_7d": 0, "commits_28d": 0, "active_days_28d": 0,
            "last_active_date": None, "days_since_active": 99,
        }
        self.state_path.write_text(json.dumps(state), encoding="utf-8")
        code, out, _ = run_cli(["status", "--state", str(self.state_path)])
        self.assertEqual(code, 0)
        self.assertIn("final stage", out)
        self.assertIn("Last active: unknown", out)

    def test_missing_state_exits_1_with_clear_stderr(self):
        missing = self.dir / "nope.json"
        code, out, err = run_cli(["status", "--state", str(missing)])
        self.assertEqual(code, 1)
        self.assertEqual(out, "")
        self.assertIn("not found", err)
        self.assertIn(str(missing), err)

    def test_invalid_json_state_exits_1(self):
        self.state_path.write_text("{not json", encoding="utf-8")
        code, _, err = run_cli(["status", "--state", str(self.state_path)])
        self.assertEqual(code, 1)
        self.assertIn("not valid JSON", err)

    def test_state_missing_pet_exits_1(self):
        self.state_path.write_text(json.dumps({"schema_version": 1}), encoding="utf-8")
        code, _, err = run_cli(["status", "--state", str(self.state_path)])
        self.assertEqual(code, 1)
        self.assertIn("'pet'", err)


class TestRender(CliTestCase):
    def stub_render(self, svg="<svg><title>Pip</title></svg>"):
        module = types.ModuleType("pet.render")
        module.render_svg = lambda state: svg
        return mock.patch.dict(sys.modules, {"pet.render": module})

    def test_render_writes_svg_file(self):
        out_path = self.dir / "nested" / "pet.svg"
        with self.stub_render():
            code, out, err = run_cli(
                ["render", "--state", str(self.state_path), "--out", str(out_path)]
            )
        self.assertEqual(code, 0)
        self.assertEqual(err, "")
        self.assertIn(str(out_path), out)
        self.assertEqual(
            out_path.read_text(encoding="utf-8"),
            "<svg><title>Pip</title></svg>\n",
        )

    def test_render_missing_state_exits_1(self):
        with self.stub_render():
            code, _, err = run_cli(
                ["render", "--state", str(self.dir / "nope.json"),
                 "--out", str(self.dir / "pet.svg")]
            )
        self.assertEqual(code, 1)
        self.assertIn("not found", err)
        self.assertFalse((self.dir / "pet.svg").exists())

    def test_render_failure_exits_1(self):
        module = types.ModuleType("pet.render")

        def boom(state):
            raise RuntimeError("sprite missing")

        module.render_svg = boom
        with mock.patch.dict(sys.modules, {"pet.render": module}):
            code, _, err = run_cli(
                ["render", "--state", str(self.state_path),
                 "--out", str(self.dir / "pet.svg")]
            )
        self.assertEqual(code, 1)
        self.assertIn("rendering failed", err)


class TestUsage(unittest.TestCase):
    def assert_usage_error(self, argv):
        with contextlib.redirect_stdout(io.StringIO()), \
                contextlib.redirect_stderr(io.StringIO()):
            with self.assertRaises(SystemExit) as ctx:
                cli.main(argv)
        self.assertEqual(ctx.exception.code, 2)

    def test_no_command_is_usage_error(self):
        self.assert_usage_error([])

    def test_unknown_command_is_usage_error(self):
        self.assert_usage_error(["dance"])

    def test_unknown_flag_is_usage_error(self):
        self.assert_usage_error(["status", "--bogus"])


class TestBinPet(unittest.TestCase):
    def test_bin_pet_is_executable_with_shebang(self):
        wrapper = REPO_ROOT / "bin" / "pet"
        self.assertTrue(wrapper.exists())
        self.assertTrue(os.access(wrapper, os.X_OK), "bin/pet must be executable")
        first_line = wrapper.read_text(encoding="utf-8").splitlines()[0]
        self.assertTrue(first_line.startswith("#!"))
        self.assertIn("python3", first_line)


class TestUpdateHistory(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.refresh = load_refresh()

    def test_append_new_date(self):
        history = self.refresh.update_history([], fixture_state())
        self.assertEqual(
            history,
            [{"date": "2026-12-12", "health": 85, "xp": 1234,
              "stage": "adult", "mood": "thriving"}],
        )

    def test_same_date_dedupes_and_replaces(self):
        history = self.refresh.update_history([], fixture_state())
        updated = fixture_state(health=40, mood="hungry")
        history = self.refresh.update_history(history, updated)
        self.assertEqual(len(history), 1)
        self.assertEqual(history[0]["health"], 40)
        self.assertEqual(history[0]["mood"], "hungry")

    def test_sorted_oldest_first_and_input_not_mutated(self):
        later = fixture_state()
        earlier = fixture_state()
        earlier["generated_at"] = "2026-12-01T00:30:00Z"
        original = self.refresh.update_history([], later)
        snapshot = [dict(entry) for entry in original]
        history = self.refresh.update_history(original, earlier)
        self.assertEqual(
            [entry["date"] for entry in history],
            ["2026-12-01", "2026-12-12"],
        )
        self.assertEqual(original, snapshot)

    def test_capped_at_365(self):
        history = []
        for i in range(400):
            year = 2024 + i // 336
            month = (i // 28) % 12 + 1
            day = i % 28 + 1
            history.append(
                {"date": f"{year:04d}-{month:02d}-{day:02d}",
                 "health": 1, "xp": 1, "stage": "egg", "mood": "hungry"}
            )
        result = self.refresh.update_history(history, fixture_state())
        self.assertEqual(len(result), 365)
        self.assertEqual(result[-1]["date"], "2026-12-12")
        dates = [entry["date"] for entry in result]
        self.assertEqual(dates, sorted(dates))

    def test_bad_generated_at_rejected(self):
        state = fixture_state()
        state["generated_at"] = "not-a-date"
        with self.assertRaises(ValueError):
            self.refresh.update_history([], state)


class TestRefreshMain(unittest.TestCase):
    def test_missing_token_errors_clearly(self):
        refresh = load_refresh()
        stderr = io.StringIO()
        with mock.patch.dict(os.environ, {}, clear=True), \
                contextlib.redirect_stderr(stderr):
            code = refresh.main()
        self.assertEqual(code, 1)
        self.assertIn("GITHUB_TOKEN", stderr.getvalue())


if __name__ == "__main__":
    unittest.main()
