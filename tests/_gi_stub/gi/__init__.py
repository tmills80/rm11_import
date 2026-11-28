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

"""A stand-in for PyGObject, for running the test suite without GTK.

Gramps' ``gen`` layer imports ``gi.repository.GLib`` for one thing: to
find the user's data, config and cache directories. Nothing else in the
layer the importer touches needs GTK, so on a machine with no PyGObject
— a native Windows Python, for instance — this stub supplies just the
handful of names ``gramps.gen.const`` asks for.

It is only put on the path when the real ``gi`` cannot be imported, so
a machine that *has* PyGObject uses the real thing.
"""

import os

__all__ = ["repository"]


def require_version(namespace, version):
    """A no-op: the stub has only one version of anything."""
