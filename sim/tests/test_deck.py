"""Deck composition guards: one definition and one print per metric, and a DUT
netlist whose subcircuits consume every parameter they declare."""

from __future__ import annotations

import re
import shutil
import subprocess
import sys
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from harness.corners import Corner, PvtPoint
from harness.pdk import Pdk
from harness.runner import parse_measurements
from harness.testbench import Testbench, _logical_lines
from sg13g2 import campaign
from sg13g2.benches import EXTRACTORS, evaluate
from sg13g2.deck import compose_deck, load

PDK = Pdk(name="sg13g2", path=Path("/nonexistent-pdk"), variant="ihp-sg13g2", source="test",
          model_lib_rel="libs.tech/ngspice/models/cornerMOSlv.lib")
POINT = PvtPoint(Corner("tt", ("mos_tt", "mos_tt", "res_typ")), 25.0, 3.3)
DESIGNS = Path(__file__).resolve().parents[2] / "design"


def control_commands(deck: str) -> list[str]:
    return [line.strip() for line in deck.split(".control", 1)[1].split(".endc", 1)[0].splitlines()]


def metric_names(commands: list[str], verb: str) -> list[str]:
    names = []
    for command in commands:
        words = command.lower().partition("=")[0].split()
        if words[:1] == [verb]:
            names.extend(word for word in words[1:] if word.startswith("m_"))
    return names


