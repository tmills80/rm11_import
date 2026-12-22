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

"""Drive the import: RootsMagic records in, Gramps objects out.

The importer is the only place that touches a database. It mints the
handles, asks the builders for the Gramps objects, and writes them
into the tree inside a single transaction.

Everything is written in one transaction, so a failure half way through
leaves the tree exactly as it was — an import that half-succeeded would
be worse than one that failed.
"""

from __future__ import annotations

import contextlib
import logging

from gramps.gen.const import GRAMPS_LOCALE as glocale
from gramps.gen.db import DbTxn

from .builders import (
    Context,
    build_citation,
    build_event,
    build_family,
    build_media,
    build_note,
    build_person,
    build_place,
    build_repository,
    build_source,
)
from .handles import Handles, mint
from .records import Tree

_ = glocale.translation.gettext

_log = logging.getLogger(".Rm11Import")

#: The kinds of object the import reports on, in the order Gramps shows
#: them.
REPORT_ORDER: tuple[str, ...] = (
    "People",
    "Families",
    "Events",
    "Places",
    "Sources",
    "Citations",
    "Notes",
    "Media Objects",
    "Repositories",
)


class Rm11ImportInfo:
    """The report the import hands back to Gramps.

    Gramps shows this in an "Import Statistics" dialog. The dialog
    accepts either a plain string or a list whose items are strings or
    tables of rows, so the report is a heading, a table of counts, and
    then a line for anything that did not make it across.
    """

    def __init__(self, counts: dict[str, int], notes: dict[str, str]) -> None:
        self.counts = counts
        self.notes = notes

    def info_text(self) -> list:
        """The report, in the shape Gramps' statistics dialog wants."""
        text = [_("RootsMagic 11 import")]
        table = [
            [f"{label}:", str(self.counts.get(label, 0))] for label in REPORT_ORDER
        ]
        text.append(table)
        if self.notes:
            text.append("")
            for label, value in self.notes.items():
                text.append(f"{label}: {value}")
        return text


