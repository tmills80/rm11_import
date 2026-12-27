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
import os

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
    media_has_file,
)
from .handles import Handles, mint
from .records import Tree

#: The addon's own translator, so that the report can be translated
#: with the addon's own catalogue when it has one, and with Gramps'
#: catalogue when it does not.
_ADDON_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
try:
    _trans = glocale.get_addon_translator(os.path.join(_ADDON_DIR, "Rm11Import.py"))
except ValueError:
    _trans = glocale.translation
_ = _trans.gettext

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


def report_labels() -> dict[str, str]:
    """The wording of every count in the import report.

    The reader counts under identifiers and the importer counts under
    identifiers of its own; this is where each of them is given the
    text Gramps shows. The table is built when the report is made
    rather than at import, so that a Gramps running in another language
    shows the report in that language.

    Every wording here is a translatable string, so that the whole
    report is translated the same way. A report half in one language
    and half in another helps nobody.

    No two identifiers share a wording, so that no count can quietly
    overwrite another in the report.
    """
    return {
        "addresses_not_repositories": _("addresses not used as a repository"),
        "citations_on_citations": _(
            "citations attached to another citation "
            "(Gramps citations cannot own citations)"
        ),
        "citations_on_sources": _(
            "citations attached to a source (Gramps sources cannot own citations)"
        ),
        "citations_without_owner": _("citations with no owner"),
        "citations_without_rendered_text": _(
            "citations with no rendered text (no source template to render them)"
        ),
        "citations_without_source": _("citations with no source to cite"),
        "conflicting_dates": _(
            "dates with two conflicting dates (only the first came across)"
        ),
        "dates_unreadable": _("dates RootsMagic could not read (kept as text)"),
        "events_owned_by_source": _(
            "events owned by a source (Gramps has no home for them)"
        ),
        "living_people": _("people marked living (Gramps has no equivalent flag)"),
        "media_dates_unknown_modifier": _(
            "media dates with a modifier in a form this importer does not recognise"
        ),
        "media_dates_unreadable": _(
            "media dates RootsMagic could not read (kept as text)"
        ),
        "media_without_owner": _("media with no owner"),
        "media_without_path": _("media with no file path"),
        "missing_places": _("places that are referred to but not in the database"),
        "quarter_dates": _("quarter dates (only the year came across)"),
        "range_end_qualifier": _("dates whose second end has its own qualifier"),
        "sources_without_citation": _("sources with no citation"),
        "unknown_date_kind": _("dates in a form this importer does not recognise"),
        "unknown_date_modifier": _(
            "dates with a modifier in a form this importer does not recognise"
        ),
        "unknown_relation_codes": _(
            "parent-child relations in a form this importer does not recognise"
        ),
        "unnamed_detail_fields": _("detail fields with no name"),
        "unreadable_citation_fields": _(
            "citations whose detail fields could not be read"
        ),
        "unreadable_source_fields": _("sources whose detail fields could not be read"),
    }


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


def mint_handles(handles: Handles, tree: Tree) -> None:
    """Mint a handle for every object that will be in the tree.

    An object Gramps cannot hold gets no handle: a media item with no
    file, and a citation whose source is not in the tree. The objects
    that would point at such an object then point at nothing, rather
    than at a handle that is not in the tree.
    """
    mint(handles, tree.people, "person", "person_id")
    mint(handles, tree.families, "family", "family_id")
    mint(handles, tree.events, "event", "event_id")
    mint(handles, tree.places, "place", "place_id")
    mint(handles, tree.sources, "source", "source_id")
    mint(
        handles,
        [c for c in tree.citations if c.source_id in handles.source],
        "citation",
        "citation_id",
    )
    mint(
        handles,
        [m for m in tree.media if media_has_file(m)],
        "media",
        "media_id",
    )
    mint(handles, tree.repositories, "repository", "address_id")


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
        mint_handles(self.handles, self.tree)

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
        """The things that did not make it across, said out loud.

        Every count is named here, in one place: the reader's counts and
        the importer's own, each under its own identifier. No two
        counts share a wording, so one can never quietly overwrite
        another.
        """
        counts: dict[str, int] = dict(self.tree.dropped)
        counts["citations_without_source"] = skipped_citations
        counts["media_without_path"] = skipped_media
        living = sum(1 for person in self.tree.people if person.living)
        if living:
            counts["living_people"] = living

        labels = report_labels()
        notes: dict[str, str] = {}
        for key, count in counts.items():
            if not count:
                continue
            # A count the report has no wording for shows its
            # identifier, so that the gap is visible rather than
            # silent.
            notes[labels.get(key, key)] = str(count)
        return dict(sorted(notes.items()))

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
