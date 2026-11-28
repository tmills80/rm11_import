#
# Rm11Import — RootsMagic 11 import addon for Gramps
#
# Copyright (C) 2026  Tristan Mills
#
# This program is free software; you can redistribute it and/or modify
# it under the terms of the GNU General Public License as published by
# the Free Software Foundation; either version 2 of the License, or
# (at your option) any later version.
#
# This program is distributed in the hope that it will be useful,
# but WITHOUT ANY WARRANTY; without even the implied warranty of
# MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the
# GNU General Public License for more details.
#
# You should have received a copy of the GNU General Public License along
# with this program; if not, write to the Free Software Foundation, Inc.,
# 51 Franklin Street, Fifth Floor, Boston, MA 02110-1301 USA.
#

"""Test support for the RootsMagic 11 import addon.

Two things have to be true before a test module can import Gramps:

* the addon directory is on the path, so ``rmimport`` and ``rmread``
  resolve the way Gramps resolves them;
* ``gi`` is importable, because ``gramps.gen.const`` needs GLib for
  the user's data directories. On a machine with no PyGObject, a small
  stub stands in — but only when the real thing is missing.
"""

from __future__ import annotations

import os
import sys

ADDON_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ADDON_DIR not in sys.path:
    sys.path.insert(0, ADDON_DIR)

try:  # pragma: no cover - depends on the machine
    import gi  # noqa: F401
except ImportError:  # pragma: no cover - depends on the machine
    _STUB_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "_gi_stub")
    if _STUB_DIR not in sys.path:
        sys.path.append(_STUB_DIR)
