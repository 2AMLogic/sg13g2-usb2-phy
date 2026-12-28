#!/usr/bin/env python3
"""Negative and positive controls for layout/toolchain_pin.py.

    python3 -m unittest layout/test_toolchain_pin.py

Every control uses a fake `klt` (a script that prints a canned `klt version`
document), so the test needs no klt install. A control passes only when the
check rejects the defect injected into it for that defect's own reason.
"""
import json
import os
import shlex
import stat
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from layout import toolchain_pin  # noqa: E402

PIN = "a" * 40
COMMANDS = [{"name": name} for name in
            ("drc", "place-and-route", "sta", "extract", "lvs", "erc", "pdk", "version")]


def _fake_klt(directory, identity, script=None):
    """A `klt` that prints `identity` as its `version --format json` document."""
    path = os.path.join(directory, "klt")
    document = os.path.join(directory, "identity.json")
    with open(document, "w", encoding="utf-8") as handle:
        json.dump(identity, handle)
    body = script or "#!/bin/sh\ncat " + shlex.quote(document) + "\n"
    with open(path, "w", encoding="utf-8") as handle:
        handle.write(body)
    os.chmod(path, os.stat(path).st_mode | stat.S_IXUSR)
    return path


def _identity(**overrides):
    identity = {"version": "0.10.11.dev1148+g000000000000", "git_commit": PIN,
                "klayout_version": "0.30.14", "commands": COMMANDS}
    identity.update(overrides)
    return identity


class ToolchainPinTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.dir = self.tmp.name
        self.chain = {"klt_last_verified_commit": PIN,
                      "klt_required_commands": [c["name"] for c in COMMANDS],
                      "klt_install": "git+https://example.invalid/klt@" + PIN,
                      "klayout_package_min": "klayout>=0.30"}

    def _check(self, identity, **kwargs):
        klt = _fake_klt(self.dir, identity, kwargs.pop("script", None))
        return toolchain_pin.check(klt, toolchain=self.chain)

    def test_matching_install_passes(self):
        identity = self._check(_identity())
        self.assertEqual(identity["git_commit"], PIN)

    def test_other_commit_is_rejected(self):
        with self.assertRaises(toolchain_pin.ToolchainPinError) as caught:
            self._check(_identity(git_commit="b" * 40))
        self.assertIn("not the pinned", str(caught.exception))

    def test_missing_command_is_rejected(self):
        with self.assertRaises(toolchain_pin.ToolchainPinError) as caught:
            self._check(_identity(commands=[{"name": "drc"}]))
        self.assertIn("no `place-and-route` subcommand", str(caught.exception))

    def test_old_klayout_is_rejected(self):
        with self.assertRaises(toolchain_pin.ToolchainPinError) as caught:
            self._check(_identity(klayout_version="0.29.0"))
        self.assertIn("below layout/toolchain.json's klayout_package_min", str(caught.exception))

    def test_unidentified_install_is_rejected(self):
        with self.assertRaises(toolchain_pin.ToolchainPinError) as caught:
            self._check(None, script="#!/bin/sh\necho 'klt: boom' >&2\nexit 7\n")
        self.assertIn("exited 7", str(caught.exception))

    def test_non_json_identity_is_rejected(self):
        with self.assertRaises(toolchain_pin.ToolchainPinError) as caught:
            self._check(None, script="#!/bin/sh\necho 'klt 0.10.11'\n")
        self.assertIn("printed no JSON", str(caught.exception))

    def test_malformed_pin_file_is_rejected(self):
        path = os.path.join(self.dir, "toolchain.json")
        with open(path, "w", encoding="utf-8") as handle:
            json.dump({"klt_last_verified_commit": "main"}, handle)
        with self.assertRaises(toolchain_pin.ToolchainPinError) as caught:
            toolchain_pin.load_toolchain(path)
        self.assertIn("40-hex commit", str(caught.exception))


if __name__ == "__main__":
    unittest.main()
