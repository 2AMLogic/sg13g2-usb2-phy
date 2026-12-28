"""Per-point results and the ngspice-facing helpers around them.

GENERIC CORE: :class:`PointResult` is the one result shape ``report`` builds a
record from, :func:`parse_measurements` turns ngspice ``print`` output back
into named measurements, :func:`ngspice_version` identifies the simulator and
:func:`absolute_path` anchors a path before it reaches a deck or subprocess.
Deck composition and execution are the block's (here ``sg13g2.deck`` and
``sg13g2.campaign``).
"""

from __future__ import annotations

import os
import re
import shutil
import subprocess
from dataclasses import dataclass, field
from pathlib import Path

from .corners import PvtPoint

NGSPICE = "ngspice"

# `print` output for a length-1 vector: "m_vout = 6.9043645202e-01"
_MEAS_RE = re.compile(r"^\s*m_(\w+)\s*=\s*([-+]?[0-9.]+(?:[eE][-+]?[0-9]+)?)\s*$")
# Fatal/error diagnostics. Ordinary "Warning ..." lines are deliberately NOT
# matched. `: no such command available` is what `-b` prints (still exiting 0)
# when the control block has an unknown command, i.e. the analysis never ran.
_ERROR_RE = re.compile(
    r"^\s*(?:Error|ERROR|Fatal|fatal error|doAnalyses:|.*: no such command available)",
    re.MULTILINE,
)


def absolute_path(path: Path | str) -> Path:
    """Absolute form of ``path``, anchored at the caller's current directory.

    Lexically normalised (``..`` collapsed) but symlinks are not followed.
    Needed at the subprocess boundary: ngspice is spawned with ``cwd=workdir``,
    so a relative deck path in argv would be re-resolved against that cwd.
    """
    return Path(os.path.abspath(os.fspath(path)))


class NgspiceMissing(RuntimeError):
    pass


def ngspice_version() -> str:
    exe = shutil.which(NGSPICE)
    if not exe:
        raise NgspiceMissing(
            "ngspice not found on PATH.\n"
            "  macOS:  brew install ngspice\n"
            "  Debian: apt-get install ngspice\n"
        )
    out = subprocess.run(
        [exe, "--version"], capture_output=True, text=True, check=False
    ).stdout
    for line in out.splitlines():
        if "ngspice-" in line:
            return line.strip().lstrip("* ").strip()
    return out.strip().splitlines()[0] if out.strip() else "unknown"


@dataclass
class PointResult:
    point: PvtPoint
    status: str                                   # "ok" | "failed" | "error"
    measurements: dict[str, float] = field(default_factory=dict)
    missing: list[str] = field(default_factory=list)
    seconds: float = 0.0
    deck: str = ""
    log: str = ""
    message: str = ""
    #: Absolute locations of the files named by ``deck`` / ``log`` (which stay
    #: bare basenames for backward compatibility). Not serialised as-is;
    #: :meth:`as_dict` turns them into ``base``-relative references.
    deck_path: Path | None = field(default=None, repr=False, compare=False)
    log_path: Path | None = field(default=None, repr=False, compare=False)

    @staticmethod
    def _ref(name: str, path: Path | None, base: Path | None) -> str:
        """``path`` relative to ``base`` (POSIX form) when it lies under it,
        else the bare basename ``name`` -- never an absolute host path."""
        if base is None or path is None:
            return name
        try:
            return absolute_path(path).relative_to(absolute_path(base)).as_posix()
        except ValueError:
            return name

    def as_dict(self, base: Path | None = None) -> dict:
        """Serialisable form. ``base`` (normally the experiment directory)
        turns ``deck`` / ``log`` into references relative to it that still
        resolve after scratch space is cleared, rather than bare file names."""
        record = self.point.as_dict()
        record.update(
            {
                "status": self.status,
                "measurements": self.measurements,
                "seconds": round(self.seconds, 3),
                "deck": self._ref(self.deck, self.deck_path, base),
                "log": self._ref(self.log, self.log_path, base),
            }
        )
        if self.missing:
            record["missing_measurements"] = self.missing
        if self.message:
            record["message"] = self.message
        return record


def parse_measurements(text: str) -> dict[str, float]:
    found: dict[str, float] = {}
    for line in text.splitlines():
        match = _MEAS_RE.match(line)
        if match:
            try:
                found[match.group(1)] = float(match.group(2))
            except ValueError:  # pragma: no cover - regex already constrains this
                continue
    return found
