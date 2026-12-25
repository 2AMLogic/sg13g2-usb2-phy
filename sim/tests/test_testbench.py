"""Manifest inheritance (``extends``): a twin bench states only what differs
from its source and cannot drift from the rest."""

import json
import shutil
import sys
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from harness.testbench import EXTENDS_KEY, freeze, load

BASE = {
    "name": "grid",
    "description": "the PVT bench",
    "analyses": ["op", "let m_out = v(out)"],
    "measure": {"out": "v(out)"},
    "params": {"lv": "1.2", "ratio": "0.5"},
    "checks": {"out": {"min": 0.0, "max": 1.0, "description": "level"}},
    "evidence": {"record_kind": "corner-matrix",
                 "extra": {"Fixture": "grid fixture", "Stimulus": "grid stimulus"},
                 "notes": ["grid note"]},
}
SOURCE = "../../grid/testbench/tb.json"


def serialized(manifest: dict) -> bytes:
    return (json.dumps(manifest, indent=2, ensure_ascii=False) + "\n").encode("utf-8")


class ExtendsTests(unittest.TestCase):
    def setUp(self):
        self._tmp = TemporaryDirectory()
        self.root = Path(self._tmp.name).resolve()
        self.addCleanup(self._tmp.cleanup)

    def write(self, slug: str, manifest: dict, text: str | None = None) -> Path:
        """``sim/<slug>/testbench/`` holding ``manifest`` (as ``tb.json`` by
        default, or verbatim as ``text``) beside a fragment ``tb.spice``;
        returns the directory."""
        directory = self.root / slug / "testbench"
        directory.mkdir(parents=True, exist_ok=True)
        (directory / "tb.spice").write_text("* empty\n")
        (directory / "tb.json").write_bytes(
            text.encode("utf-8") if text is not None else serialized({"netlist": "tb.spice", **manifest}))
        return directory

    def twin(self, **declared) -> object:
        self.write("grid", BASE)
        return load(self.write("twin", {EXTENDS_KEY: SOURCE, **declared}))

    def test_declared_keys_override_and_the_rest_is_inherited(self):
        tb = self.twin(name="twin", checks={"out": {"max": 0.5}}, evidence={"extra": {"Seeding": "setseed"}})
        self.assertEqual(tb.name, "twin")
        # The inherited fragment name resolves in the twin's own directory.
        self.assertEqual(tb.netlist, self.root / "twin" / "testbench" / "tb.spice")
        for key in ("description", "measure", "params"):
            self.assertEqual(getattr(tb, key), BASE[key], key)
        self.assertEqual(tb.analyses, tuple(BASE["analyses"]))
        # Objects merge key by key: the declared max replaces the grid's;
        # the min and the description it does not name stay.
        self.assertEqual(tb.checks, {"out": {"min": 0.0, "max": 0.5, "description": "level"}})
        self.assertEqual(tb.evidence.extra,
                         {"Fixture": "grid fixture", "Stimulus": "grid stimulus", "Seeding": "setseed"})
        self.assertEqual(tb.evidence.notes, ["grid note"])

    def test_an_array_or_scalar_replaces_the_inherited_value(self):
        tb = self.twin(analyses=["dc VD 0 1 0.1"], evidence={"notes": ["twin note"]})
        self.assertEqual(tb.analyses, ("dc VD 0 1 0.1",))
        self.assertEqual(tb.evidence.notes, ["twin note"])
        self.assertEqual(tb.evidence.extra, BASE["evidence"]["extra"])

    def test_captured_bytes_are_the_merged_json_without_the_key(self):
        tb = self.twin(name="twin")
        captured = tb.captured_manifest()
        self.assertNotIn(EXTENDS_KEY, json.loads(captured))
        self.assertEqual(captured, serialized({"netlist": "tb.spice", **BASE, "name": "twin"}))
        # The same bytes written as an ordinary manifest are captured as they
        # are: a frozen copy therefore reproduces the twin's manifest hash.
        plain = load(self.write("plain", {}, text=captured.decode("utf-8")))
        self.assertEqual((plain.manifest_sha256, plain.checks, plain.measure),
                         (tb.manifest_sha256, tb.checks, tb.measure))

    def test_frozen_copy_reloads_without_the_source(self):
        tb = self.twin(name="twin", checks={"out": {"max": 0.5}})
        frozen = freeze(tb, self.root / "elsewhere" / "frozen")
        shutil.rmtree(self.root / "grid")
        shutil.rmtree(self.root / "twin")
        self.assertEqual((frozen / "tb.json").read_bytes(), tb.captured_manifest())
        reloaded = load(frozen)
        self.assertEqual((reloaded.manifest_sha256, reloaded.netlist_sha256, reloaded.name, reloaded.checks),
                         (tb.manifest_sha256, tb.netlist_sha256, "twin", tb.checks))

    def test_a_chain_merges_with_the_nearest_manifest_winning(self):
        self.write("grid", BASE)
        self.write("mid", {EXTENDS_KEY: SOURCE, "name": "mid",
                           "params": {"lv": "1.0"}, "evidence": {"extra": {"Seeding": "mid"}}})
        self.write("top", {EXTENDS_KEY: "../../mid/testbench/tb.json", "name": "top", "checks": {"out": {"max": 0.8}}})
        tb = load(self.root / "top")
        self.assertEqual(tb.name, "top")
        self.assertEqual(tb.params, {"lv": "1.0", "ratio": "0.5"})
        self.assertEqual(tb.checks, {"out": {"min": 0.0, "max": 0.8, "description": "level"}})
        self.assertEqual(tb.evidence.extra, {"Fixture": "grid fixture", "Stimulus": "grid stimulus", "Seeding": "mid"})
        self.assertEqual(tb.description, BASE["description"])

    def test_a_cycle_is_refused(self):
        self.write("a", {EXTENDS_KEY: "../../b/testbench/tb.json", "name": "a"})
        self.write("b", {EXTENDS_KEY: "../../a/testbench/tb.json", "name": "b"})
        pattern = r"'extends' cycle: .*/a/testbench/tb\.json -> .*/b/testbench/tb\.json -> .*/a/testbench/tb\.json$"
        with self.assertRaisesRegex(ValueError, pattern):
            load(self.root / "a")
        self.write("self", {EXTENDS_KEY: "tb.json", "name": "self"})
        with self.assertRaisesRegex(ValueError, r"'extends' cycle: .*/self/testbench/tb\.json -> .*/self/testbench/tb\.json$"):
            load(self.root / "self")

    def test_a_source_that_is_not_a_manifest_is_refused(self):
        for declared in ("../../missing/testbench/tb.json", "../../grid"):
            with self.subTest(declared=declared), self.assertRaisesRegex(FileNotFoundError, "names no manifest"):
                self.twin(name="twin", **{EXTENDS_KEY: declared})
        # A file that is not JSON is a decode error of that file, named there.
        with self.assertRaisesRegex(ValueError, r"grid/testbench/tb\.spice: "):
            self.twin(name="twin", **{EXTENDS_KEY: "../../grid/testbench/tb.spice"})
        for declared in ("", "   ", 7, None, ["../../grid/testbench/tb.json"]):
            with self.subTest(declared=declared), self.assertRaisesRegex(ValueError, "'extends' must be a non-blank path"):
                self.twin(name="twin", **{EXTENDS_KEY: declared})

    def test_every_manifest_in_the_chain_is_checked_where_it_is_written(self):
        # (grid manifest, grid file text, declared twin keys, error, message)
        cases = (
            ({**BASE, "chekcs": {}}, None, {"name": "twin"}, ValueError,
             r"grid/testbench/tb\.json: unknown top-level manifest field\(s\) 'chekcs'"),
            (BASE, None, {"name": "twin", "temperaturs_c": [27]}, ValueError,
             r"twin/testbench/tb\.json: unknown top-level manifest field\(s\) 'temperaturs_c'"),
            (BASE, '{"name": "grid", "name": "again", "netlist": "tb.spice"}', {"name": "twin"}, ValueError,
             r"grid/testbench/tb\.json: duplicate JSON object key 'name'"),
            (BASE, "[]\n", {"name": "twin"}, ValueError, r"grid/testbench/tb\.json: manifest must be a JSON object"),
            # The merged result is validated as one manifest, under the twin's path.
            (BASE, None, {"name": "twin", "checks": {"out": {"max": "1"}}}, ValueError,
             r"twin/testbench/tb\.json: check 'out': 'max' must be a finite number"),
        )
        for grid, text, declared, error, message in cases:
            with self.subTest(message=message):
                self.write("grid", grid, text=text)
                twin = self.write("twin", {EXTENDS_KEY: SOURCE, **declared})
                with self.assertRaisesRegex(error, message):
                    load(twin)

    def test_extra_keys_apply_to_every_manifest_in_the_chain(self):
        self.write("grid", {**BASE, "dut": "design/leaf.spice"})
        twin = self.write("twin", {EXTENDS_KEY: SOURCE, "name": "twin"})
        with self.assertRaisesRegex(ValueError, r"grid/testbench/tb\.json: unknown top-level manifest field\(s\) 'dut'"):
            load(twin)
        self.assertEqual(load(twin, extra_keys=("dut",)).name, "twin")

    def test_a_manifest_that_extends_nothing_keeps_its_own_bytes(self):
        text = serialized({**BASE, "netlist": "tb.spice"})[:-1] + b"  \n\n"
        tb = load(self.write("grid", BASE, text=text.decode("utf-8")))
        self.assertEqual(tb.captured_manifest(), text)
        self.assertEqual(json.loads(tb.captured_manifest())["name"], "grid")


if __name__ == "__main__":
    unittest.main()
