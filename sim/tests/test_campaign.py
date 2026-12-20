"""Regression checks for per-unit provenance and binding-grid selection."""
import csv
from contextlib import redirect_stderr, redirect_stdout
from io import StringIO
import sys
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from harness.runner import PointResult
from harness.testbench import freeze, load
from sg13g2 import campaign
from sg13g2.benches import LINE_DRIVE_LIMITS, LIMITS


class CampaignTests(unittest.TestCase):
    def test_manifest_and_csv_gates_match(self):
        for experiment, limits in LIMITS.items():
            checks = load(campaign.SIM_DIR / experiment).checks
            self.assertEqual(limits, {
                name: {k: v for k, v in spec.items() if k in ("min", "max")}
                for name, spec in checks.items()
            })

    def test_no_write_fails_on_limits_and_execution_errors(self):
        tb = load(campaign.SIM_DIR / "tx-off")
        points = campaign.build_points(tb, ["tt"], [25], [3.0])
        result = PointResult(points[0], "ok", {"rin_p": 1e6, "rin_m": 1e6})
        errors = StringIO()
        with redirect_stderr(errors), redirect_stdout(StringIO()):
            self.assertEqual(campaign.report_disposable(tb, points, [result]), 0)
            result.measurements["rin_m"] = 103.36
            self.assertEqual(campaign.report_disposable(tb, points, [result]), 1)
            self.assertIn("rin_m min", errors.getvalue())
            result.status = "failed"
            self.assertEqual(campaign.report_disposable(tb, points, [result]), 1)
            self.assertEqual(campaign.report_disposable(tb, points, []), 1)

    def test_bindings_and_failed_trial_export_use_original_ids(self):
        tb = load(campaign.SIM_DIR / "tx-line-drive")
        points = campaign.build_points(tb, None, None, None)
        metrics = {}
        for name, limits in LINE_DRIVE_LIMITS.items():
            if "min" in limits and "max" in limits:
                metrics[name] = (limits["min"] + limits["max"]) / 2
            elif "min" in limits:
                metrics[name] = 1.0
            else:
                metrics[name] = limits["max"] - 0.1
        results = [PointResult(p, "ok", dict(metrics)) for p in points]
        # Put each constraint at a different corner to detect a shared
        # hardcoded binding or a row joined by its position in the CSV.
        results[0].measurements["voh_m_note"] = 2.65
        results[1].measurements["iv_lo_p_excess"] = 0.12
        results[2].measurements["rf_ratio_p_max"] = 1.27
        results[3].measurements["rf_ratio_m_min"] = 0.85
        groups = ["TX-DC", "TX-Z", "TX-EDGE upper", "TX-EDGE lower"]
        with TemporaryDirectory() as tmp:
            bundle = Path(tmp)
            freeze(tb, bundle / "_batch/frozen")
            (bundle / campaign.DUT_PATH.name).write_bytes(campaign.DUT_PATH.read_bytes())
            campaign.export_metrics(bundle, tb.experiment, reversed(results))
            populations = [{"binding": group} for group in groups]
            campaign.resolve_bindings(populations, bundle)
            for population, point in zip(populations, points):
                self.assertEqual((population["corner"], population["temp_c"], population["vdd33"]),
                                 (point.corner.name, point.temp_c, point.vdd))
                self.assertIn(point.corner_id, population["source"])

            # A simulator can emit measurements before it exits with an error.
            results[0].status = "failed"
            path = campaign.export_metrics(bundle, tb.experiment, results)
            with path.open() as handle:
                rows = list(csv.DictReader(handle))
            self.assertEqual([r["corner_id"] for r in rows], [p.corner_id for p in points])
            self.assertEqual((rows[0]["status"], rows[0]["verdict"], rows[0]["voh_m_note"]),
                             ("failed", "error", ""))
            self.assertEqual(rows[1]["verdict"], "fail")
            with self.assertRaises(campaign.CampaignError):
                campaign.resolve_bindings(populations, bundle)