class ComposeDeckTests(unittest.TestCase):
    def compose(self, analyses, measure) -> list[str]:
        directory = Path("/nonexistent/sim/synthetic/testbench")
        tb = Testbench(
            directory=directory,
            name="synthetic",
            netlist=directory / "tb_synthetic.spice",
            analyses=tuple(analyses),
            measure=dict(measure),
            netlist_bytes=b"* synthetic fragment\n",
        )
        return control_commands(compose_deck(tb, PDK, POINT))

    def test_measure_defined_in_analyses_is_defined_and_printed_once(self):
        for definition in ("let m_probe = 1", "let m_probe=1", "let    m_probe = 1", "LET M_PROBE = 1"):
            with self.subTest(definition=definition):
                analyses = ["op", definition, "let m_other = 3", "PRINT  v(out) m_other M_PROBE", "op"]
                commands = self.compose(analyses, {"probe": "2"})
                self.assertEqual(commands[commands.index("op"):], analyses)

    def test_analysis_definition_without_a_print_is_reported_on_its_own_plot(self):
        for diagnostics in ([], ["print m_probe + 1"]):
            with self.subTest(diagnostics=diagnostics):
                commands = self.compose(["op", "let m_probe = 1", *diagnostics, "op"], {"probe": "2"})
                self.assertEqual(commands[commands.index("op"):],
                                 ["op", "let m_probe = 1", "print m_probe", *diagnostics, "op"])

    def test_measure_absent_from_analyses_is_defined_and_printed_once(self):
        commands = self.compose(
            ["dc VFP 0 3.6 0.1", "let m_rin_p = vecmin(v(fp))", "print m_rin_p"],
            {"vol_p": "v(out)[0]"},
        )
        self.assertEqual(commands[-2:], ["let m_vol_p = v(out)[0]", "print m_vol_p"])
        self.assertEqual(metric_names(commands, "let"), ["m_rin_p", "m_vol_p"])
        self.assertEqual(metric_names(commands, "print"), ["m_rin_p", "m_vol_p"])

    def test_python_measure_emits_nothing_even_when_analyses_define_it(self):
        commands = self.compose(
            ["tran 1n 1u", "let m_leak_p = vecmax(-i(VFP))", "print m_leak_p", "let m_rin_p = 1"],
            {"leak_p": "python:leak_p", "rin_p": "python:rin_p"},
        )
        self.assertEqual([c for c in commands if "m_leak_p" in c], ["let m_leak_p = vecmax(-i(VFP))", "print m_leak_p"])
        self.assertEqual([c for c in commands if "m_rin_p" in c], ["let m_rin_p = 1"])

    def test_shipped_benches_define_and_print_each_metric_once(self):
        for experiment in EXTRACTORS:
            tb = load(campaign.SIM_DIR / experiment)
            point, = campaign.build_points(tb, ["tt"], [25], [3.3])
            commands = control_commands(compose_deck(tb, PDK, point))
            definitions, prints = metric_names(commands, "let"), metric_names(commands, "print")
            with self.subTest(experiment=experiment):
                self.assertEqual(len(definitions), len(set(definitions)))
                self.assertEqual(len(prints), len(set(prints)))
                self.assertEqual(set(prints), set(definitions))

    @unittest.skipUnless(shutil.which("ngspice"), "ngspice is unavailable")
    def test_powerup_loads_accept_released_pads_and_reject_a_stuck_low_dm(self):
        tb = load(campaign.SIM_DIR / "tx-powerup")
        speeds = ("fast", "mid", "slow")
        self.assertGreaterEqual(set(tb.checks), {
            f"pad_{pad}_{bound}_{speed}"
            for pad in ("p", "m") for bound in ("min", "max") for speed in speeds
        })
        with TemporaryDirectory() as tmp:
            # Open pads isolate the fixture from any particular transistor model.
            (Path(tmp) / tb.netlist.name).write_bytes(tb.captured_netlist())
            driver = Path(tmp) / "usb2_fs_tx.spice"
            driver.write_text(
                ".subckt usb2_fs_tx p m dp dm en v33 vdd vss mm_en=1 rser_scale=1 ramp_scale=1\n"
                "Ven_h en_h vss 0\n"
                ".ends\n"
            )
            for stuck in (0, 1):
                with self.subTest(stuck_dm_low=stuck):
                    deck = compose_deck(tb, PDK, POINT, point_params={"stuck_dm_low": stuck})
                    lines = [line for line in deck.splitlines()
                             if not line.lstrip().startswith((".lib ", "pre_osdi "))]
                    lines.insert(lines.index(".endc"), "quit")
                    run = subprocess.run(["ngspice", "-b"], input="\n".join(lines) + "\n",
                                         cwd=tmp, capture_output=True, text=True, check=True, timeout=15)
                    metrics = parse_measurements(run.stdout)
                    self.assertEqual(set(metrics), set(tb.measure), run.stderr)
                    failures = evaluate(tb.checks, metrics)
                    expected = {(f"pad_m_min_{speed}", "min") for speed in speeds} if stuck else set()
                    self.assertEqual({(f["measurement"], f["kind"]) for f in failures}, expected)

    def test_tx_off_stress_uses_the_same_terminals_in_the_correct_pad_sweeps(self):
        tb = load(campaign.SIM_DIR / "tx-off")
        dc = {name: expr for name, expr in tb.measure.items() if name.startswith("st_")}
        seq = {name.removeprefix("seq_"): expr for name, expr in tb.measure.items()
               if name.startswith("seq_st_")}
        self.assertEqual(dc.keys(), seq.keys())
        for name, expr in dc.items():
            _, scope, device, _, bound = name.split("_")
            p_sweep = seq[name].replace("v(", "dc1.v(")
            m_sweep = seq[name].replace("v(", "dc2.v(")
            with self.subTest(measure=name):
                if device in ("dep", "den", "dpd"):
                    self.assertEqual(scope, "det")
                    self.assertEqual(expr, f"{bound}({p_sweep}, {m_sweep})")
                else:
                    self.assertEqual(expr, {"p": p_sweep, "m": m_sweep}[scope])

    def test_tx_off_measures_sequencing_on_the_transient_that_stops_before_recovery(self):
        tb = load(campaign.SIM_DIR / "tx-off")
        commands = control_commands(compose_deck(tb, PDK, POINT))
        short, long = (i for i, cmd in enumerate(commands) if cmd.startswith("tran "))
        sequence = next(i for i, cmd in enumerate(commands) if cmd.startswith("wrdata seq.txt "))
        recovery = next(i for i, cmd in enumerate(commands) if cmd.startswith("wrdata rec.txt "))
        save_sequence = commands.index("set tx_off_seq_plot = $curplot")
        back_to_sequence = commands.index("setplot $tx_off_seq_plot")
        self.assertEqual(commands[short], "tran 1n 1u 0 1n")
        self.assertEqual(commands[long], "tran 1n 3u 0 1n")
        self.assertLess(short, save_sequence)
        self.assertLess(save_sequence, sequence)
        self.assertLess(sequence, long)
        self.assertLess(long, recovery)
        self.assertLess(recovery, back_to_sequence)
        self.assertIn("v(xdut.xdrv_p.enp)", commands[recovery].split())
        self.assertIn("v(xdut.xdrv_m.enp)", commands[recovery].split())
        stress_names = {f"m_{name}" for name in tb.measure if name.startswith("seq_st_")}
        self.assertTrue(stress_names)
        self.assertTrue(stress_names.isdisjoint(metric_names(commands[:back_to_sequence], "let")))
        self.assertTrue(stress_names.issubset(metric_names(commands[back_to_sequence:], "let")))

    @unittest.skipUnless(shutil.which("ngspice"), "ngspice is unavailable")
    def test_tx_off_restores_the_sequencing_plot_after_two_dc_sweeps_and_recovery(self):
        tb = load(campaign.SIM_DIR / "tx-off")
        schedule = [cmd for cmd in tb.analyses if cmd.startswith(("tran ", "set ", "setplot "))]
        deck = "\n".join([
            "TX-OFF sequencing plot test",
            "Vdrive drive 0 0",
            "Vout out 0 PWL(0 0 1u 1 3u 3)",
            "Rload out 0 1k",
            ".control",
            "dc Vdrive 0 1 1",
            "dc Vdrive 0 1 1",
            *schedule,
            "let m_seq_st_probe = vecmax(v(out))",
            "print m_seq_st_probe",
            "quit",
            ".endc",
            ".end",
            "",
        ])
        run = subprocess.run(["ngspice", "-b"], input=deck, capture_output=True, text=True, check=True)
        self.assertEqual(parse_measurements(run.stdout)["seq_st_probe"], 1.0, run.stderr)


