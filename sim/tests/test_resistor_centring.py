"""Resistor mismatch re-centring (DR-0006): which instances, which decks."""

from __future__ import annotations

from contextlib import redirect_stderr, redirect_stdout
from dataclasses import replace
import hashlib
from io import StringIO
import json
import shutil
import sys
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from harness.corners import Corner, PvtPoint, resolve_corners
from sg13g2 import campaign, resistor_probe
from sg13g2.corners import mismatch_corner, register_corners
from sg13g2.deck import (REPO_ROOT, compose_deck, dut_path, load, resistor_centring_lines,
                         resistor_instances, strip_resistor_centring)
from tests.test_deck import PDK, POINT

SIM = Path(__file__).resolve().parents[1]

NETLIST = """* a leaf with a resistor, instantiated twice through a wrapper
.subckt leaf a b mm_en=1
XR a b 0 rppd w=1u
+ l=2u mm_ok={mm_en}  ; continued card
XM a b 0 0 sg13_hv_nmos w=1u l=1u
.ends
.subckt wrap a b unused=1
Xone a b leaf
Xtwo a b leaf mm_en=0
.ends
XDUT p n wrap
XREF p 0 0 rhigh w=1u l=1u
"""


def mismatch_decks(experiment: str, *, mismatch: bool = True) -> str:
    register_corners()
    corner = resolve_corners(["tt"])[0]
    corner = mismatch_corner(corner) if mismatch else corner
    return compose_deck(load(SIM / experiment), PDK, PvtPoint(corner, 25.0, 3.3), seed=1)


class InstanceTests(unittest.TestCase):
    def test_nested_and_top_level_instances_are_found(self):
        self.assertEqual([device for device, _ in resistor_instances(NETLIST)],
                         ["n.xdut.xone.xr.nr1", "n.xdut.xtwo.xr.nr1", "n.xref.nr1"])

    def test_every_count_of_every_instance_is_shifted_by_one(self):
        lines = resistor_centring_lines(NETLIST)
        self.assertEqual(len(lines), 9)
        self.assertIn("alter n.xref.nr1 nsmm_l = @n.xref.nr1[nsmm_l] - 1", lines)
        controls = [".control", "setseed 1", "reset", *lines, "op", ".endc"]
        self.assertEqual(strip_resistor_centring(controls, lines, 1), [".control", "op", ".endc"])
        with self.assertRaisesRegex(ValueError, "resistor centring"):
            strip_resistor_centring([*controls[:-1], "alter n.xref.nr1 nsmm_l = 0", ".endc"], lines, 1)

    def test_equivalent_ngspice_spellings_give_the_same_deck(self):
        forms = {
            "spaced assignment": NETLIST.replace("w=1u\n+ l=2u", "w = 1u\n+ l =2u"),
            "params keyword": NETLIST.replace("rppd w=1u", "rppd params: w=1u"),
            "macro / eom": NETLIST.replace(".subckt", ".macro").replace(".ends", ".eom"),
            "comment inside a continuation": NETLIST.replace("w=1u\n+", "w=1u $ width\n* note\n\n+"),
            "dollar comment on wrapper": NETLIST.replace("XDUT p n wrap", "XDUT p n wrap $stage\n+ unused=1"),
            "slash comment on wrapper": NETLIST.replace("XDUT p n wrap", "XDUT p n wrap //stage\n+ unused=1"),
            "attached slash comment": NETLIST.replace("XDUT p n wrap", "XDUT p n wrap//stage\n+ unused=1"),
        }
        leaf = NETLIST[NETLIST.index(".subckt leaf"):NETLIST.index(".subckt wrap")]
        forms["nested definition"] = NETLIST.replace(leaf, "").replace(".subckt wrap a b unused=1\n",
                                                                      ".subckt wrap a b unused=1\n" + leaf)
        tb = load(SIM / "rx-mismatch")
        register_corners()
        point = PvtPoint(mismatch_corner(resolve_corners(["tt"])[0]), 25.0, 3.3)

        def alters(text: str) -> list[str]:
            with TemporaryDirectory() as tmp:
                design = Path(tmp) / "design.spice"
                design.write_text(text)
                deck = compose_deck(tb, PDK, point, seed=1, design_path=design)
            return [line for line in deck.splitlines() if line.startswith("alter n.")]

        expected = alters(NETLIST)
        self.assertEqual(len(expected), 9)
        for name, text in forms.items():
            with self.subTest(name):
                self.assertNotEqual(text, NETLIST)
                self.assertEqual(alters(text), expected)

    def test_conditional_instance_inventory_is_refused(self):
        text = NETLIST.replace(
            "XR a b 0 rppd w=1u\n+ l=2u mm_ok={mm_en}  ; continued card",
            ".if (1)\nXR a b 0 rppd w=1u l=2u\n.else\nXR a b 0 rhigh w=1u l=2u\n.endif",
        )
        register_corners()
        point = PvtPoint(mismatch_corner(resolve_corners(["tt"])[0]), 25.0, 3.3)
        with TemporaryDirectory() as tmp:
            design = Path(tmp) / "design.spice"
            design.write_text(text)
            with self.assertRaisesRegex(ValueError, "conditional netlist"):
                compose_deck(load(SIM / "rx-mismatch"), PDK, point, seed=1, design_path=design)


