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

"""RootsMagic's source template language.

RootsMagic renders a citation by applying the source template's
footnote, short footnote and bibliography formats to the fields the
citation holds: the master source's fields, with the citation's own
fields taking the master's place where the two have a field of the
same name. The template is a row of RootsMagic's
``SourceTemplateTable``, and the format is RootsMagic's own template
language:

.. code-block:: text

    [Author], <i>[Title]</i> ([PubPlace]: [Publisher], [PubDate]).

Fields are in square brackets, their options after colons, switches
and formatting codes in angle brackets, and a ``/`` before a
character prints that character rather than treating it as markup.

The language is a fact about the RootsMagic file format, so it lives
here rather than in the reader or in the builders — the same reason
:mod:`rmimport.rmfields` holds the detail fields and
:mod:`rmimport.rmdate` holds the date codes.

What the renderer cannot do, it does not guess at. A field option
that depends on the field's *type* — the name options, the place
options, the date options — needs to know whether the field holds a
name, a place or a date, and RootsMagic keeps that in the template's
field definitions. When those cannot be read, the shape of the value
is used instead: a value with commas in it is treated as a place, a
value without as a name.
"""

from __future__ import annotations

import re
import xml.etree.ElementTree as ElementTree
from collections.abc import Mapping, Sequence
from dataclasses import dataclass

#: The kinds of field a RootsMagic source template defines.
NAME = "name"
DATE = "date"
PLACE = "place"
TEXT = "text"

#: The formatting codes RootsMagic's templates use.
FORMATTING_CODES = frozenset({"i", "b", "u", "sc", "sup", "sub"})

#: The formatting codes the renderer keeps.
#:
#: `<i>` and `<b>` are the two the note pipeline reads as styles.
#: The others — underline, small caps, superscript, subscript — have
#: no tag the pipeline knows, and a note carrying a tag nobody can
#: read reads as a defect. Their text is kept; their tag is dropped.
KEPT_CODES = ("i", "b")

#: The rank prefixes RootsMagic keeps in front of a name.
PREFIXES = frozenset(
    {
        "dr",
        "mr",
        "mrs",
        "ms",
        "miss",
        "prof",
        "professor",
        "rev",
        "reverend",
        "sir",
        "lady",
        "lord",
        "capt",
        "captain",
        "col",
        "colonel",
        "gen",
        "general",
        "maj",
        "major",
        "lt",
        "lieutenant",
        "sgt",
        "sergeant",
        "hon",
        "judge",
        "rabbi",
        "mme",
        "mlle",
        "msgr",
        "drs",
        "st",
        "saint",
    }
)

#: The suffixes RootsMagic keeps at the end of a name.
SUFFIXES = frozenset({"jr", "sr", "ii", "iii", "iv", "v", "esq"})

#: The characters a ``/`` escapes.
ESCAPED = frozenset("<>[]/")

#: The months RootsMagic writes a date with.
MONTHS = frozenset(
    {
        "jan",
        "feb",
        "mar",
        "apr",
        "may",
        "jun",
        "jul",
        "aug",
        "sep",
        "oct",
        "nov",
        "dec",
    }
)

#: A year, as it is written in a date.
_YEAR_RE = re.compile(r"(?<![0-9])(1[0-9]{3}|2[0-9]{3})(?![0-9])")

#: A date written the way RootsMagic writes a date in a field value:
#: a type letter, a sign, and then the year, the month and the day.
_DATE_CODE_RE = re.compile(r"^[A-Za-z]\.[+-](\d{4})\d{2}\d{2}")


@dataclass(frozen=True)
class _Name:
    """A name, split into the parts RootsMagic keeps for it."""

    surname: str = ""
    given: str = ""
    prefix: str = ""
    suffix: str = ""
    nickname: str = ""

    def full(self) -> str:
        """The name as RootsMagic writes it out in full."""
        return _join(self.prefix, self.given, self.nickname, self.surname, self.suffix)

    def reversed(self) -> str:
        """The name with the surname first, as RootsMagic reverses it.

        The prefix stays in front of the given names — RootsMagic
        reverses a name into "Grong, Major Thomas", not "Grong, Thomas,
        Major".
        """
        return _join(
            f"{self.surname},",
            self.prefix,
            self.given,
            self.nickname,
            self.suffix,
        )