class DutNetlistTests(unittest.TestCase):
    def test_every_subcircuit_parameter_is_used_inside_its_subcircuit(self):
        for design, names in (("usb2_fs_tx.spice", ["usb2_fs_tx", "usb2_fs_lvlshev", "usb2_fs_tx_slewstage"]),
                              ("usb2_fs_rx.spice", ["usb2_fs_rx", "usb2_fs_rx_lvlshev"]),
                              ("usb2_fs_rx_se.spice", ["usb2_fs_rx_se", "usb2_fs_rx_se_chan"]),
                              ("usb2_fs_rpu.spice", ["usb2_fs_rpu", "usb2_fs_rpu_lvlshev"])):
            with self.subTest(design=design):
                self.check_parameters(DESIGNS / design, names)

    def check_parameters(self, path: Path, names: list[str]) -> None:
        blocks, current = [], None
        for _, card in _logical_lines(path.read_text()):
            fields = card.split()
            if fields[0].lower() == ".subckt":
                current = (fields[1], [f.split("=", 1)[0] for f in fields[2:] if "=" in f], [])
            elif fields[0].lower() == ".ends":
                blocks.append((*current[:2], " ".join(current[2])))
                current = None
            elif current is not None:
                current[2].append(card)
        self.assertEqual([name for name, _, _ in blocks], names)
        for name, params, body in blocks:
            for param in params:
                with self.subTest(subcircuit=name, parameter=param):
                    self.assertRegex(body, rf"(?<![\w.]){re.escape(param)}(?!\w)")


if __name__ == "__main__":
    unittest.main()
