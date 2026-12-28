"""Offline tests for design/netlist.py (issue #4).

No xschem, PDK or klt needed for the parsing, comparison and invariant
helpers: they are driven on fixture strings and on a temporary design
directory of ``.sch``/``.sym`` files, and ``run_klt_netlist`` is driven with
a faked ``subprocess.run`` so the export command's gates (``--erc``,
``--no-provenance-header``, the rcfile, the PDK cross-check and the
environment it passes) are pinned without a toolchain. The live parity
evidence (a real ``klt netlist`` reproducing the committed netlist) is the
last test, which runs only where klt and the PDK are installed and skips
elsewhere; the negative controls on the real sheets are recorded in the
issue. Run from the repository root:

    python3 -m unittest discover -s design -p 'test_*.py' -v
"""
from __future__ import annotations

import pathlib
import shutil
import subprocess
import sys
import tempfile
import unittest
from unittest import mock

HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

import netlist as nl

COMMITTED = """\
* usb2_fs_tx -- comment line
.subckt usb2_fs_tx dp dm tx_dp vdd33
+ mm_en=1 rser_scale=1
* another comment, inside the subcircuit
XRBP vbp vss vss rhigh w=0.93u
+ l={14u*ramp_scale} m=1 mm_ok={mm_en}
XLS_P tx_dp d_p db_p vdd33 vdd33 usb2_fs_lvlshev mm_en={mm_en}
.ends

.subckt usb2_fs_lvlshev in a b vdd33 vss mm_en=1
*.PININFO in:I a:O b:O vdd33:B vss:B
XHN1 b in vss vss sg13_hv_nmos w=12u l=0.45u ng=6 m=1 mm_ok={mm_en}
XHN2 a in vss vss sg13_hv_nmos w=12u l=0.45u ng=6 m=1 mm_ok={mm_en}
.ends
"""

NETLISTED = """\
** sch_path: /x/usb2_fs_tx.sch
.subckt usb2_fs_tx dp dm tx_dp vdd33
*.PININFO dp:B dm:B tx_dp:I vdd33:B
XLS_P tx_dp d_p db_p vdd33 vdd33 usb2_fs_lvlshev mm_en={mm_en}
XRBP vbp vss vss rhigh w=0.93u l={14u*ramp_scale} m=1 mm_ok={mm_en}
.ends

* expanding   symbol:  usb2_fs_lvlshev.sym # of pins=5
** sym_path: /x/usb2_fs_lvlshev.sym
** sch_path: /x/usb2_fs_lvlshev.sch
.subckt usb2_fs_lvlshev in a b vdd33 vss  mm_en=1
*.PININFO in:I a:O b:O vdd33:B vss:B
XHN2 a in vss vss sg13_hv_nmos w=12u l=0.45u ng=6 m=1 mm_ok={mm_en}
XHN1 b in vss vss sg13_hv_nmos w=12u l=0.45u ng=6 m=1 mm_ok={mm_en}
.ends
"""

TOP_PARAMS = {"mm_en": "1", "rser_scale": "1"}


def sym(pins, template="name=x1", fmt="@name @pinlist @symname"):
    body = "".join(f"B 5 0 0 1 1 {{name={p} dir=inout}}\n" for p in pins)
    return ("v {xschem version=3.4.7 file_version=1.3\n}\nG {}\n"
            f'K {{type=subcircuit\nformat="{fmt}"\ntemplate="{template}"\n}}\n'
            "V {}\nS {}\nE {}\n" + body)


def sch(pins):
    return ("v {xschem version=3.4.7 file_version=1.3\n}\nG {}\nK {}\nV {}\nS {}\nE {}\n"
            + "".join(f"C {{iopin.sym}} 0 {i} 0 0 {{name=p{i} lab={p}}}\n" for i, p in enumerate(pins)))