class PinTests(unittest.TestCase):
    def test_centring_is_scoped_to_the_pinned_pdk_release(self):
        pin = json.loads((SIM / "toolchain.json").read_text())["pdk_version"]
        self.assertEqual(pin, "0.3.0", "DR-0006 'Retirement': later releases centre the resistor "
                         "draws upstream; remove or re-justify the re-centring with the pin bump")

    def test_resolved_release_is_checked_by_campaign_deck_writer_and_probe(self):
        register_corners()
        corner = resolve_corners(["tt"])[0]
        mismatch = PvtPoint(mismatch_corner(corner), 25.0, 3.3)
        tb = load(SIM / "rpu-mismatch")
        for version in ("0.4.0", "unknown"):
            with self.subTest(version), TemporaryDirectory() as tmp:
                pdk = replace(PDK, version=version)
                deck_dir = Path(tmp) / "decks"
                with self.assertRaisesRegex(ValueError, "DR-0006.*requires.*0.3.0"):
                    campaign.write_decks(tb, pdk, [mismatch], deck_dir, style="klt")
                self.assertFalse(list(deck_dir.glob(f"{mismatch.corner_id}.spice")))
                with self.assertRaisesRegex(ValueError, "DR-0006.*requires.*0.3.0"):
                    resistor_probe.deck(pdk, [])
        pdk = replace(PDK, version="0.4.0")
        mos_only = Corner("mos_mm_only", ("mos_tt_mismatch", "mos_tt_mismatch", "res_typ"))
        for plain_resistors in (corner, mos_only):
            deck = compose_deck(tb, pdk, PvtPoint(plain_resistors, 25.0, 3.3))
            self.assertNotIn("alter n.", deck)

    def test_drift_override_refuses_before_preparing_a_campaign(self):
        point = replace(POINT, corner=mismatch_corner(POINT.corner))
        with (
            patch.object(campaign, "find_sg13g2_pdk", return_value=replace(PDK, version="0.4.0")),
            patch.object(campaign, "ngspice_version", return_value="ngspice-47"),
            patch.object(campaign, "reserve_record_id") as reserve,
        ):
            with self.assertRaisesRegex(ValueError, "DR-0006.*requires.*0.3.0"):
                campaign.execute("rpu-mismatch", backend="local", points=[point], allow_toolchain_drift=True)
            reserve.assert_not_called()