def _join(*parts: str) -> str:
    """The parts that have something in them, separated by spaces."""
    return " ".join(part for part in parts if part)


@dataclass(frozen=True)
class _Field:
    """A field in a template: a name and the options on it."""

    name: str = ""
    options: tuple[str, ...] = ()


@dataclass(frozen=True)
class _Literal:
    """Plain text in a template."""

    text: str = ""


@dataclass(frozen=True)
class _Code:
    """A formatting code, such as `<i>` or `</i>`."""

    code: str = ""
    closing: bool = False


@dataclass(frozen=True)
class _Switch:
    """A switch: pieces of template, of which one is written.

    ``kind`` is ``"simple"``, ``"value"`` or ``"private"``. The other
    switches RootsMagic has — the gender, living and plural switches —
    are about people, and a source template has no people to ask
    about, so they are not rendered.
    """

    kind: str = "simple"
    pieces: tuple[tuple[object, ...], ...] = ()


# --- parsing ---------------------------------------------------------------


def _parse_field(text: str, pos: int) -> tuple[_Field, int]:
    """The field at ``text[pos]``, which is a ``[``."""
    end = _closing_bracket(text, pos)
    body = text[pos + 1 : end]
    parts = body.split(":")
    name = parts[0].strip()
    # A witness field carries an index — "[Bridesmaid(3)]" — which a
    # source template never has.
    name = re.sub(r"\(\d+\)$", "", name).strip()
    options = tuple(option.strip().casefold() for option in parts[1:] if option.strip())
    return _Field(name=name, options=options), end + 1


def _closing_bracket(text: str, pos: int) -> int:
    """Where the ``]`` that closes the bracket at ``text[pos]`` is."""
    index = pos + 1
    while index < len(text):
        char = text[index]
        if char == "/" and index + 1 < len(text) and text[index + 1] in ESCAPED:
            index += 2
            continue
        if char == "]":
            return index
        index += 1
    return len(text)


def _parse_sequence(
    text: str, pos: int, in_switch: bool
) -> tuple[tuple[object, ...], int]:
    """The nodes from ``pos`` on, up to a ``|`` or a ``>``.

    The ``|`` only ends the sequence inside a switch, where it
    separates the switch's pieces; at the top level it is plain text.
    """
    nodes: list[object] = []
    literal: list[str] = []

    def flush() -> None:
        if literal:
            nodes.append(_Literal("".join(literal)))
            literal.clear()

    while pos < len(text):
        char = text[pos]
        if char == "/" and pos + 1 < len(text) and text[pos + 1] in ESCAPED:
            literal.append(text[pos + 1])
            pos += 2
            continue
        if char == "[":
            flush()
            field, pos = _parse_field(text, pos)
            nodes.append(field)
            continue
        if char == "<":
            flush()
            node, pos = _parse_angle(text, pos)
            nodes.append(node)
            continue
        if in_switch and char in "|>":
            break
        literal.append(char)
        pos += 1

    flush()
    return tuple(nodes), pos


def _parse_angle(text: str, pos: int) -> tuple[object, int]:
    """The switch or formatting code at ``text[pos]``, which is a ``<``."""
    pos += 1
    if pos < len(text) and text[pos] == "/":
        end = text.find(">", pos)
        if end < 0:
            end = len(text) - 1
        return _Code(code=text[pos + 1 : end].strip().casefold(), closing=True), end + 1

    kind = ""
    if pos < len(text) and text[pos] in "?!%@#":
        marker = text[pos]
        pos += 1
        kind = {"?": "value", "!": "private"}.get(marker, marker)

    end = text.find(">", pos)
    if end < 0:
        end = len(text) - 1
    word = text[pos:end].strip().casefold()
    if kind == "" and word in FORMATTING_CODES:
        # A formatting code, whose body is whatever follows it.
        return _Code(code=word, closing=False), end + 1

    pieces: list[tuple[object, ...]] = []
    while True:
        nodes, pos = _parse_sequence(text, pos, in_switch=True)
        pieces.append(nodes)
        if pos < len(text) and text[pos] == "|":
            pos += 1
            continue
        break
    if pos < len(text) and text[pos] == ">":
        pos += 1
    return _Switch(kind=kind or "simple", pieces=tuple(pieces)), pos