class ParseTests(unittest.TestCase):
    def test_fold_joins_continuations_and_drops_comments(self):
        cards = nl._fold("* c\n\nA 1 2\n+ 3 4\n*.PININFO a:B\nB 5\n")
        self.assertEqual(cards, ["A 1 2 3 4", "B 5"])

    def test_fold_rejects_a_leading_continuation(self):
        with self.assertRaises(nl.CheckError):
            nl._fold("+ 1\n")

    def test_split_separates_parameters_from_positional_tokens(self):
        positional, params = nl._split(["a", "b", "w=1u", "l={2*u*s}", "m=1"])
        self.assertEqual(positional, ["a", "b"])
        self.assertEqual(params, {"w": "1u", "l": "{2*u*s}", "m": "1"})

    def test_parse_reads_ports_parameters_and_instances(self):
        parsed = nl.parse_netlist(COMMITTED)
        self.assertEqual(list(parsed), ["usb2_fs_tx", "usb2_fs_lvlshev"])
        top = parsed["usb2_fs_tx"]
        self.assertEqual(top.ports, ["dp", "dm", "tx_dp", "vdd33"])
        self.assertEqual(top.params, {"mm_en": "1", "rser_scale": "1"})
        self.assertEqual(top.instances[0], nl.Instance(
            "XRBP", ("vbp", "vss", "vss"), "rhigh",
            {"w": "0.93u", "l": "{14u*ramp_scale}", "m": "1", "mm_ok": "{mm_en}"}))
        self.assertEqual(top.instances[1].nets, ("tx_dp", "d_p", "db_p", "vdd33", "vdd33"))

    def test_parse_keeps_a_model_named_like_a_parameter_free(self):
        parsed = nl.parse_netlist(".subckt s a\nX1 a a sg13_hv_nmos w=1u\n.ends\n")
        self.assertEqual(parsed["s"].instances[0].model, "sg13_hv_nmos")

    def test_parse_rejects_a_duplicate_definition(self):
        with self.assertRaises(nl.CheckError):
            nl.parse_netlist(".subckt s a\n.ends\n.subckt s a\n.ends\n")

    def test_parse_rejects_a_stray_card_inside_a_subcircuit(self):
        with self.assertRaises(nl.CheckError):
            nl.parse_netlist(".subckt s a\n.param x=1\n.ends\n")

    def test_an_added_non_x_device_card_is_reported(self):
        committed = nl.parse_netlist(COMMITTED)
        for card in ("Rjunk net1 net2 1k m=1", "c1 b vss 1p", "V1 a 0 DC 1", "Dx a vss dmod", "M1 a b vss vss nch"):
            netlisted = nl.parse_netlist(NETLISTED.replace("XHN2 a in", f"{card}\nXHN2 a in"))
            self.assertEqual(nl.compare(committed, netlisted, TOP_PARAMS), [
                f"usb2_fs_lvlshev: {card.split()[0]} is netlisted from the sheet but not in the committed netlist"])

    def test_parse_rejects_a_repeated_instance_name(self):
        with self.assertRaises(nl.CheckError):
            nl.parse_netlist(".subckt s a b\nX1 a b m\nx1 a a m\n.ends\n")

    def test_parse_rejects_cards_outside_a_subcircuit(self):
        for card in ("Rjunk a b 1k", ".GLOBAL vdd", ".include x.spice"):
            with self.assertRaises(nl.CheckError):
                nl.parse_netlist(f".subckt s a\n.ends\n{card}\n")
        self.assertEqual(list(nl.parse_netlist(".subckt s a\n.ends\n.end\n")), ["s"])


    def test_parse_rejects_unbalanced_subcircuits(self):
        first_ends_removed = COMMITTED.replace(".ends\n", "", 1)
        final_ends_removed = COMMITTED[:COMMITTED.rindex(".ends")]
        for text in (first_ends_removed, final_ends_removed,
                     ".subckt s a\n.subckt t a\n.ends\n.ends\n",
                     ".subckt s a\n.ends\n.ends\n",
                     ".ends\n.subckt s a\n.ends\n",
                     ".subckt s a\n.ends t\n"):
            with self.subTest(text=text), self.assertRaises(nl.CheckError):
                nl.parse_netlist(text)
        self.assertEqual(list(nl.parse_netlist(".subckt s a\n.ENDS S\n")), ["s"])