class BatchPinTests(unittest.TestCase):
    # Use a recorded single-job report so the acceptance case tracks the fleet's JSON contract.
    report_path = SIM / "rx-diff/corners/20261224-140820-35c1768/_batch/report.json"

    def setUp(self):
        self.report = json.loads(self.report_path.read_text())
        self.remote = self.report["environment"]["remote"]
        self.worker = self.remote["worker_environment"]
        self.unit_ids = [unit["id"] for unit in self.report["units"]]

    def test_batch_release_checks_every_shard(self):
        self.assertIn("0.3.0", campaign.verify_batch_resistor_release(self.report, PDK.variant))
        wrong = dict(self.worker["pdk"], stamp_text="store:0.4.0",
                     stamp_sha256=hashlib.sha256(b"0.4.0").hexdigest())
        other = {"index": 1, "job_id": "B", "unit_ids": self.unit_ids[20:],
                 "remote": {"job_id": "B", "worker_environment": dict(self.worker, pdk=wrong)}}
        self.remote.update(split=True, shard_count=2, shards=[
            {"index": 0, "job_id": "A", "unit_ids": self.unit_ids[:20], "worker_pdk": self.worker["pdk"]},
            other,
        ])
        with self.assertRaisesRegex(campaign.CampaignError, "batch job 2.*0.4.0"):
            campaign.verify_batch_resistor_release(self.report, PDK.variant, set(self.unit_ids))
        other["remote"]["worker_environment"]["pdk"] = self.worker["pdk"]
        self.assertIn("0.3.0", campaign.verify_batch_resistor_release(self.report, PDK.variant, set(self.unit_ids)))
        self.remote["shards"].pop()
        with self.assertRaisesRegex(campaign.CampaignError, "incomplete shard report"):
            campaign.verify_batch_resistor_release(self.report, PDK.variant, set(self.unit_ids))

    def test_shards_must_partition_the_returned_units_and_name_distinct_jobs(self):
        first = {"index": 0, "job_id": "A", "unit_ids": self.unit_ids[:20], "worker_pdk": self.worker["pdk"]}
        second = {"index": 1, "job_id": "B", "unit_ids": self.unit_ids[20:], "worker_pdk": self.worker["pdk"]}
        self.remote.update(split=True, shard_count=2)
        for bad in (first, dict(second, index=0), dict(second, job_id="A"), dict(second, job_id=""),
                    dict(second, remote={"job_id": "A", "worker_environment": self.worker}),
                    dict(second, remote={"worker_environment": self.worker}), dict(second, unit_ids=[]),
                    dict(second, unit_ids=self.unit_ids[21:]), dict(second, unit_ids=self.unit_ids[19:]),
                    dict(second, unit_ids=[*self.unit_ids[20:], self.unit_ids[-1]]),
                    dict(second, unit_ids=[*self.unit_ids[20:-1], "unrequested"])):
            with self.subTest(index=bad["index"], ids=bad["unit_ids"]), self.assertRaises(campaign.CampaignError):
                self.remote["shards"] = [first, bad]
                campaign.verify_batch_resistor_release(self.report, PDK.variant, set(self.unit_ids))

        self.remote["shards"] = [first, second]
        units = self.report["units"]
        for bad in (units[:-1], [*units, units[-1]], [*units[:-1], dict(units[-1], id="unrequested")]):
            self.report["units"] = bad
            with self.assertRaises(campaign.CampaignError):
                campaign.verify_batch_resistor_release(self.report, PDK.variant, set(self.unit_ids))

    def test_unusable_worker_stamps_fail_closed(self):
        stamp = self.worker["pdk"]
        for worker in (
            None,
            dict(self.worker, capture="absent"),
            dict(self.worker, pdk=dict(stamp, variant="another-variant")),
            dict(self.worker, pdk=dict(stamp, stamp_scope="image")),
            dict(self.worker, pdk=dict(stamp, models_staged=True)),
            dict(self.worker, pdk=dict(stamp, stamp_scheme="sources-sha256")),
            dict(self.worker, pdk=dict(stamp, stamp_sha256=None)),
        ):
            with self.subTest(worker=worker), self.assertRaisesRegex(campaign.CampaignError, "batch job 1"):
                self.remote["worker_environment"] = worker
                campaign.verify_batch_resistor_release(self.report, PDK.variant, set(self.unit_ids))

    def test_campaign_checks_batch_provenance_before_grading_or_recording(self):
        for no_write in (True, False):
            with self.subTest(no_write=no_write), TemporaryDirectory() as tmp:
                path = Path(tmp) / "tx-param-check"
                tb = replace(load(SIM / path.name), directory=path / "testbench")
                point = replace(POINT, corner=mismatch_corner(POINT.corner))
                with (
                    patch.object(campaign, "find_sg13g2_pdk", return_value=PDK),
                    patch.object(campaign, "ngspice_version", return_value="ngspice-47"),
                    patch.object(campaign, "run_klt", return_value={"units": [{"id": point.corner_id, "status": "pass"}]}),
                    patch.object(campaign, "collect") as collect,
                    redirect_stdout(StringIO()),
                    self.assertRaisesRegex(campaign.CampaignError, "DR-0006 requires verified"),
                ):
                    campaign.execute(tb, backend="batch", points=[point], seeds={point.corner_id: 1},
                                     no_write=no_write, subset_reason="regression probe", allow_toolchain_drift=True)
                collect.assert_not_called()
                self.assertFalse(list((path / "records").glob("*.md")))

    def test_probe_gates_successful_batch_stdout_on_worker_provenance(self):
        source = SIM / "res-centring/corners/20261228-175232-bb128c4/probe.log"
        report = {"environment": {}, "units": [{"id": "probe", "status": "pass"}]}

        def submit(request, backend, outdir, report_path, transcript, *, pdk):
            unit = outdir / "probe"
            unit.mkdir(parents=True)
            shutil.copyfile(source, unit / "stdout.bin")
            return report

        with (
            TemporaryDirectory() as tmp,
            patch.object(resistor_probe, "EXPERIMENT_DIR", Path(tmp)),
            patch.object(resistor_probe, "find_sg13g2_pdk", return_value=PDK),
            patch.object(resistor_probe, "run_klt", side_effect=submit),
            patch.object(resistor_probe, "library_differences", return_value=[]),
            patch.object(resistor_probe, "ngspice_version", return_value="ngspice-47"),
            redirect_stdout(StringIO()),
            redirect_stderr(StringIO()) as stderr,
        ):
            records = Path(tmp) / "records"
            with self.assertRaises(SystemExit) as error:
                resistor_probe.main(["--backend", "batch"])
            self.assertEqual(error.exception.code, 2)
            self.assertIn("DR-0006 requires verified", stderr.getvalue())
            self.assertFalse(records.exists())
            report["environment"] = self.report["environment"]
            self.assertEqual(resistor_probe.main(["--backend", "batch"]), 0)
            record, = records.glob("*.md")
            self.assertIn("executed PDK release verified on each batch worker", record.read_text())


