#!/usr/bin/env python3
"""Check the `klt` install against layout/toolchain.json before a runner uses it.

    python3 layout/toolchain_pin.py                 # checks the `klt` on PATH
    KLT="<command that runs klt>" python3 layout/toolchain_pin.py
    python3 layout/toolchain_pin.py --json          # the identity, for a record

Exit 0 when the install matches the pin, 1 on any mismatch (naming the fix),
2 when the install cannot be identified at all. One shared implementation:
every layout/ and flow/ runner imports `check()` instead of re-deriving this.
"""
import argparse
import json
import os
import re
import shlex
import subprocess
import sys

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
TOOLCHAIN = os.path.join(REPO, "layout", "toolchain.json")
SHA40 = re.compile(r"^[0-9a-f]{40}$")


class ToolchainPinError(Exception):
    """The install does not match the pin; `problems` says how to fix it."""


def load_toolchain(path=TOOLCHAIN):
    with open(path, encoding="utf-8") as handle:
        toolchain = json.load(handle)
    commit = toolchain.get("klt_last_verified_commit")
    if not SHA40.match(str(commit)):
        raise ToolchainPinError(
            f"{path}: klt_last_verified_commit must be a 40-hex commit, not {commit!r}")
    return toolchain


def klt_identity(klt="klt"):
    """`klt version --format json` as a dict; never returns a partial identity."""
    argv = shlex.split(klt) if isinstance(klt, str) else list(klt)
    try:
        run = subprocess.run(argv + ["version", "--format", "json"],
                             capture_output=True, text=True, timeout=120)
    except (OSError, subprocess.SubprocessError) as exc:
        raise ToolchainPinError(f"cannot run {' '.join(argv)}: {exc}") from exc
    if run.returncode != 0:
        raise ToolchainPinError(
            f"`{' '.join(argv)} version --format json` exited {run.returncode}: "
            f"{run.stderr.strip()[:400]}")
    try:
        return json.loads(run.stdout)
    except ValueError as exc:
        raise ToolchainPinError(f"`{' '.join(argv)} version` printed no JSON: {exc}") from exc


def _version_tuple(text):
    parts = []
    for piece in str(text).split("."):
        digits = re.match(r"\d+", piece)
        if not digits:
            break
        parts.append(int(digits.group(0)))
    return tuple(parts)


def check(klt="klt", toolchain=None, path=TOOLCHAIN):
    """Raise ToolchainPinError listing every mismatch, or return the identity."""
    toolchain = toolchain or load_toolchain(path)
    identity = klt_identity(klt)
    problems = []
    commit = identity.get("git_commit")
    pinned = toolchain["klt_last_verified_commit"]
    if commit != pinned:
        problems.append(
            f"klt commit {commit} is not the pinned {pinned}: install the pin with "
            f"`uv tool install {toolchain['klt_install']}`, or point KLT at an install "
            f"of it; re-verify every runner and append a new paragraph to "
            f"layout/toolchain.json before bumping the pin")
    available = {entry.get("name") for entry in identity.get("commands") or []}
    if not available:
        problems.append("`klt version` listed no commands; cannot check the capability pin")
    for command in toolchain["klt_required_commands"]:
        if available and command not in available:
            problems.append(
                f"klt has no `{command}` subcommand; install the pin with "
                f"`uv tool install {toolchain['klt_install']}`")
    floor = toolchain.get("klayout_package_min", "")
    if floor:
        match = re.search(r">=\s*([\d.]+)\s*$", floor)
        if match:
            running = identity.get("klayout_version")
            if running is None or _version_tuple(running) < _version_tuple(match.group(1)):
                problems.append(
                    f"klayout {running} is below layout/toolchain.json's "
                    f"klayout_package_min {floor}")
    if problems:
        raise ToolchainPinError("; ".join(problems))
    return identity


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--json", action="store_true",
                        help="print the verified identity as JSON")
    options = parser.parse_args(argv)
    try:
        identity = check(os.environ.get("KLT", "klt"))
    except ToolchainPinError as exc:
        print(f"toolchain_pin: {exc}", file=sys.stderr)
        return 1
    if options.json:
        json.dump(identity, sys.stdout, indent=1, sort_keys=True)
        print()
    else:
        print(f"toolchain_pin: klt {identity.get('version')} at "
              f"{identity.get('git_commit')} matches layout/toolchain.json")
    return 0


if __name__ == "__main__":
    sys.exit(main())
