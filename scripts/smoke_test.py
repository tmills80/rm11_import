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

"""Smoke test: import a real RootsMagic file into a copy of a Gramps tree.

This is an operator tool, not part of the test suite. The suite never
opens a real ``.rmtree`` — real files hold living people's records — but
somebody has to try the addon against a real file before trusting it,
so this script does that on request, on the machine it is run on.

What it does:

1. reads the RootsMagic file and counts what is in it,
2. copies a Gramps tree (or makes an empty one) into a scratch directory,
3. imports the RootsMagic file into that copy through the same entry
   point Gramps calls,
4. counts what actually landed in the tree and compares it with what
   should have landed, and
5. checks that the links between the imported objects resolve.

The tree it writes to is **a copy**. A Gramps tree that is open in the
running Gramps is written by that process from its own in-memory copy;
writing underneath it from another process risks a torn tree, and the
running Gramps would not show the new objects anyway.

Usage::

    python scripts/smoke_test.py <tree.rmtree>
    python scripts/smoke_test.py <tree.rmtree> --tree <gramps tree dir>
    python scripts/smoke_test.py <tree.rmtree> --keep

"""

from __future__ import annotations

import argparse
import shutil
import sqlite3
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parent

#: Where Gramps keeps an installed addon on a Windows machine.
INSTALLED_DIR = Path.home() / "AppData/Roaming/gramps/gramps60/plugins/Rm11Import"


def prepare_path(addon: Path) -> None:
    """Put the addon on the path, and ``gi`` if the machine needs it.

    ``gramps.gen.const`` wants GLib for the user's data directories. On a
    machine with no PyGObject the stub the test suite uses stands in —
    only when the real thing is missing.
    """
    if str(addon) not in sys.path:
        sys.path.insert(0, str(addon))
    prepare_gi()


def prepare_gi() -> None:
    """Put the PyGObject stub on the path, if the machine needs it.

    This has to happen before Gramps' ``gen`` layer is imported, so it
    is called at import time rather than from :func:`main`.
    """
    try:
        import gi  # noqa: F401
    except ImportError:
        stub = REPO / "tests" / "_gi_stub"
        if stub.is_dir() and str(stub) not in sys.path:
            sys.path.append(str(stub))


prepare_gi()

# -------------------------------------------------------------------------
#
# Gramps modules
#
from gramps.gen.user import User  # noqa: E402  (needs the stub prepared first)

#: The count each Gramps object type is checked against, in the order
#: the report shows them.
KINDS = (
    ("People", "get_number_of_people"),
    ("Families", "get_number_of_families"),
    ("Events", "get_number_of_events"),
    ("Places", "get_number_of_places"),
    ("Sources", "get_number_of_sources"),
    ("Citations", "get_number_of_citations"),
    ("Notes", "get_number_of_notes"),
    ("Media Objects", "get_number_of_media"),
    ("Repositories", "get_number_of_repositories"),
)


def addon_path(choice: str) -> Path:
    """Which copy of the addon to exercise.

    The installed copy is the one the running Gramps loads, so it is the
    default; the source tree is the fallback when the addon has not been
    installed yet.
    """
    if choice == "source":
        return REPO
    if choice == "installed":
        return INSTALLED_DIR
    if INSTALLED_DIR.is_dir():
        return INSTALLED_DIR
    return REPO


def copy_tree(source: Path, target: Path) -> None:
    """Copy a Gramps tree, taking a consistent snapshot of its database.

    The tree may be open in a running Gramps, so the database file is
    copied with SQLite's backup rather than by reading the bytes: that
    gives a snapshot that is consistent even if a write lands halfway
    through.
    """
    shutil.copytree(source, target)
    live = source / "sqlite.db"
    copy = target / "sqlite.db"
    if live.is_file() and copy.is_file():
        src = sqlite3.connect(f"file:{live.as_posix()}?mode=ro", uri=True)
        try:
            dst = sqlite3.connect(copy)
            try:
                src.backup(dst)
            finally:
                dst.close()
        finally:
            src.close()


def read_counts(tree) -> dict[str, int]:
    """How many of each kind of thing the RootsMagic file holds."""
    return {
        "People": len(tree.people),
        "Families": len(tree.families),
        "Events": len(tree.events),
        "Places": len(tree.places),
        "Sources": len(tree.sources),
        "Citations": len(tree.citations),
        "Notes": len(tree.notes),
        "Media Objects": len(tree.media),
        "Repositories": len(tree.repositories),
    }


def count_from_db(db) -> dict[str, int]:
    """How many of each kind of thing actually landed in the tree."""
    return {label: getattr(db, method)() for label, method in KINDS}