class DesignTests(unittest.TestCase):
    """The instances each bench's deck re-centres, against the designs."""

    def devices(self, experiment: str) -> list[str]:
        tb = load(SIM / experiment)
        return sorted(d.split(".", 1)[1][:-4] for d, _ in
                      resistor_instances(dut_path(tb).read_text(), tb.captured_netlist().decode()))

    def test_instances_per_bench(self):
        drivers = [f"xdut.xdrv_{line}.{n}" for line in "mp" for n in ("xra3", "xwp", "xwv")]
        self.assertEqual(self.devices("tx-mismatch"), [*drivers, "xdut.xrbn", "xdut.xrbp", "xdut.xrs_m", "xdut.xrs_p"])
        self.assertIn("xref", self.devices("tx-param-check"))
        self.assertEqual(self.devices("rx-mismatch"), ["xdut.xr", "xdut.xrpo"])
        self.assertEqual(self.devices("rpu-attach"),
                         [f"xdut.{n}" for n in ("xr0t", "xr1", "xr2", "xr3", "xr4", "xrb")])
        self.assertEqual(self.devices("rx-se"), [])

    def test_no_design_resistor_line_is_missed(self):
        for design in (REPO_ROOT / "design").glob("*.spice"):
            text = design.read_text()
            written = [line for line in text.splitlines()
                       if line.startswith("X") and {"rsil", "rhigh", "rppd"} & set(line.split())]
            tops = [f"Xtop {design.stem}"]
            # A card in a repeated subcircuit is one device per instantiation.
            self.assertEqual({card for _, card in resistor_instances(text, *tops)}, set(written), design.name)

    def test_only_mismatch_decks_are_recentred_and_after_reset(self):
        lines = mismatch_decks("rx-mismatch").splitlines()
        shifts = [i for i, line in enumerate(lines) if line.startswith("alter n.")]
        self.assertEqual(len(shifts), 6)
        self.assertGreater(shifts[0], lines.index("reset"))
        self.assertNotIn("alter n.", mismatch_decks("rx-mismatch", mismatch=False))

    def test_mismatch_deck_rejects_resets_in_analysis_or_prelude(self):
        register_corners()
        point = PvtPoint(mismatch_corner(resolve_corners(["tt"])[0]), 25.0, 3.3)
        tb = load(SIM / "rx-mismatch")
        with self.assertRaisesRegex(ValueError, "initial mismatch setup"):
            compose_deck(replace(tb, analyses=("RESET ; new draw", *tb.analyses)), PDK, point, seed=1)
        with self.assertRaisesRegex(ValueError, "initial mismatch setup"):
            compose_deck(tb, PDK, point, seed=1, prelude=("reset",))


