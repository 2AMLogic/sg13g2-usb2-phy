"""The mismatch parameter check's comparison rules, on hand-built metrics."""

from __future__ import annotations

import gzip
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from sg13g2.benches import LINE_DRIVE_LIMITS
from sg13g2.parameter_check import compare, perturbation, sample

PVT = {name: 1.0 for name in LINE_DRIVE_LIMITS}
PVT.update({"vol_p": 0.09, "voh_p": 3.0, "z_hi_p": 34.0, "t_p_jk": 7.5, "xc_jk": 1.65, "rf_ratio_p_min": 1.0})


class CompareTests(unittest.TestCase):
    def test_identical_metrics_agree(self):
        self.assertEqual(compare(PVT, dict(PVT)), [])

    def test_small_offsets_are_within_tolerance(self):
        check = dict(PVT, vol_p=0.0905, z_hi_p=34.3, t_p_jk=7.6, xc_jk=1.60)
        self.assertEqual(compare(PVT, check), [])

    def test_row_sized_offsets_disagree(self):
        check = dict(PVT, z_hi_p=36.0, t_p_jk=8.5, xc_jk=1.9)
        self.assertEqual(sorted(name for name, *_ in compare(PVT, check)), ["t_p_jk", "xc_jk", "z_hi_p"])

    def test_missing_metric_disagrees(self):
        check = dict(PVT)
        del check["xc_kj"]
        self.assertEqual([name for name, *_ in compare(PVT, check)], ["xc_kj"])


class PerturbationTests(unittest.TestCase):
    def setUp(self):
        import tempfile

        self.tmp = tempfile.TemporaryDirectory()
        self.a = Path(self.tmp.name) / "a"
        self.b = Path(self.tmp.name) / "b"
        self.a.mkdir()
        self.b.mkdir()
        base = [f"{0.1 * i:.3f} {1.0 + 0.1 * i:.6f} {0.1 * i:.3f} {0.0:.6f}\n" for i in range(20)]
        (self.a / "wave_main.txt").write_text("".join(base))
        (self.b / "wave_main.txt").write_text("".join(base))

    def tearDown(self):
        self.tmp.cleanup()

    def test_identical_draws_do_not_perturb(self):
        self.assertEqual(perturbation(self.a, self.b), 0.0)

    def test_shifted_draw_perturbs(self):
        lines = (self.b / "wave_main.txt").read_text().splitlines(keepends=True)
        lines[10] = lines[10].replace("2.000000", "2.010000")
        (self.b / "wave_main.txt").unlink()
        with gzip.open(self.b / "wave_main.txt.gz", "wt") as handle:
            handle.writelines(lines)
        self.assertAlmostEqual(perturbation(self.a, self.b), 0.01, places=6)


if __name__ == "__main__":
    unittest.main()
