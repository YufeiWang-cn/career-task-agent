"""Keep Qt's default collection except for the TIFF 5 ABI unavailable on Ubuntu 24.04."""

import logging
import os
import subprocess
from pathlib import Path

from PyInstaller.utils.hooks.qt import add_qt6_dependencies


def _keep_plugin(source: str, target: str) -> bool:
    if Path(source).name != "libqtiff.so" or Path(target).name != "imageformats":
        return True
    # Read the actual ELF dependency. The two PySide6 wheels use different TIFF ABIs.
    dynamic = subprocess.check_output(
        ["readelf", "-d", source], text=True, env={**os.environ, "LC_ALL": "C"}
    )
    if any("(NEEDED)" in line and "[libtiff.so.5]" in line for line in dynamic.splitlines()):
        logging.getLogger(__name__).info("Skipping optional Qt TIFF plugin requiring libtiff.so.5")
        return False
    return True


hiddenimports, binaries, datas = add_qt6_dependencies(__file__)
binaries = [entry for entry in binaries if _keep_plugin(*entry)]