class ProbeGradeTests(unittest.TestCase):
    def units(self, offset: float):
        ohms, counts = {}, {}
        ohms.update({"res_typ_plain": [100.0], "res_typ_off": [100.0 + offset], "res_typ_shipped": [101.0]})
        for seed in range(1, resistor_probe.SEEDS + 1):
            sign = 1.0 if seed % 2 else -1.0
            ohms[f"seed{seed}"] = [100.0 + seed * 1e-3]
            counts[f"seed{seed}"] = [(sign, sign, sign)]
        ohms["repeat1"], counts["repeat1"] = ohms["seed1"], counts["seed1"]
        return ohms, counts

    def test_centred_passes_and_a_shifted_population_fails(self):
        ohms, counts = self.units(0.0)
        self.assertEqual(resistor_probe.grade(ohms, counts)[0], [])
        shifted = {name: [tuple(v + 1 for v in device) for device in value] for name, value in counts.items()}
        self.assertTrue(resistor_probe.grade(ohms, shifted)[0])

    def test_a_non_finite_reading_fails_every_arm(self):
        def stdout(bad: str) -> str:
            blocks = []
            for seed in resistor_probe.drawn_seeds():
                blocks.append(f"seed {seed}")
                for arm in resistor_probe.ARMS:
                    value = "nan" if arm == bad else "-1e-3"
                    blocks.append(f"i(v{arm}0) = {value}")
                    blocks += [f"@n.x{arm}0.nr1[nsmm_{what}] = 0" for what in resistor_probe.COUNTS]
            return "\n".join(blocks) + "\n"

        resistor_probe.parse(stdout(""), 1)
        for arm in resistor_probe.ARMS:
            with self.subTest(arm), self.assertRaisesRegex(ValueError, "non-finite"):
                resistor_probe.parse(stdout(arm), 1)

    def test_a_disabled_offset_fails(self):
        self.assertTrue(resistor_probe.grade(*self.units(0.15))[0])


if __name__ == "__main__":
    unittest.main()