def check_links(db) -> list[str]:
    """Every reference in the tree must point at something in the tree.

    A dangling handle is the failure that matters most in an import: the
    object looks fine in the tree view and blows up when it is opened.
    """
    problems = []

    def resolve(kind, getter, handle):
        try:
            return getter(handle) is not None
        except Exception as exc:  # a broken handle raises, not returns
            problems.append(f"{kind} {handle}: {exc}")
            return False

    for handle in db.get_person_handles():
        person = db.get_person_from_handle(handle)
        for ref in person.get_event_ref_list():
            resolve("event", db.get_event_from_handle, ref.get_reference_handle())
        for ref in person.get_parent_family_handle_list():
            resolve("family", db.get_family_from_handle, ref)
        for ref in person.get_family_handle_list():
            resolve("family", db.get_family_from_handle, ref)
        for ref in person.get_citation_list():
            resolve("citation", db.get_citation_from_handle, ref)
        for ref in person.get_note_list():
            resolve("note", db.get_note_from_handle, ref)

    for handle in db.get_event_handles():
        event = db.get_event_from_handle(handle)
        if event.get_place_handle():
            resolve("place", db.get_place_from_handle, event.get_place_handle())
        for ref in event.get_citation_list():
            resolve("citation", db.get_citation_from_handle, ref)
        for ref in event.get_note_list():
            resolve("note", db.get_note_from_handle, ref)

    for handle in db.get_family_handles():
        family = db.get_family_from_handle(handle)
        if family.get_father_handle():
            resolve("person", db.get_person_from_handle, family.get_father_handle())
        if family.get_mother_handle():
            resolve("person", db.get_person_from_handle, family.get_mother_handle())
        for ref in family.get_child_ref_list():
            resolve("person", db.get_person_from_handle, ref.get_reference_handle())
        for ref in family.get_event_ref_list():
            resolve("event", db.get_event_from_handle, ref.get_reference_handle())
        for ref in family.get_note_list():
            resolve("note", db.get_note_from_handle, ref)

    for handle in db.get_citation_handles():
        citation = db.get_citation_from_handle(handle)
        resolve("source", db.get_source_from_handle, citation.get_reference_handle())
        for ref in citation.get_note_list():
            resolve("note", db.get_note_from_handle, ref)

    for handle in db.get_source_handles():
        source = db.get_source_from_handle(handle)
        for ref in source.get_reporef_list():
            resolve(
                "repository", db.get_repository_from_handle, ref.get_reference_handle()
            )
        for ref in source.get_note_list():
            resolve("note", db.get_note_from_handle, ref)

    for handle in db.get_place_handles():
        place = db.get_place_from_handle(handle)
        for ref in place.get_placeref_list():
            resolve("place", db.get_place_from_handle, ref.get_reference_handle())
        for ref in place.get_note_list():
            resolve("note", db.get_note_from_handle, ref)

    for handle in db.get_media_handles():
        item = db.get_media_from_handle(handle)
        for ref in item.get_note_list():
            resolve("note", db.get_note_from_handle, ref)

    for handle in db.get_repository_handles():
        repository = db.get_repository_from_handle(handle)
        for ref in repository.get_note_list():
            resolve("note", db.get_note_from_handle, ref)

    return problems


def check_identity(db) -> tuple[int, int]:
    """How many objects carry the RootsMagic identity.

    A person carries their RootsMagic UUID as ``_UID``; the objects
    Gramps gives an attribute slot carry ``_RMID``. Places, repositories
    and notes have no attribute slot in Gramps, so they are expected to
    carry neither.
    """
    uid = 0
    for handle in db.get_person_handles():
        person = db.get_person_from_handle(handle)
        types = [str(attr.get_type()) for attr in person.get_attribute_list()]
        if "_UID" in types:
            uid += 1

    rmid = 0
    groups = (
        (db.get_family_handles(), db.get_family_from_handle, "Family"),
        (db.get_event_handles(), db.get_event_from_handle, "Event"),
        (db.get_media_handles(), db.get_media_from_handle, "Media"),
        (db.get_source_handles(), db.get_source_from_handle, "Source"),
        (db.get_citation_handles(), db.get_citation_from_handle, "Citation"),
    )
    for handles, getter, kind in groups:
        for handle in handles:
            obj = getter(handle)
            values = [attr.get_value() for attr in obj.get_attribute_list()]
            if any(value.startswith(f"{kind}:") for value in values):
                rmid += 1
    return uid, rmid


def expected_counts(tree) -> dict[str, int]:
    """How many of each kind of thing should land in the tree.

    Two things cannot come across, and both are counted here from the
    RootsMagic side rather than taken from the import report, so that
    the report is checked against something rather than against itself.
    """
    counts = read_counts(tree)

    source_ids = {source.source_id for source in tree.sources}
    counts["Citations"] -= sum(
        1 for citation in tree.citations if citation.source_id not in source_ids
    )

    counts["Media Objects"] -= sum(
        1 for media in tree.media if not (media.url or media.media_path)
    )

    return counts