def _parse(text: str) -> tuple[object, ...]:
    """A template, as a tree of nodes."""
    nodes, _ = _parse_sequence(text, 0, in_switch=False)
    return nodes


# --- rendering -------------------------------------------------------------


def render(
    format_string: str,
    fields: Mapping[str, str],
    types: Mapping[str, str] | None = None,
) -> str:
    """A template rendered against the fields a citation holds.

    Parameters
    ----------
    format_string
        The template: RootsMagic's own format, with its fields in
        square brackets and its switches in angle brackets.
    fields
        The field values, keyed by field name. The names are matched
        without regard to case, as RootsMagic matches them.
    types
        The kind of each field — ``"name"``, ``"date"``, ``"place"``
        or ``"text"`` — where RootsMagic's template definitions could
        be read. A field whose kind is not known is judged by the
        shape of its value.

    Returns
    -------
    str
        The rendered text, still carrying RootsMagic's markup for the
        styling the note pipeline reads.
    """
    if not format_string:
        return ""
    nodes = _parse(format_string)
    rendered = _render_nodes(nodes, fields, types or {})
    return _one_line(rendered)


def _one_line(text: str) -> str:
    """The text with its line breaks and runs of spaces tidied up.

    A note is one line: a note that sprawls over several reads as a
    dump of the import rather than as the researcher's citation.
    """
    return " ".join(text.split())


def _render_nodes(
    nodes: Sequence[object], fields: Mapping[str, str], types: Mapping[str, str]
) -> str:
    """The nodes rendered, one after another."""
    out: list[str] = []
    for node in nodes:
        if isinstance(node, _Literal):
            out.append(node.text)
        elif isinstance(node, _Field):
            out.append(_render_field(node, fields, types))
        elif isinstance(node, _Code):
            out.append(_render_code(node))
        elif isinstance(node, _Switch):
            out.append(_render_switch(node, fields, types))
    return "".join(out)


def _render_code(code: _Code) -> str:
    """A formatting code, as the markup the note pipeline reads.

    A code the pipeline has no tag for — underline, small caps,
    superscript, subscript — is dropped: its text stays, but a tag
    nobody can read would sit in the note as a defect.
    """
    if code.code in KEPT_CODES:
        return f"</{code.code}>" if code.closing else f"<{code.code}>"
    return ""


def _render_switch(
    switch: _Switch, fields: Mapping[str, str], types: Mapping[str, str]
) -> str:
    """A switch: the piece of it that RootsMagic would write."""
    if switch.kind == "value":
        expression = switch.pieces[0] if switch.pieces else ()
        true_branch = switch.pieces[1] if len(switch.pieces) > 1 else ()
        false_branch = switch.pieces[2] if len(switch.pieces) > 2 else ()
        if _has_value(expression, fields):
            return _render_nodes(true_branch, fields, types)
        return _render_nodes(false_branch, fields, types)

    if switch.kind == "private":
        # The first piece is the private text, the second what to
        # write in its place. The import carries the researcher's own
        # data, and Gramps has its own privacy flag, so the first
        # piece is the one written.
        first = switch.pieces[0] if switch.pieces else ()
        return _render_nodes(first, fields, types)

    if switch.kind != "simple":
        # The gender, living and plural switches ask about people, and
        # a source template has no people to ask about.
        return ""

    for piece in switch.pieces:
        # A piece with no field in it is written whatever it says; a
        # piece whose fields are all empty is skipped, and the next
        # piece of the switch is tried.
        if not _has_fields(piece) or _has_value(piece, fields):
            return _render_nodes(piece, fields, types)
    return ""


def _has_fields(nodes: Sequence[object]) -> bool:
    """Whether any field is referred to in the nodes."""
    for node in nodes:
        if isinstance(node, _Field):
            return True
        if isinstance(node, _Switch):
            for piece in node.pieces:
                if _has_fields(piece):
                    return True
    return False


def _has_value(nodes: Sequence[object], fields: Mapping[str, str]) -> bool:
    """Whether any field in the nodes holds something.

    A piece with no field in it is written whatever it says; a piece
    whose fields are all empty is skipped, and the next piece of the
    switch is tried.
    """
    for node in nodes:
        if isinstance(node, _Field):
            if _value_of(node, fields):
                return True
        elif isinstance(node, _Switch):
            for piece in node.pieces:
                if _has_value(piece, fields):
                    return True
    return False


