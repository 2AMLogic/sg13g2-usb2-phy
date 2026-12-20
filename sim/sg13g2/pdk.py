"""PDK resolution for the SG13G2 install, with the block's revision marker.

``harness.pdk.find_pdk`` does the discovery; this subclass only changes the
revision the install reports. The fetched IHP-Open-PDK tree
(``klayout-tools scripts/fetch-ihp-sg13g2.sh``) has no ``SOURCES`` file and
stamps its release in ``.fetched-version`` instead, which is the value
``sim/toolchain.json`` pins.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass
from pathlib import Path

from harness.pdk import Pdk, find_pdk

FETCHED_VERSION_MARKER = ".fetched-version"


@dataclass(frozen=True)
class Sg13g2Pdk(Pdk):
    @property
    def version(self) -> str:
        # The fetch script stamps PDK_ROOT. A marker on the selected variant
        # takes precedence for installs that track variants individually.
        for directory in (self.path, self.path.parent):
            marker = directory / FETCHED_VERSION_MARKER
            if marker.is_file():
                text = marker.read_text().strip()
                if text:
                    return text.splitlines()[0].strip()
        return super().version


def find_sg13g2_pdk(sim_dir: Path | None = None) -> Sg13g2Pdk:
    """Locate the IHP-Open-PDK install through ``sim/pdk.json``."""
    return Sg13g2Pdk(**asdict(find_pdk(sim_dir)))