class RecordingUser(User):
    """A Gramps user that keeps what it was told.

    The addon reports a refusal through ``notify_error``. The smoke test
    wants to say *why* it refused, so the messages are kept rather than
    shown in a dialog that nobody is watching.
    """

    def __init__(self):
        super().__init__()
        self.errors: list[tuple[str, str]] = []

    def notify_error(self, title, error=""):
        self.errors.append((title, error))


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("rmtree", help="the RootsMagic file to import")
    parser.add_argument(
        "--tree",
        help="a Gramps tree directory to copy as the starting point",
    )
    parser.add_argument(
        "--addon",
        choices=("installed", "source"),
        help="which copy of the addon to exercise (default: the installed one)",
    )
    parser.add_argument(
        "--keep",
        action="store_true",
        help="keep the scratch tree instead of deleting it",
    )
    args = parser.parse_args(argv)

    addon = addon_path(args.addon or "")
    prepare_path(addon)

    from gramps.plugins.db.dbapi.sqlite import SQLite

    import Rm11Import
    from rmimport.reader import read_tree
    from rmread import SchemaError

    rmtree = Path(args.rmtree).expanduser()
    if not rmtree.is_file():
        print(f"no such file: {rmtree}")
        return 2

    print(f"addon:    {addon}")
    print(f"source:   {rmtree}")

    print("\nreading the RootsMagic file...")
    try:
        tree = read_tree(rmtree)
    except SchemaError as err:
        # The addon refuses a file that is not a RootsMagic database and
        # says so; the smoke test says the same thing.
        print(f"\nrefused: {err}")
        return 2
    rm_counts = read_counts(tree)
    print(f"RootsMagic version {tree.rm_version}")
    for label, _ in KINDS:
        print(f"  {label:<14} {rm_counts[label]}")

    scratch = Path(tempfile.mkdtemp(prefix="rm11_smoke_"))
    work = scratch / "grampsdb"
    try:
        if args.tree:
            copy_tree(Path(args.tree).expanduser(), work)
            print(f"\ncopied the tree {args.tree}")
        else:
            work.mkdir(parents=True)
            print("\nstarting from an empty tree")

        db = SQLite()
        db.load(work)
        try:
            before = count_from_db(db)
            print("tree before the import:")
            for label, _ in KINDS:
                print(f"  {label:<14} {before[label]}")

            # The tree may already hold data, and that data may already
            # have problems of its own. Only what the import adds is
            # the addon's doing.
            before_problems = check_links(db)
            if before_problems:
                print(
                    f"  ({len(before_problems)} dangling reference(s) already in the tree)"
                )

            print("\nimporting...")
            user = RecordingUser()
            info = Rm11Import.importData(db, str(rmtree), user)
            if info is None:
                print("\nthe import was refused:")
                for title, error in user.errors:
                    print(f"  {title}: {error}")
                return 1

            print("\nimport report:")
            for label, value in info.counts.items():
                print(f"  {label:<14} {value}")
            for label, value in info.notes.items():
                print(f"  ! {label}: {value}")

            after = count_from_db(db)
            print("\ntree after the import:")
            for label, _ in KINDS:
                added = after[label] - before[label]
                print(f"  {label:<14} {after[label]:<8} (+{added})")

            problems = []

            # The report's own numbers must agree with the tree.
            for label, _ in KINDS:
                if info.counts.get(label) != after[label] - before[label]:
                    problems.append(
                        f"{label}: the report says {info.counts.get(label)}, "
                        f"the tree gained {after[label] - before[label]}"
                    )

            # And the tree must hold what the RootsMagic file held, less
            # what could not come across.
            expected = expected_counts(tree)
            for label, _ in KINDS:
                gained = after[label] - before[label]
                if expected[label] != gained:
                    problems.append(
                        f"{label}: expected {expected[label]}, the tree gained {gained}"
                    )

            print("\nchecking the links...")
            link_problems = check_links(db)
            # Only the ones the import is responsible for.
            new_link_problems = [
                problem for problem in link_problems if problem not in before_problems
            ]
            problems.extend(new_link_problems)
            print(f"  {len(link_problems)} dangling reference(s) in the tree")
            print(f"  {len(new_link_problems)} of them added by the import")

            uid, rmid = check_identity(db)
            print(f"  {uid} person(s) carry their RootsMagic UUID")
            print(f"  {rmid} object(s) carry their RootsMagic id")

            print()
            if problems:
                print("PROBLEMS:")
                for problem in problems:
                    print(f"  - {problem}")
                return 1
            print("OK: the counts agree and every reference resolves.")
            return 0
        finally:
            db.close()
    finally:
        if args.keep:
            print(f"\nscratch tree kept at {scratch}")
        else:
            shutil.rmtree(scratch, ignore_errors=True)


if __name__ == "__main__":
    sys.exit(main())
