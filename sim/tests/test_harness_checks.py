"""The manifest check schema (``min`` / ``max`` / ``description`` only) and
the harness limit evaluator that grades evidence with it."""

import json
import math
import sys
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from harness.corners import CORNERS, build_grid
from harness.pdk import Pdk
from harness.report import (
    analyze_results,
    build_record,
    describe_failure,
    evaluate_checks,
    render_markdown,
)
from harness.runner import PointResult
from harness.testbench import CHECK_KEYS, LIMIT_KEYS, has_executable_limit, load
from sg13g2.deck import load as load_bench

SIM_DIR = Path(__file__).resolve().parents[1]
REMOVED_KEYS = ("max_spread_pct", "min_spread_pct", "min_spread_pct_by_axis", "max_spread_pct_by_axis")
CHARACTERIZATION = {"record_kind": "characterization", "data_provenance": "unit test"}
GIT = {"commit": "0" * 40, "short": "0000000", "branch": "test", "dirty": False}


def write_manifest(root: Path, slug: str, checks: dict, evidence: dict | None = None) -> Path:
    """``<root>/<slug>/testbench/`` holding a manifest with ``checks`` beside
    an empty fragment ``tb.spice``; returns the directory."""
    directory = root / slug / "testbench"
    directory.mkdir(parents=True)
    (directory / "tb.spice").write_text("* empty\n")
    manifest = {"name": "grid", "netlist": "tb.spice", "measure": {"out": "v(out)"}, "checks": checks}
    if evidence is not None:
        manifest["evidence"] = evidence
    (directory / "tb.json").write_text(json.dumps(manifest))
    return directory


class ManifestChecks(unittest.TestCase):
    def setUp(self):
        self._tmp = TemporaryDirectory()
        self.root = Path(self._tmp.name).resolve()
        self.addCleanup(self._tmp.cleanup)

    def test_a_check_carries_min_max_and_description_only(self):
        self.assertEqual(CHECK_KEYS, ("min", "max", "description"))
        self.assertEqual(LIMIT_KEYS, ("min", "max"))
        checks = {"out": {"min": 0, "max": 1.5, "description": "output level"}}
        self.assertEqual(load(write_manifest(self.root, "grid", checks)).checks, checks)

    def test_a_spread_key_is_rejected_as_an_unknown_check_key(self):
        cases = [(key, 5) for key in REMOVED_KEYS]
        cases += [(key, {"temperature": 5}) for key in REMOVED_KEYS if key.endswith("_by_axis")]
        for index, (key, value) in enumerate(cases):
            with self.subTest(key=key, value=value), self.assertRaisesRegex(
                    ValueError, rf"tb\.json: check 'out' has unknown key\(s\) {key}; "
                               r"known: min, max, description"):
                load(write_manifest(self.root, f"case{index}", {"out": {"min": 0, key: value}}))

    def test_a_description_alone_is_not_an_executable_limit(self):
        with self.assertRaisesRegex(
                ValueError, r"must define at least one executable limit in 'checks' \(one of min, max\)"):
            load(write_manifest(self.root, "prose", {"out": {"description": "report only"}}))
        tb = load(write_manifest(self.root, "characterized",
                                 {"out": {"description": "report only"}}, CHARACTERIZATION))
        self.assertTrue(tb.evidence.is_characterization)

    def test_a_zero_limit_is_an_executable_limit(self):
        self.assertFalse(has_executable_limit({}))
        self.assertFalse(has_executable_limit({"out": {"description": "prose"}}))
        self.assertTrue(has_executable_limit({"out": {"min": 0}}))
        self.assertTrue(has_executable_limit({"out": {"max": 0.0, "description": "prose"}}))
        self.assertEqual(load(write_manifest(self.root, "zero", {"out": {"min": 0}})).checks,
                         {"out": {"min": 0}})

    def test_every_shipped_manifest_loads_on_the_remaining_keys(self):
        for path in sorted(SIM_DIR.glob("*/testbench/tb.json")):
            with self.subTest(manifest=str(path.relative_to(SIM_DIR))):
                for spec in load_bench(path.parent.parent).checks.values():
                    self.assertLessEqual(set(spec), {"min", "max", "description"})