def _value_of(field: _Field, fields: Mapping[str, str]) -> str:
    """The value a field holds, matched without regard to case."""
    return fields.get(field.name.strip().casefold(), "").strip()


def _render_field(
    field: _Field, fields: Mapping[str, str], types: Mapping[str, str]
) -> str:
    """A field, with its options applied."""
    value = _value_of(field, fields)
    if not value:
        return ""
    kind = types.get(field.name.strip().casefold()) or _guess_kind(value)
    value = _abbreviate(value, field.options)
    value = _apply_kind(value, kind, field.options)
    value = _capitalise(value, field.options)
    return value


def _abbreviate(value: str, options: Sequence[str]) -> str:
    """The value as the abbreviation options ask for it.

    A value may hold an abbreviation after a ``||``: "Post Office
    Box 1010 || PO Box 1010". RootsMagic writes what comes before the
    bar unless the template asks for the abbreviation.
    """
    if "||" not in value:
        return value
    before, _, after = value.partition("||")
    if "abbrev" in options:
        return after.strip() or before.strip()
    return before.strip()


def _capitalise(value: str, options: Sequence[str]) -> str:
    """The value as the capitalisation options ask for it."""
    if "upper" in options:
        return value.upper()
    if "lower" in options:
        return value.lower()
    if "proper" in options:
        return " ".join(word[:1].upper() + word[1:] for word in value.split(" "))
    if "caps" in options:
        return value[:1].upper() + value[1:]
    return value


def _apply_kind(value: str, kind: str, options: Sequence[str]) -> str:
    """The value as the options for its kind ask for it."""
    if kind == PLACE:
        return _apply_place_options(value, options)
    if kind == DATE:
        return _apply_date_options(value, options)
    if kind == NAME:
        return _apply_name_options(value, options)
    return value


def _guess_kind(value: str) -> str:
    """The kind of a field whose kind is not known.

    A value with three or more parts in it is a place — "Ames, Story,
    Iowa, United States" — and a value with fewer is a name, whether
    it is written "Major Thomas Grong" or "Grong, Thomas". A value
    written as a date is a date. RootsMagic knows the kind for
    certain; this is the reading used when its template definitions
    cannot be read.
    """
    parts = [part.strip() for part in value.split(",") if part.strip()]
    if len(parts) > 2:
        return PLACE
    if _looks_like_a_date(value):
        return DATE
    return NAME


def _looks_like_a_date(value: str) -> bool:
    """Whether the value is written as a date."""
    words = {word.strip(".").casefold() for word in value.replace(",", " ").split()}
    if not words & MONTHS:
        return False
    return bool(_YEAR_RE.search(value))


# --- names -----------------------------------------------------------------


def _apply_name_options(value: str, options: Sequence[str]) -> str:
    """A name, as the name options ask for it."""
    if not any(
        option in options
        for option in (
            "reverse",
            "surname",
            "given",
            "first",
            "prefix",
            "suffix",
            "nickname",
            "casual",
        )
    ):
        return value
    name = _split_name(value)
    if "reverse" in options:
        return name.reversed()
    if "surname" in options:
        return name.surname
    if "given" in options:
        return name.given
    if "first" in options:
        return name.given.split(" ")[0] if name.given else ""
    if "prefix" in options:
        return name.prefix
    if "suffix" in options:
        return name.suffix
    if "nickname" in options:
        return name.nickname
    if "casual" in options:
        return name.nickname or (name.given.split(" ")[0] if name.given else "")
    return value