class ExportGuardTests(unittest.TestCase):
    def test_export_never_overwrites_the_reference_netlist(self):
        with tempfile.TemporaryDirectory(prefix="netlist-test-") as tmp:
            root = pathlib.Path(tmp)
            reference = root / "ref.spice"
            reference.write_text(COMMITTED)
            (root / "sub").mkdir()
            (root / "symlink.spice").symlink_to(reference)
            (root / "hardlink.spice").hardlink_to(reference)
            aliases = (reference, root / "sub" / ".." / "ref.spice",
                       root / "symlink.spice", root / "hardlink.spice")
            with (mock.patch.object(nl, "COMMITTED", reference),
                  mock.patch.object(nl, "run_klt_netlist", return_value=NETLISTED) as run):
                for alias in aliases:
                    with self.subTest(alias=alias.name), self.assertRaises(nl.CheckError):
                        nl.check(None, export=alias)
                    self.assertEqual(reference.read_text(), COMMITTED)
                run.assert_not_called()


class CompareTests(unittest.TestCase):
    def test_matches_despite_comments_order_and_continuations(self):
        committed = nl.parse_netlist(COMMITTED)
        netlisted = nl.parse_netlist(NETLISTED)
        self.assertEqual(nl.compare(committed, netlisted, TOP_PARAMS), [])

    def test_reports_every_difference(self):
        committed = nl.parse_netlist(COMMITTED)
        text = NETLISTED.replace("XRBP vbp vss vss", "XRBP vbp vdd33 vss").replace("w=0.93u", "w=0.94u")
        text = text.replace("XHN2 a in vss vss sg13_hv_nmos", "XHN2 a out vss vss sg13_lv_nmos")
        text = text.replace("XLS_P tx_dp", "XLS_Q tx_dp")
        netlisted = nl.parse_netlist(text)
        del netlisted["usb2_fs_lvlshev"].instances[1]  # XHN1 missing from the sheet
        netlisted["usb2_fs_lvlshev"].params["mm_en"] = "0"
        failures = nl.compare(committed, netlisted, TOP_PARAMS)
        joined = "\n".join(failures)
        for expected in ("XRBP nets differ", "XRBP parameters differ", "XLS_Q is netlisted from the sheet but not",
                         "XLS_P is in the committed netlist but not", "XHN2 nets differ", "XHN2 model",
                         "XHN1 is in the committed netlist but not", "subcircuit parameters differ"):
            self.assertIn(expected, joined)
        self.assertEqual(len(failures), 8)

    def test_top_parameters_come_from_the_symbol_template(self):
        committed = nl.parse_netlist(COMMITTED)
        netlisted = nl.parse_netlist(NETLISTED)
        self.assertEqual(netlisted["usb2_fs_tx"].params, {})
        failures = nl.compare(committed, netlisted, {"mm_en": "1", "rser_scale": "2"})
        self.assertEqual(len(failures), 1)
        self.assertIn("usb2_fs_tx: subcircuit parameters differ", failures[0])

    def test_subcircuit_sets_must_agree(self):
        committed = nl.parse_netlist(COMMITTED)
        netlisted = nl.parse_netlist(NETLISTED.replace("usb2_fs_lvlshev", "usb2_fs_lvshifter"))
        failures = nl.compare(committed, netlisted, TOP_PARAMS)
        self.assertTrue(any("lacks subcircuits" in f and "usb2_fs_lvlshev" in f for f in failures))
        self.assertTrue(any("defines subcircuits the committed file lacks" in f for f in failures))

    def test_ports_and_nets_are_compared_in_order(self):
        committed = nl.parse_netlist(COMMITTED)
        netlisted = nl.parse_netlist(NETLISTED)
        netlisted["usb2_fs_lvlshev"].ports.reverse()
        failures = nl.compare(committed, netlisted, TOP_PARAMS)
        self.assertEqual([f.splitlines()[0] for f in failures], ["usb2_fs_lvlshev: ports differ"])
        netlisted = nl.parse_netlist(NETLISTED.replace("XLS_P tx_dp d_p db_p", "XLS_P tx_dp db_p d_p"))
        failures = nl.compare(committed, netlisted, TOP_PARAMS)
        self.assertEqual([f.splitlines()[0] for f in failures], ["usb2_fs_tx: XLS_P nets differ"])


class SymbolTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(prefix="netlist-test-")
        self.dir = pathlib.Path(self.tmp.name)
        self.patch = mock.patch.object(nl, "DESIGN_DIR", self.dir)
        self.patch.start()

    def tearDown(self):
        self.patch.stop()
        self.tmp.cleanup()

    def write(self, cell, ports, template="name=x1", fmt="@name @pinlist @symname"):
        (self.dir / f"{cell}.sym").write_text(sym(ports, template, fmt))
        (self.dir / f"{cell}.sch").write_text(sch(ports))

    def test_symbol_pins_and_schematic_ports(self):
        self.write("c", ["a", "b", "vss"])
        self.assertEqual(nl.symbol_pins("c"), ["a", "b", "vss"])
        self.assertEqual(nl.schematic_ports("c"), ["a", "b", "vss"])

    def test_template_params_skip_the_name(self):
        self.write("c", ["a"], template="name=x1 mm_en=1 ramp=2")
        self.assertEqual(nl.template_params("c"), {"mm_en": "1", "ramp": "2"})

    def test_check_symbols_accepts_the_three_cells(self):
        for cell, ports in zip(nl.CELLS, (["dp"], ["in"], ["pad"])):
            self.write(cell, ports)
        committed = {cell: nl.Subckt(cell, ports, {}, []) for cell, ports in zip(nl.CELLS, (["dp"], ["in"], ["pad"]))}
        self.assertEqual(nl.check_symbols(committed), [])

    def test_a_missing_symbol_or_sheet_is_a_clean_failure(self):
        self.write("usb2_fs_lvlshev", ["a"])
        self.write("usb2_fs_tx_slewstage", ["a"])
        self.write("usb2_fs_tx", ["a"])
        (self.dir / "usb2_fs_tx.sym").unlink()
        with self.assertRaises(nl.CheckError) as caught:
            nl.check_symbols({})
        self.assertIn("usb2_fs_tx.sym is missing or unreadable", str(caught.exception))

    def test_check_symbols_rejects_a_stray_sheet(self):
        for cell in nl.CELLS:
            self.write(cell, ["a"])
        (self.dir / "tb_extra.sch").write_text(sch(["x"]))
        failures = nl.check_symbols({})
        self.assertTrue(any("tb_extra" in f for f in failures))

    def test_check_symbols_rejects_a_stray_symbol(self):
        for cell in nl.CELLS:
            self.write(cell, ["a"])
        (self.dir / "orphan.sym").write_text(sym(["x"]))
        failures = nl.check_symbols({})
        self.assertTrue(any("holds symbols" in f and "orphan" in f for f in failures))

    def test_check_symbols_rejects_wrong_argument_bindings(self):
        template = "name=x1 rser_scale=1 ramp_scale=1"
        good = "@name @pinlist @symname ramp_scale=@ramp_scale rser_scale=@rser_scale"
        for cell in nl.CELLS:
            self.write(cell, ["a"], template, good)
        self.assertEqual(nl.check_symbols({}), [])
        head = "@name @pinlist @symname "
        for fmt in (head + "rser_scale=@ramp_scale ramp_scale=@rser_scale",
                    head + "rser_scale=1 ramp_scale=@ramp_scale",
                    good + " rser_scale=2",
                    good + " extra=1",
                    "@name @symname @pinlist rser_scale=@rser_scale ramp_scale=@ramp_scale"):
            with self.subTest(fmt=fmt):
                self.write("usb2_fs_tx", ["a"], template, fmt)
                failures = nl.check_symbols({})
                self.assertTrue(failures)
                self.assertTrue(all(f.startswith("usb2_fs_tx.sym:") for f in failures), failures)

    def test_check_symbols_reports_every_invariant(self):
        for cell in ("usb2_fs_lvlshev", "usb2_fs_tx_slewstage"):
            self.write(cell, ["a"])
        (self.dir / "usb2_fs_tx.sym").write_text(
            sym(["dp", "dm"], "name=x1 mm_en=1 ramp_scale=1", "@name @pinlist @symname mm_en=@mm_en"))
        (self.dir / "usb2_fs_tx.sch").write_text(sch(["dm", "dp"]))
        committed = {"usb2_fs_tx": nl.Subckt("usb2_fs_tx", ["dp", "dm"], {}, [])}
        failures = nl.check_symbols(committed)
        self.assertEqual([f.splitlines()[0] for f in failures], [
            "usb2_fs_tx: symbol pins and sheet ports disagree.",
            "usb2_fs_tx.sym: template parameter ramp_scale is not forwarded by the format string",
        ])

    def test_check_symbols_rejects_a_symbol_whose_order_is_not_the_committed_one(self):
        for cell in ("usb2_fs_lvlshev", "usb2_fs_tx_slewstage"):
            self.write(cell, ["a"])
        self.write("usb2_fs_tx", ["dm", "dp"])
        committed = {"usb2_fs_tx": nl.Subckt("usb2_fs_tx", ["dp", "dm"], {}, [])}
        failures = nl.check_symbols(committed)
        self.assertEqual([f.splitlines()[0] for f in failures],
                         ["usb2_fs_tx: symbol pin order is not the committed port order."])


