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

"""RootsMagic note markup → Gramps notes.

RootsMagic stores note text in a small HTML-ish dialect: ``<b>`` and
``<i>`` for character styles, ``<br>`` for a line break, ``<a href>``
for a link. The tokenizer lives in the vendored ``rmread`` package
(``rmread.rmtext``), because it is a fact about the RootsMagic file
format rather than about Gramps.

This module turns that markup into a Gramps
:class:`~gramps.gen.lib.note.Note`, carrying the styling across as
Gramps style tags so the researcher's bold and italic survive the
import.
"""

from __future__ import annotations

from rmread.rmtext import plain_text

from gramps.gen.lib.note import Note
from gramps.gen.lib.styledtext import StyledText
from gramps.gen.lib.styledtexttag import StyledTextTag
from gramps.gen.lib.styledtexttagtype import StyledTextTagType

#: RootsMagic style name → Gramps style tag name.
#:
#: ``rmread.rmtext`` reports the styles as "bold", "italic" and
#: "link"; Gramps' own English style names are the same words.
STYLE_NAMES: dict[str, str] = {
    "bold": "bold",
    "italic": "italic",
    "link": "link",
}


def build_styled_text(markup: str) -> StyledText:
    """Turn RootsMagic markup into a Gramps ``StyledText``.

    Parameters
    ----------
    markup
        The raw RootsMagic text, still carrying its tags.

    Returns
    -------
    StyledText
        The plain text with Gramps style tags over it. A string with
        no markup comes back as plain text with no tags.
    """
    resolved = plain_text(markup)
    text = resolved.text

    # Group the ranges by style: one Gramps tag per style, holding
    # every range for that style.
    by_style: dict[str, list[tuple[int, int]]] = {}
    # A link's address belongs to the range it covers, so the link
    # ranges are kept with their addresses rather than pooled.
    link_ranges: list[tuple[tuple[int, int], str]] = []
    for span in resolved.spans:
        name = STYLE_NAMES.get(span.style)
        if not name:
            continue
        by_style.setdefault(name, []).append((span.start, span.end))
        if name == "link":
            link_ranges.append(((span.start, span.end), span.value))

    tags: list[StyledTextTag] = []
    for name, ranges in by_style.items():
        if name == "link":
            tags.extend(_link_tags(link_ranges))
            continue
        tag = StyledTextTag()
        # ``set_from_xml_str`` matches on the *English* style name, so
        # the tag is the same whatever locale Gramps is running in.
        tag.name.set_from_xml_str(name)
        tag.value = True
        tag.ranges = ranges
        tags.append(tag)

    return StyledText(text, tags)


def _link_tags(links: list[tuple[tuple[int, int], str]]) -> list[StyledTextTag]:
    """One Gramps tag per address a note links to.

    A Gramps tag carries one value over every range it holds, so the
    ranges that share an address go into one tag and a note with two
    different links gets a tag for each. One tag for both would send
    the first link to the second one's address.
    """
    by_url: dict[str, list[tuple[int, int]]] = {}
    for (start, end), url in links:
        by_url.setdefault(url, []).append((start, end))

    tags: list[StyledTextTag] = []
    for url, ranges in by_url.items():
        tag = StyledTextTag()
        # ``set_from_xml_str`` matches on the *English* style name, so
        # the tag is the same whatever locale Gramps is running in.
        tag.name.set_from_xml_str("link")
        tag.value = url
        tag.ranges = ranges
        tags.append(tag)
    return tags


def build_note(markup: str, note_type: str) -> Note:
    """Build a Gramps note from RootsMagic markup.

    Parameters
    ----------
    markup
        The raw RootsMagic text.
    note_type
        A Gramps note type name, spelled in English — "Person Note",
        "Source text", "Citation" and so on.

    Returns
    -------
    Note
        The note, with its styling and its type set.
    """
    note = Note()
    note.set_styledtext(build_styled_text(markup))
    # ``set_from_xml_str`` rather than ``set_type``: the latter looks
    # the name up in a table keyed on the *translated* string, so a
    # Gramps running in another language would make every note a
    # custom type.
    note.type.set_from_xml_str(note_type)
    return note


def plain_text_of(markup: str) -> str:
    """The plain text of RootsMagic markup, with no styling.

    Used where Gramps wants plain text only — a note preview, for
    instance.
    """
    return plain_text(markup).text


#: Kept so the module's public surface is explicit.
__all__ = ["STYLE_NAMES", "build_note", "build_styled_text", "plain_text_of"]
