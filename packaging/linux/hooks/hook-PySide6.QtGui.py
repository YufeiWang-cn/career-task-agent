"""Filter only optional Qt decoders linked to obsolete codec ABIs."""

import logging
import os
import subprocess
from pathlib import Path

from PyInstaller.utils.hooks.qt import add_qt6_dependencies

# The 6.8 ARM64 wheel links to WebP 6. Jammy and Bookworm both use WebP 7.
# TIFF 5 is absent on Ubuntu 24.04 / Debian 12 and newer. Match the exact
# dependency instead of disabling either image format on other builds.
INCOMPATIBLE = {"libqtiff.so": "libtiff.so.5", "libqwebp.so": "libwebp.so.6"}


def _keep_plugin(source: str, target: str) -> bool:
    dependency = INCOMPATIBLE.get(Path(source).name)
    if not dependency or Path(target).name != "imageformats":
        return True
    # Read the actual ELF dependency. The two PySide6 wheels use different TIFF ABIs.
    dynamic = subprocess.check_output(
        ["readelf", "-d", source], text=True, env={**os.environ, "LC_ALL": "C"}
    )
    if any("(NEEDED)" in line and f"[{dependency}]" in line for line in dynamic.splitlines()):
        logging.getLogger(__name__).info("Skipping optional Qt decoder requiring %s", dependency)
        return False
    return True


hiddenimports, binaries, datas = add_qt6_dependencies(__file__)
binaries = [entry for entry in binaries if _keep_plugin(*entry)]
