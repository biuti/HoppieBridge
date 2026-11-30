"""
HoppieBridge - support package.
Copyright (c) 2025-2026, Antonio Golfari
All rights reserved.

This source code is licensed under the BSD-style license found in the
LICENSE file in the root directory of this source tree.
"""

from pathlib import Path


def load_version() -> str:
    """Load the version string from version.txt."""
    version_file = Path(__file__).resolve().parents[1] / 'version.txt'

    try:
        return version_file.read_text(encoding='utf-8').strip()

    except (OSError, UnicodeDecodeError) as e:
        print(f"Unable to load plugin version from {version_file}: {e}")
        return "unknown"


__version__ = load_version()

try:
    import xp
    from XPPython3.utils.commands import create_command
    from XPPython3.utils.datarefs import DataRef, create_dataref, find_dataref
except ImportError:
    # unit tests: inject a fake xp (and XPPython3.utils.*) in sys.modules before importing the plugin
    xp = create_command = DataRef = create_dataref = find_dataref = None

# logging needs xp and __version__ from above: keep this after them, before the other imports
from .logger import setup

log = setup()
if xp:
    log.info("XPython3 module correctly imported: %s", xp.VERSION)
