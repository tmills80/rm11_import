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

"""RootsMagic identity → Gramps handle.

Gramps objects reference each other by handle — an opaque string the
database uses as a primary key. This module mints those handles once,
up front, and keeps the mapping so every cross-reference in the import
resolves to the same object.

Handles are Gramps' own :func:`~gramps.gen.utils.id.create_id` values
rather than a derivation of the RootsMagic id. That is deliberate:

* A handle derived from the RootsMagic id would collide the moment the
  same tree was imported twice into one Gramps tree, and a colliding
  handle aborts the write with an opaque database error.
* Gramps' own XML importer replaces handles whenever it imports into a
  tree that already holds data, so fresh handles are what a Gramps
  user expects.
* The RootsMagic identity is not lost — it is written onto the object
  as an attribute (``_UID`` for a person, ``_RMID`` for everything
  else), so a researcher can still trace an imported object back to
  the record it came from.
"""

from __future__ import annotations

from dataclasses import dataclass, field

from gramps.gen.utils.id import create_id

#: The owner kinds used by the global ``*LinkTable`` enum. Notes are
#: attached to owners with the same enum.
OWNER_PERSON = 0
OWNER_FAMILY = 1
OWNER_EVENT = 2
OWNER_SOURCE = 3
OWNER_CITATION = 4

#: Two owner kinds the global enum does not cover, because RootsMagic
#: has no *link table* for them — a place and a repository carry their
#: notes inline, the way a person does.
OWNER_PLACE = 5
OWNER_REPOSITORY = 6


@dataclass
class Handles:
    """The RootsMagic id → Gramps handle mapping for one import."""

    person: dict[int, str] = field(default_factory=dict)
    event: dict[int, str] = field(default_factory=dict)
    family: dict[int, str] = field(default_factory=dict)
    place: dict[int, str] = field(default_factory=dict)
    source: dict[int, str] = field(default_factory=dict)
    citation: dict[int, str] = field(default_factory=dict)
    media: dict[int, str] = field(default_factory=dict)
    repository: dict[int, str] = field(default_factory=dict)
    #: Notes are keyed by ``(note type, text)`` — the same key the
    #: reader dedups on, so two owners carrying the same note share
    #: one Gramps note.
    note: dict[tuple[str, str], str] = field(default_factory=dict)

    def note_handle(self, note_type: str, text: str) -> str:
        """The handle of a note, minting one if this is the first
        sighting of that ``(type, text)`` pair."""
        key = (note_type, text)
        handle = self.note.get(key)
        if handle is None:
            handle = create_id()
            self.note[key] = handle
        return handle


def mint(handles: Handles, records, attr: str, id_attr: str) -> None:
    """Mint a handle for every record in ``records``.

    Parameters
    ----------
    handles
        The mapping to fill in.
    records
        The records to mint handles for.
    attr
        The attribute of :class:`Handles` to fill — ``"person"``,
        ``"event"`` and so on.
    id_attr
        The attribute of each record holding its RootsMagic id —
        ``"person_id"``, ``"event_id"`` and so on.
    """
    target = getattr(handles, attr)
    for record in records:
        rm_id = getattr(record, id_attr)
        if rm_id and rm_id not in target:
            target[rm_id] = create_id()
