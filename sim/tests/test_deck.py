"""Deck composition guards: one definition and one print per metric, and a DUT
netlist whose subcircuits consume every parameter they declare."""

from __future__ import annotations

import re
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from harness.corners import Corner, PvtPoint
from harness.pdk import Pdk
from harness.testbench import Testbench, _logical_lines, load
from sg13g2 import campaign
from sg13g2.benches import LIMITS
from sg13g2.deck import compose_deck

PDK = Pdk(name="sg13g2", path=Path("/nonexistent-pdk"), variant="ihp-sg13g2", source="test",
          model_lib_rel="libs.tech/ngspice/models/cornerMOSlv.lib")
POINT = PvtPoint(Corner("tt", ("mos_tt", "mos_tt", "res_typ")), 25.0, 3.3)
DUT = Path(__file__).resolve().parents[2] / "design" / "usb2_fs_tx.spice"


def control_commands(deck: str) -> list[str]:
    return [line.strip() for line in deck.split(".control", 1)[1].split(".endc", 1)[0].splitlines()]


def metric_names(commands: list[str], verb: str) -> list[str]:
    return [command.split()[1] for command in commands if command.startswith(f"{verb} m_")]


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
        commands = self.compose(
            ["dc VFP 0 3.6 0.1", "let m_rin_p = vecmin(v(fp))", "print m_rin_p", "tran 1n 1u"],
            {"rin_p": "vecmin(v(fp)) * 2"},
        )
        self.assertEqual(metric_names(commands, "let"), ["m_rin_p"])
        self.assertEqual([c for c in commands if c.startswith("let m_rin_p")], ["let m_rin_p = vecmin(v(fp))"])
        self.assertEqual(metric_names(commands, "print"), ["m_rin_p"])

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
        for experiment in LIMITS:
            tb = load(campaign.SIM_DIR / experiment)
            point, = campaign.build_points(tb, ["tt"], [25], [3.3])
            commands = control_commands(compose_deck(tb, PDK, point))
            definitions, prints = metric_names(commands, "let"), metric_names(commands, "print")
            with self.subTest(experiment=experiment):
                self.assertEqual(len(definitions), len(set(definitions)))
                self.assertEqual(len(prints), len(set(prints)))
                self.assertEqual(set(prints), set(definitions))


class DutNetlistTests(unittest.TestCase):
    def test_every_subcircuit_parameter_is_used_inside_its_subcircuit(self):
        blocks, current = [], None
        for _, card in _logical_lines(DUT.read_text()):
            fields = card.split()
            if fields[0].lower() == ".subckt":
                current = (fields[1], [f.split("=", 1)[0] for f in fields[2:] if "=" in f], [])
            elif fields[0].lower() == ".ends":
                blocks.append((*current[:2], " ".join(current[2])))
                current = None
            elif current is not None:
                current[2].append(card)
        self.assertEqual([name for name, _, _ in blocks], ["usb2_fs_tx", "usb2_fs_lvlshev", "usb2_fs_tx_slewstage"])
        for name, params, body in blocks:
            for param in params:
                with self.subTest(subcircuit=name, parameter=param):
                    self.assertRegex(body, rf"(?<![\w.]){re.escape(param)}(?!\w)")


if __name__ == "__main__":
    unittest.main()
