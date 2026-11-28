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

"""RootsMagic 11 → Gramps mapping layer.

The package is split into two halves that never touch each other:

``reader``
    SQL against a RootsMagic ``.rmtree`` SQLite database. Produces
    frozen dataclasses (:mod:`rmimport.records`) that describe what
    RootsMagic holds. Knows nothing about Gramps.

``builders``
    Pure functions from those dataclasses to Gramps lib objects
    (:class:`gramps.gen.lib.person.Person` and friends). Knows nothing
    about SQLite.

The seam between them is deliberate: the reader half can be tested
against a synthetic RootsMagic file with no Gramps installed, and the
builder half can be tested with hand-built records and no database.

:mod:`rmimport.importer` is the third piece — it drives the reader,
hands the records to the builders, and writes the results into a live
Gramps database inside a single transaction.
"""

__version__ = "1.0.0"
