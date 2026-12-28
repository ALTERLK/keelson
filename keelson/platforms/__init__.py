"""Everything that differs between operating systems, behind one import.

The rest of Keelson asks this package instead of checking ``sys.platform``
itself. Windows is the main target. The command line also runs on Linux and
macOS through the POSIX branches here; CI covers Ubuntu, not macOS.

Named ``platforms`` (plural) so it can never shadow the standard library's
``platform`` module.
"""

from __future__ import annotations

import sys

IS_WINDOWS = sys.platform == "win32"
IS_MACOS = sys.platform == "darwin"

if IS_WINDOWS:
    NAME = "windows"
elif IS_MACOS:
    NAME = "macos"
else:
    NAME = "linux"

from .process import kill_process_tree, no_window_flags  # noqa: E402

__all__ = ["IS_MACOS", "IS_WINDOWS", "NAME", "kill_process_tree", "no_window_flags"]