class Rm11Importer:
    """Import one RootsMagic tree into one Gramps database."""

    def __init__(self, db, tree: Tree, user) -> None:
        self.db = db
        self.tree = tree
        self.user = user
        self.handles = Handles()
        self.counts: dict[str, int] = {}
        self.notes: dict[str, str] = {}
        self._step = None

    # -- setup ------------------------------------------------------------

    def _prepare(self) -> Context:
        """Mint the handles and work out what hangs off what."""
        mint(self.handles, self.tree.people, "person", "person_id")
        mint(self.handles, self.tree.families, "family", "family_id")
        mint(self.handles, self.tree.events, "event", "event_id")
        mint(self.handles, self.tree.places, "place", "place_id")
        mint(self.handles, self.tree.sources, "source", "source_id")
        mint(self.handles, self.tree.citations, "citation", "citation_id")
        mint(self.handles, self.tree.media, "media", "media_id")
        mint(self.handles, self.tree.repositories, "repository", "address_id")

        notes_by_owner: dict[tuple[int, int], list[str]] = {}
        for note in self.tree.notes:
            handle = self.handles.note_handle(note.note_type, note.text)
            for owner_type, owner_id in note.owners:
                notes_by_owner.setdefault((owner_type, owner_id), []).append(handle)

        return Context(
            handles=self.handles,
            events={event.event_id: event for event in self.tree.events},
            notes={key: tuple(value) for key, value in notes_by_owner.items()},
        )

    # -- the import -------------------------------------------------------

    def run(self) -> Rm11ImportInfo:
        """Do the import and return the report."""
        ctx = self._prepare()

        counts = {
            "People": len(self.tree.people),
            "Families": len(self.tree.families),
            "Events": len(self.tree.events),
            "Places": len(self.tree.places),
            "Sources": len(self.tree.sources),
            "Citations": len(self.tree.citations),
            "Notes": len(self.tree.notes),
            "Media Objects": len(self.tree.media),
            "Repositories": len(self.tree.repositories),
        }

        skipped_citations = 0
        skipped_media = 0

        read_only = self.db.readonly
        self.db.readonly = False
        self.db.disable_signals()
        try:
            with (
                self._progress(),
                DbTxn(_("RootsMagic 11 import"), self.db, batch=True) as transaction,
            ):
                # Repositories and sources first: citations point at
                # sources, and sources point at repositories.
                for record in self.tree.repositories:
                    repository = build_repository(record, ctx)
                    self.db.add_repository(repository, transaction)
                    self._advance()

                for record in self.tree.sources:
                    source = build_source(record, ctx)
                    self.db.add_source(source, transaction)
                    self._advance()

                for record in self.tree.citations:
                    citation = build_citation(record, ctx)
                    if citation is None:
                        # A Gramps citation must point at a source.
                        skipped_citations += 1
                        continue
                    self.db.add_citation(citation, transaction)
                    self._advance()

                for record in self.tree.notes:
                    # The note has to be given the handle the owners
                    # were given, or nothing would point at it.
                    handle = self.handles.note_handle(record.note_type, record.text)
                    note = build_note(record, handle)
                    self.db.add_note(note, transaction)
                    self._advance()

                for record in self.tree.media:
                    media = build_media(record, ctx)
                    if media is None:
                        # No URL and no path: a Gramps media object with
                        # nothing to point at is not worth importing.
                        skipped_media += 1
                        continue
                    self.db.add_media(media, transaction)
                    self._advance()

                for record in self.tree.places:
                    place = build_place(record, ctx)
                    self.db.add_place(place, transaction)
                    self._advance()

                for record in self.tree.events:
                    event = build_event(record, ctx)
                    self.db.add_event(event, transaction)
                    self._advance()

                for record in self.tree.families:
                    family = build_family(record, ctx)
                    self.db.add_family(family, transaction)
                    self._advance()

                for record in self.tree.people:
                    person = build_person(record, ctx)
                    self.db.add_person(person, transaction)
                    self._advance()
        finally:
            self.db.readonly = read_only
            self.db.enable_signals()
        self.db.request_rebuild()

        counts["Citations"] -= skipped_citations
        counts["Media Objects"] -= skipped_media

        self.counts = counts
        self.notes = self._report_notes(skipped_citations, skipped_media)
        return Rm11ImportInfo(self.counts, self.notes)

    def _report_notes(
        self, skipped_citations: int, skipped_media: int
    ) -> dict[str, str]:
        """The things that did not make it across, said out loud."""
        notes: dict[str, str] = {}
        for label, count in sorted(self.tree.dropped.items()):
            if count:
                notes[label] = str(count)
        if skipped_citations:
            notes[_("citations with no source to cite")] = str(skipped_citations)
        if skipped_media:
            notes[_("media with no file path")] = str(skipped_media)
        living = sum(1 for person in self.tree.people if person.living)
        if living:
            notes[_("people marked living (Gramps has no equivalent flag)")] = str(
                living
            )
        return notes

    # -- progress ---------------------------------------------------------

    @contextlib.contextmanager
    def _progress(self):
        """Show a progress meter for the length of the import.

        Gramps' ``User`` objects provide a ``progress()`` context
        manager. A user without one still gets a working import — the
        meter is a nicety, not a requirement.

        Only the *meter* is allowed to be the wrong shape. The import
        itself runs inside the meter, so an error raised there is
        thrown into this generator: catching it here and yielding again
        would turn the error into "generator didn't stop after
        throw()", which tells the caller nothing at all. So the meter
        is set up inside a ``try`` of its own, and the import runs
        outside it.
        """
        progress = getattr(self.user, "progress", None)
        if progress is None:
            yield
            return

        total = (
            len(self.tree.repositories)
            + len(self.tree.sources)
            + len(self.tree.citations)
            + len(self.tree.notes)
            + len(self.tree.media)
            + len(self.tree.places)
            + len(self.tree.events)
            + len(self.tree.families)
            + len(self.tree.people)
        )
        with contextlib.ExitStack() as stack:
            try:
                meter = progress(
                    _("RootsMagic 11 import"), _("Importing…"), max(total, 1)
                )
                step = stack.enter_context(meter)
            except (AttributeError, TypeError):
                # A user whose progress() has a different shape: carry on
                # without a meter rather than failing the import.
                step = None
            try:
                self._step = step
                yield
            finally:
                self._step = None

    def _advance(self) -> None:
        """Move the progress meter on by one."""
        if self._step is not None:
            self._step()