def _split_name(value: str) -> _Name:
    """A name value, split into the parts RootsMagic keeps for it.

    RootsMagic parses a name into a surname, given names, a prefix, a
    suffix and a nickname, and keeps them apart. The blob holds the
    name as one string, so the parts are read back out of it: a name
    written "Surname, Given" keeps that order, and a name written
    "Given Surname" has its last word for a surname.
    """
    text = " ".join(value.split())
    if not text:
        return _Name()

    nickname = ""
    quoted = re.search(r'"([^"]*)"', text)
    if quoted:
        nickname = quoted.group(1).strip()
        text = " ".join((text[: quoted.start()] + " " + text[quoted.end() :]).split())

    parts = [part.strip() for part in text.split(",") if part.strip()]
    if len(parts) >= 2:
        suffix = ""
        rest = parts[1]
        if len(parts) > 2 and _is_suffix(parts[-1]):
            suffix = parts[-1]
        given, prefix = _split_given(rest)
        return _Name(
            surname=parts[0],
            given=given,
            prefix=prefix,
            suffix=suffix,
            nickname=nickname,
        )

    words = text.split(" ")
    suffix = ""
    if len(words) > 1 and _is_suffix(words[-1]):
        suffix = words[-1]
        words = words[:-1]
    surname = words[-1] if words else ""
    given, prefix = _split_given(" ".join(words[:-1]))
    return _Name(
        surname=surname, given=given, prefix=prefix, suffix=suffix, nickname=nickname
    )


def _split_given(text: str) -> tuple[str, str]:
    """The given names and the prefix in front of them."""
    words = text.split(" ")
    if not words:
        return "", ""
    prefix = ""
    if len(words) > 1 and _is_prefix(words[0]):
        prefix = words[0]
        words = words[1:]
    return " ".join(words), prefix


def _is_prefix(word: str) -> bool:
    """Whether the word is one of the rank prefixes."""
    return word.casefold().strip(".") in PREFIXES


def _is_suffix(word: str) -> bool:
    """Whether the word is one of the suffixes."""
    return word.casefold().strip(".") in SUFFIXES


# --- places ----------------------------------------------------------------


def _apply_place_options(value: str, options: Sequence[str]) -> str:
    """A place, as the place options ask for it."""
    parts = [part.strip() for part in value.split(",") if part.strip()]
    if not parts:
        return value
    if "reverse" in options:
        return ". ".join(reversed(parts))
    if "reversecomma" in options:
        return ", ".join(reversed(parts))
    if "first" in options:
        return parts[0]
    if "last" in options:
        return parts[-1]
    return value


# --- dates -----------------------------------------------------------------


def _apply_date_options(value: str, options: Sequence[str]) -> str:
    """A date, as the date options ask for it."""
    if "year" in options:
        return _year_of(value)
    if "commas" in options:
        return re.sub(r"\s+(\d{4})\b", r", \1", value)
    if "nocommas" in options:
        return re.sub(r",\s*(\d{4})\b", r" \1", value)
    return value


def _year_of(value: str) -> str:
    """The year of a date value.

    A date field holds the date as the researcher wrote it, or in
    RootsMagic's own date code; either way the year is in it.
    """
    match = _DATE_CODE_RE.match(value)
    if match:
        return match.group(1)
    found = _YEAR_RE.search(value)
    return found.group(1) if found else value


# --- the template's own field definitions ----------------------------------


def field_types(blob) -> dict[str, str]:
    """The kind of each of a template's fields.

    RootsMagic keeps the definitions of a template's fields in a blob
    on the template row. The shape of that blob is not documented, so
    this reads what it can: a field's name and the kind of field it
    is, under whichever element names RootsMagic uses for them.

    A blob that cannot be read leaves the kinds unknown, and the
    renderer judges a field by the shape of its value instead.
    """
    if blob is None:
        return {}
    data = blob.encode("utf-8") if isinstance(blob, str) else bytes(blob)
    if not data.strip():
        return {}
    try:
        root = ElementTree.fromstring(data)
    except ElementTree.ParseError:
        return {}

    types: dict[str, str] = {}
    for element in root.iter():
        name = _child_text(element, "name")
        if not name:
            continue
        kind = _kind_of(_child_text(element, "type"))
        if kind:
            types[name.strip().casefold()] = kind
    return types


def _child_text(element, tag: str) -> str:
    """The text of a child element, matched without regard to case."""
    for child in element:
        if child.tag.casefold() == tag:
            return "".join(child.itertext()).strip()
    return ""


def _kind_of(text: str) -> str:
    """The kind of field a type name names."""
    word = text.strip().casefold()
    if word.startswith("name"):
        return NAME
    if word.startswith("date"):
        return DATE
    if word.startswith("place"):
        return PLACE
    if word.startswith("text"):
        return TEXT
    return ""


__all__ = ["DATE", "NAME", "PLACE", "TEXT", "field_types", "render"]