class ExportCommandTests(unittest.TestCase):
    def test_run_klt_netlist_pins_the_gates_and_the_environment(self):
        pdk = nl.Pdk(name="sg13g2", path=pathlib.Path("/pdk/ihp-sg13g2"), variant="ihp-sg13g2",
                     source="test", model_lib_rel="libs.tech/ngspice/models/cornerMOSlv.lib")
        written = []

        def fake_run(cmd, capture_output, text, env, check):
            written.append((cmd, env))
            pathlib.Path(cmd[cmd.index("-o") + 1]).write_text(".subckt t a\n.ends\n")
            return subprocess.CompletedProcess(cmd, 0, "ok", "")

        with (tempfile.TemporaryDirectory() as tmp,
              mock.patch.object(nl.subprocess, "run", fake_run),
              mock.patch.object(nl.os, "environ", {"PATH": "/bin"})):
            text = nl.run_klt_netlist(pdk, pathlib.Path(tmp) / "out.spice")
        self.assertEqual(text, ".subckt t a\n.ends\n")
        cmd, env = written[0]
        self.assertEqual(cmd[:2], ["klt", "netlist"])
        self.assertTrue(cmd[2].endswith("design/usb2_fs_tx.sch"))
        for flag in ("--rcfile", "--pdk", "--pdk-root", "--erc", "--no-provenance-header"):
            self.assertIn(flag, cmd)
        self.assertEqual(cmd[cmd.index("--pdk") + 1], "ihp-sg13g2")
        self.assertEqual(cmd[cmd.index("--pdk-root") + 1], "/pdk")
        self.assertEqual(env["PDK_ROOT"], "/pdk")
        self.assertEqual(env["PDK"], "ihp-sg13g2")

    def test_run_klt_netlist_raises_on_failure_or_a_missing_klt(self):
        pdk = nl.Pdk(name="sg13g2", path=pathlib.Path("/pdk/ihp-sg13g2"), variant="ihp-sg13g2",
                     source="test", model_lib_rel="x")
        with tempfile.TemporaryDirectory() as tmp:
            out = pathlib.Path(tmp) / "out.spice"
            outcomes = (
                subprocess.CompletedProcess([], 1, "", "Error: undriven node"),
                subprocess.CompletedProcess([], 0, "", ""),
            )
            for outcome in outcomes:
                with (mock.patch.object(nl.subprocess, "run", return_value=outcome),
                      self.assertRaises(nl.CheckError)):
                    nl.run_klt_netlist(pdk, out)
            with (mock.patch.object(nl.subprocess, "run", side_effect=FileNotFoundError),
                  self.assertRaises(nl.CheckError)):
                nl.run_klt_netlist(pdk, out)


def _tools_available() -> bool:
    if not shutil.which("klt") or not shutil.which("xschem"):
        return False
    try:
        nl.find_pdk(nl.REPO_ROOT / "sim")
    except (nl.PdkNotFound, nl.PdkConfigError):
        return False
    return True


class LiveTest(unittest.TestCase):
    @unittest.skipUnless(_tools_available(), "needs klt, xschem and the IHP-Open-PDK install")
    def test_sheets_reproduce_the_committed_netlist(self):
        pdk = nl.find_pdk(nl.REPO_ROOT / "sim")
        self.assertEqual(nl.check(pdk), [])


if __name__ == "__main__":
    unittest.main()