class LimitEvaluator(unittest.TestCase):
    def setUp(self):
        self._tmp = TemporaryDirectory()
        self.root = Path(self._tmp.name).resolve()
        self.addCleanup(self._tmp.cleanup)
        self.points = build_grid([CORNERS["tt"], CORNERS["ss"]], [-40.0, 25.0], [3.3])
        self.at = [point.corner_id for point in self.points]
        self.checks = {"out": {"min": 1.0, "max": 2.0, "description": "level"}}
        self.pdk = Pdk(name="ihp-sg13g2", path=self.root, variant="ihp-sg13g2", source="unit test",
                       model_lib_rel="libs.tech/ngspice/models/cornerMOSlv.lib")

    def result(self, index, value, status="ok"):
        return PointResult(self.points[index], status, {"out": value})

    def test_each_limit_is_checked_on_every_completed_point(self):
        results = [
            self.result(0, 0.5),
            self.result(1, 2.5),
            self.result(2, 1.5),
            self.result(3, 9.0, "failed"),
        ]
        failures = evaluate_checks(self.checks, results)
        self.assertEqual(failures, [
            {"measurement": "out", "kind": "min", "limit": 1.0, "value": 0.5, "at": self.at[0]},
            {"measurement": "out", "kind": "max", "limit": 2.0, "value": 2.5, "at": self.at[1]},
        ])
        self.assertEqual([describe_failure(failure) for failure in failures],
                         ["out min=1 (got 0.5)", "out max=2 (got 2.5)"])
        self.assertEqual(evaluate_checks(self.checks, [results[2], results[3]]), [])

    def test_a_nonfinite_limit_or_value_is_a_failure_not_a_silent_pass(self):
        note = "nonfinite limit or value -- cannot compare"
        for value in (math.nan, math.inf):
            with self.subTest(value=value):
                results = [self.result(0, value), self.result(1, 1.5)]
                failure, = evaluate_checks(self.checks, results)
                self.assertEqual(
                    {key: item for key, item in failure.items() if key != "value"},
                    {"measurement": "out", "kind": "min/max", "limit": {"min": 1.0, "max": 2.0},
                     "at": self.at[0], "note": note},
                )
                self.assertFalse(math.isfinite(failure["value"]))
        results = [self.result(0, 1.5), self.result(1, 1.5)]
        failures = evaluate_checks({"out": {"min": 1.0, "max": math.inf}}, results)
        self.assertEqual([failure["at"] for failure in failures], self.at[:2])
        self.assertEqual({failure["note"] for failure in failures}, {note})
        self.assertEqual(describe_failure(failures[0]), "out min/max: " + note)

    def test_the_analysis_and_record_carry_no_sensitivity_table(self):
        tb = load(write_manifest(self.root, "grid", self.checks))
        points = build_grid([CORNERS["tt"], CORNERS["ss"]], [25.0], [3.3])
        results = [PointResult(points[0], "ok", {"out": 0.5}), PointResult(points[1], "ok", {"out": 1.5})]
        analysis = analyze_results(tb, points, results)
        self.assertEqual(sorted(analysis), ["failures", "n_ok", "reconciliation", "summary"])
        record = build_record(tb, self.pdk, points, results, "ngspice-47", self.root,
                              "20260101-000000-abcdef0", "2026-01-01T00:00:00+00:00", 0.0, git=GIT)
        self.assertNotIn("sensitivity", record)
        self.assertEqual(record["status"], "fail")
        self.assertEqual(record["summary"]["out"]["spread_pct"], 100.0)
        markdown = render_markdown(record)
        self.assertIn("- out min=1 (got 0.5)", markdown)
        self.assertIn("- `out`: min 0.5 (@tt_25c_3.30v), max 1.5 (@ss_25c_3.30v), "
                      "mean 1, spread 100%", markdown)
        with self.assertRaises(TypeError):
            analyze_results(tb, points, results, allow_unswept_axes=True)
        with self.assertRaises(TypeError):
            build_record(tb, self.pdk, points, results, "ngspice-47", self.root,
                         "20260101-000000-abcdef0", "2026-01-01T00:00:00+00:00", 0.0, git=GIT,
                         allow_unswept_axes=True)
        with self.assertRaises(TypeError):
            evaluate_checks(self.checks, results, analysis["summary"], {})


if __name__ == "__main__":
    unittest.main()
