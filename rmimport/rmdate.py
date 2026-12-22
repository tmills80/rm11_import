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

"""RootsMagic's date vocabulary.

RootsMagic does **not** store the researcher's words for a date. It
stores a fixed-layout code, and renders the words from it:

``D.+18910405..+00000000..``

is 5 April 1891. The layout is the same for every date, and the
positions mean:

===  ==================================================================
 1   the type: ``D`` for a standard date, ``Q`` for a Quaker date,
     ``R`` for a quarter date, ``T`` for a literal the researcher typed
     that RM could not make sense of
 2   the *directional* modifier — before, after, from, to, between…
 3   ``-`` if the year is BC
 4-7 the year, ``0000`` for "no year"
 8-9 the month, ``00`` for "no month"; for a quarter date, the quarter
10-11 the day, ``00`` for "no day"
12   ``/`` when the year is a double year (1675/6)
13   the *qualitative* modifier — about, estimated, calculated, and the
     confidence words (certain, probably, possibly…)
14   ``-`` if the second year is BC
15-18 the second year
19-20 the second month
21-22 the second day
23   ``/`` when the second year is a double year
24   the qualitative modifier of the second date
===  ==================================================================

The evidence for this layout is Tom Holden's decoder for RootsMagic
dates and R. Steven Turley's bit-field description of ``SortDate``,
both published at https://sqlitetoolsforrootsmagic.com/, and the
community's reverse-engineered schema at
https://github.com/RichardOtter/RootsMagic_Database_Design (branch
``Schema_Version_11``), cross-checked against RootsMagic's own help
for the vocabulary the codes stand for.

Three kinds of date need more than the layout above says:

``Q``
    A Quaker date. The month is the *Quaker* month: the Quaker year
    began in March, so the months run 1 = March to 10 = December, with
    11 = January and 12 = February falling in the following Gregorian
    year. RootsMagic works the Gregorian equivalent out for its own
    sort date, and so does this module.

``R``
    A quarter date. The month field holds the quarter (1 to 4), not a
    month.

``.``
    No date at all: the whole column is one character.

The ``SortDate`` column is a packed 64-bit value that encodes the same
date for sorting. It is a fallback here, for the rows whose ``Date``
column is empty, and a cross-check on the rows that are not.

Deliberately free of any Gramps import: the result is a plain
dataclass, so this module can be tested without Gramps installed.
:mod:`rmimport.grampsdate` converts it into a
:class:`gramps.gen.lib.date.Date`.
"""

from __future__ import annotations

import re
from dataclasses import dataclass

#: RootsMagic's month abbreviations, in the order it writes them.
MONTH_NAMES: tuple[str, ...] = (
    "",
    "Jan",
    "Feb",
    "Mar",
    "Apr",
    "May",
    "Jun",
    "Jul",
    "Aug",
    "Sep",
    "Oct",
    "Nov",
    "Dec",
)

#: RootsMagic's quarter names, in the order it writes them.
QUARTER_NAMES: tuple[str, ...] = ("", "Q1", "Q2", "Q3", "Q4")

#: The types of RootsMagic date, from the first character of the code.
TYPE_STANDARD = "D"
TYPE_QUAKER = "Q"
TYPE_QUARTER = "R"
TYPE_TEXT = "T"

#: The year the Quaker calendar was abandoned in England. RootsMagic
#: keeps a plain Gregorian date under the "Q" type from this year on,
#: so the Quaker month arithmetic only applies before it.
QUAKER_LAST_YEAR = 1752

#: The year a ``SortDate`` holds when the date has a month and a day
#: but no year.
NO_YEAR = 6383

#: The length of each month, for checking a day against its month.
_MONTH_LENGTHS: tuple[int, ...] = (31, 28, 31, 30, 31, 30, 31, 31, 30, 31, 30, 31)

#: The modifier vocabulary this module produces. These strings are
#: mapped to Gramps' ``Date.MOD_*`` constants by
#: :mod:`rmimport.grampsdate` — they are kept independent of Gramps so
#: this module stays importable without it.
MOD_NONE = "none"
MOD_BEFORE = "before"
MOD_AFTER = "after"
MOD_ABOUT = "about"
MOD_RANGE = "range"
MOD_SPAN = "span"
MOD_FROM = "from"
MOD_TO = "to"
MOD_OR = "or"
MOD_TEXT = "text"

#: The quality vocabulary this module produces.
QUAL_NONE = "none"
QUAL_ESTIMATED = "estimated"
QUAL_CALCULATED = "calculated"

#: The code for a date, laid out as RootsMagic writes it.
_CODE_RE = re.compile(
    r"(?P<kind>[A-Za-z])"
    r"(?P<modifier>[-.A-Za-z])"
    r"(?P<sign1>[+-])(?P<year1>\d{4})(?P<month1>\d{2})(?P<day1>\d{2})"
    r"(?P<sep1>[./])(?P<qual1>[A-Za-z0-9.?])"
    r"(?P<sign2>[+-])(?P<year2>\d{4})(?P<month2>\d{2})(?P<day2>\d{2})"
    r"(?P<sep2>[./])(?P<qual2>[A-Za-z0-9.?])$"
)

#: RootsMagic's directional modifier code → (modifier, the word it shows).
#:
#: "since" and "until" have no Gramps equivalent of their own; they are
#: the open-ended ends of a period, so they map to "from" and "to".
#: "by" means "no later than", so it maps to "before".
_DIRECTIONAL: dict[str, tuple[str, str]] = {
    ".": (MOD_NONE, ""),
    "A": (MOD_AFTER, "aft "),
    "B": (MOD_BEFORE, "bef "),
    "F": (MOD_FROM, "from "),
    "I": (MOD_FROM, "since "),
    "R": (MOD_RANGE, "bet "),
    "S": (MOD_SPAN, "from "),
    "T": (MOD_TO, "to "),
    "U": (MOD_TO, "until "),
    "Y": (MOD_BEFORE, "by "),
    "O": (MOD_OR, ""),
    "-": (MOD_SPAN, ""),
}

#: The word that joins the two dates of a range.
_RANGE_SEPARATORS: dict[str, str] = {
    "R": " and ",
    "S": " to ",
    "O": " or ",
    "-": " – ",
}

#: RootsMagic's qualitative modifier code → (modifier, quality, word).
#:
#: "about" and "circa" are modifiers in Gramps; "estimated" and
#: "calculated" are qualities. The confidence words have no Gramps
#: equivalent, so they become "estimated" — except "certain", which is
#: the same as no qualifier at all.
_QUALIFIERS: dict[str, tuple[str | None, str, str]] = {
    ".": (None, QUAL_NONE, ""),
    "A": (MOD_ABOUT, QUAL_NONE, "abt "),
    "C": (MOD_ABOUT, QUAL_NONE, "ca "),
    "E": (None, QUAL_ESTIMATED, "est "),
    "L": (None, QUAL_CALCULATED, "calc "),
    "S": (None, QUAL_ESTIMATED, "say "),
    "6": (None, QUAL_NONE, "cert "),
    "5": (None, QUAL_ESTIMATED, "prob "),
    "4": (None, QUAL_ESTIMATED, "poss "),
    "3": (None, QUAL_ESTIMATED, "lkly "),
    "2": (None, QUAL_ESTIMATED, "appar "),
    "1": (None, QUAL_ESTIMATED, "prhps "),
    "?": (None, QUAL_ESTIMATED, "maybe "),
}

#: The ``SortDate`` value RootsMagic stores for "no date at all".
NO_SORT_DATE = 9223372036854775807

#: What a date's text says when RootsMagic recorded a modifier this
#: importer does not know. RootsMagic's own word for it is not
#: available — the modifier is a code the importer cannot read —
#: so the date says so rather than passing for an ordinary one. It
#: stands where the modifier's own word would stand, so that the
#: text still reads as the date RootsMagic renders.
UNKNOWN_MODIFIER_MARKER = "[unknown modifier]"


@dataclass(frozen=True)
class RmDate:
    """One parsed RootsMagic date.

    ``year`` / ``month`` / ``day`` are 0 when that component is not
    known. ``stop_year`` / ``stop_month`` / ``stop_day`` carry the
    second end of a range; they are 0 for a simple date.

    ``text`` is the date as RootsMagic renders it — the words a
    researcher sees in RootsMagic — and is always kept. It is what
    Gramps shows beside the parsed date.

    ``prefix`` is the kind of code the date was stored as. It is "D"
    for an ordinary date, "Q" for a Quaker date and "R" for a quarter
    date; anything else is a kind this importer does not know, and the
    importer counts those rather than hiding them.

    ``double_year`` and ``stop_double_year`` mark a year that runs
    into the next one — RootsMagic writes 1675/6 — so that the two
    ends of a range can each be a double year.

    ``quarter`` is 1 to 4 for a quarter date. Gramps has no quarter,
    so only the year of such a date comes across and the quarter
    stays in the text.

    ``stop_qualifier`` is the word a *second* end of a range carries
    ("abt ", "est "). A qualifier belongs to the date it sits on, and
    Gramps holds one qualifier for the whole date, so the word stays
    in the text and the importer counts it.

    ``unknown_modifier`` is True when RootsMagic recorded a modifier
    this importer does not know. Gramps has no equivalent, so the
    modifier is dropped: the date says so in its text and the
    importer counts it.
    """

    year: int = 0
    month: int = 0
    day: int = 0
    modifier: str = MOD_NONE
    quality: str = QUAL_NONE
    text: str = ""
    stop_year: int = 0
    stop_month: int = 0
    stop_day: int = 0
    prefix: str = "D"
    double_year: bool = False
    stop_double_year: bool = False
    quarter: int = 0
    stop_qualifier: str = ""
    unknown_modifier: bool = False

    @property
    def is_empty(self) -> bool:
        """True when nothing at all was recorded."""
        return not (
            self.year
            or self.month
            or self.day
            or self.stop_year
            or self.stop_month
            or self.stop_day
            or (self.modifier == MOD_TEXT and self.text)
        )

    @property
    def is_compound(self) -> bool:
        """True for a range, where a second date is present."""
        return self.modifier in (MOD_RANGE, MOD_SPAN)


def _double_year_tail(year: int) -> str:
    """The second half of a double year, the way RootsMagic writes it.

    RootsMagic writes 1675/6, 1679/80 and 1699/1700: one digit for
    an ordinary year, two for a decade and four for a century.
    """
    following = year + 1
    if following % 100 == 0:
        return str(following)
    if following % 10 == 0:
        return f"{following % 100:02d}"
    return str(following % 10)


def _render(year: int, month: int, day: int, double_year: bool, bc: bool) -> str:
    """One date as RootsMagic writes it: "5 Apr 1891", "Apr 1891", "1891"."""
    if not (year or month or day):
        # Nothing to write. RootsMagic shows no words for a date with
        # no year, no month and no day, and neither should we.
        return ""
    parts: list[str] = []
    if day:
        parts.append(str(day))
        if not month:
            # RootsMagic writes a day whose month it does not have as
            # "13 ??? 1921".
            parts.append("???")
    if month:
        parts.append(MONTH_NAMES[month])
    # A BC year is written as a plain number with "BC" after it; the
    # minus sign is the era, not part of the year.
    if year or not parts:
        parts.append(str(abs(year)))
    text = " ".join(parts)
    if double_year and year:
        text += "/" + _double_year_tail(abs(year))
    if bc:
        # RootsMagic puts BC after the date.
        text += " BC"
    return text


def _render_quarter(year: int, quarter: int, bc: bool) -> str:
    """A quarter date as RootsMagic writes it: "Q1 2014"."""
    text = f"{QUARTER_NAMES[quarter]} {abs(year)}" if quarter else str(abs(year))
    if bc:
        text += " BC"
    return text


def _is_leap_year(year: int) -> bool:
    """True for a year with a 29th of February."""
    year = abs(year)
    return year % 4 == 0 and (year % 100 != 0 or year % 400 == 0)


def _day_in_month(year: int, month: int, day: int) -> int:
    """The day, if that day exists in that month; otherwise 0.

    RootsMagic records a day whose month it does not have ("13 ???
    1921"), and Gramps holds that, so a day without a month is kept.
    A day that does not exist in its month is dropped: a Quaker date
    can name one, and Gramps refuses such a date outright.
    """
    if not day:
        return 0
    if not month:
        return day
    length = _MONTH_LENGTHS[month - 1]
    if month == 2 and _is_leap_year(year):
        length = 29
    return day if day <= length else 0


def _parts(sign: str, year: str, month: str, day: str) -> tuple[int, int, int]:
    """The numbers of one date, with 0 for the parts that are unknown."""
    number = int(year)
    if sign == "-":
        # A BC year: 100 BC is year 100 with the sign flipped.
        number = -number
    month_number = int(month)
    day_number = int(day)
    if not 1 <= month_number <= 12:
        month_number = 0
    if not 1 <= day_number <= 31:
        day_number = 0
    return number, month_number, day_number


def parse_date(text: str, sort_date: int | None = None) -> RmDate:
    """Parse a RootsMagic date.

    Parameters
    ----------
    text
        The RootsMagic ``Date`` column — a code such as
        ``"D.+18910405..+00000000.."``, or the words of a date
        RootsMagic could not read, or ``"."`` for no date at all.
    sort_date
        The RootsMagic ``SortDate`` column — the packed 64-bit value.
        Used only when the ``Date`` column holds no date.

    Returns
    -------
    RmDate
        The parsed date. Never raises: a string this importer cannot
        read comes back as ``MOD_TEXT`` with the original text
        preserved.
    """
    original = (text or "").strip()

    if not original or original == ".":
        return _from_sort_date(sort_date, original)

    kind = original[0].upper()
    if kind == TYPE_TEXT:
        # A literal date: RootsMagic could not make sense of what the
        # researcher typed, so it stored the words as they were.
        return RmDate(modifier=MOD_TEXT, text=original[1:].strip(), prefix=TYPE_TEXT)

    match = _CODE_RE.match(original)
    if not match:
        return RmDate(modifier=MOD_TEXT, text=original, prefix=kind)

    prefix = match.group("kind").upper()
    code = match.group("modifier")
    if code in _DIRECTIONAL:
        modifier, modifier_word = _DIRECTIONAL[code]
        unknown_modifier = False
    else:
        # A modifier this importer does not know. The date is kept
        # and the modifier is dropped, because Gramps has no
        # equivalent for it, so the date says so where the
        # modifier's own word would have stood, and the importer
        # counts it. A code the importer does know is not unknown,
        # even when the modifier it stands for is none at all: "."
        # is an ordinary date.
        modifier, modifier_word = MOD_NONE, f"{UNKNOWN_MODIFIER_MARKER} "
        unknown_modifier = True

    double_year_1 = match.group("sep1") == "/"
    double_year_2 = match.group("sep2") == "/"

    year_1, month_1, day_1 = _parts(
        match.group("sign1"),
        match.group("year1"),
        match.group("month1"),
        match.group("day1"),
    )
    year_2, month_2, day_2 = _parts(
        match.group("sign2"),
        match.group("year2"),
        match.group("month2"),
        match.group("day2"),
    )

    # A slash only means something when there is a year to double.
    double_year_1 = double_year_1 and bool(year_1)
    double_year_2 = double_year_2 and bool(year_2)

    # The qualitative modifier of each date. A qualifier belongs to the
    # date it sits on: the first one's is the qualifier of the date as
    # a whole, the second one's belongs to the second end of a range.
    qualifier_1 = _QUALIFIERS.get(match.group("qual1"), (None, QUAL_NONE, ""))
    qualifier_2 = _QUALIFIERS.get(match.group("qual2"), (None, QUAL_NONE, ""))

    bc_1 = match.group("sign1") == "-"
    bc_2 = match.group("sign2") == "-"

    if prefix == TYPE_QUAKER:
        return _quaker_date(
            prefix,
            code,
            modifier,
            modifier_word,
            year_1,
            month_1,
            day_1,
            double_year_1,
            year_2,
            month_2,
            day_2,
            double_year_2,
            bc_1,
            bc_2,
            qualifier_1,
            qualifier_2,
            unknown_modifier=unknown_modifier,
        )

    if prefix == TYPE_QUARTER:
        return _quarter_date(
            prefix,
            code,
            modifier,
            modifier_word,
            year_1,
            month_1,
            year_2,
            month_2,
            bc_1,
            bc_2,
            qualifier_1,
            qualifier_2,
            unknown_modifier=unknown_modifier,
        )

    qualifier_modifier, quality, qualifier_word = qualifier_1

    # A Gramps date holds one modifier. The directional one wins,
    # because it is the one RootsMagic sorts by; the qualitative one
    # takes the modifier slot only when there is no directional one.
    if modifier == MOD_NONE and qualifier_modifier:
        modifier = qualifier_modifier

    text_out = modifier_word
    text_out += qualifier_word + _render(year_1, month_1, day_1, double_year_1, bc_1)
    if year_2 or month_2 or day_2:
        text_out += _RANGE_SEPARATORS.get(code, " ")
        text_out += qualifier_2[2] + _render(
            year_2, month_2, day_2, double_year_2, bc_2
        )

    return RmDate(
        year=year_1,
        month=month_1,
        day=_day_in_month(year_1, month_1, day_1),
        modifier=modifier,
        quality=quality,
        text=text_out.strip(),
        stop_year=year_2,
        stop_month=month_2,
        stop_day=_day_in_month(year_2, month_2, day_2),
        prefix=prefix,
        double_year=double_year_1,
        stop_double_year=double_year_2,
        stop_qualifier=qualifier_2[2],
        unknown_modifier=unknown_modifier,
    )


def _quaker_to_gregorian(
    year: int, month: int, day: int, double_year: bool
) -> tuple[int, int, int]:
    """The Gregorian date a Quaker date falls on.

    A Quaker year began in March, so the Quaker months run 1 = March
    through 10 = December, and 11 = January and 12 = February belong to
    the following Gregorian year. RootsMagic stores the month that way
    and works the Gregorian equivalent out for its own sort date.

    The Quaker calendar was abandoned in 1752, and from that year on
    RootsMagic stores an ordinary Gregorian month under the "Q" type.

    A double year runs into the next one, and the year RootsMagic sorts
    such a date by is the year after -- the same rule it uses for an
    ordinary double date.
    """
    if year >= QUAKER_LAST_YEAR or not 1 <= month <= 12:
        gregorian_year = year
        gregorian_month = month
    elif month <= 10:
        gregorian_year = year
        gregorian_month = month + 2
    else:
        gregorian_year = year + 1
        gregorian_month = month - 10
    if double_year:
        gregorian_year += 1
    return gregorian_year, gregorian_month, day


def _render_quaker(year: int, month: int, day: int, double_year: bool = False) -> str:
    """A Quaker date as RootsMagic writes it: "12da 5mo 1588"."""
    parts: list[str] = []
    if day:
        parts.append(f"{day}da")
    if month:
        parts.append(f"{month}mo")
    if year or not parts:
        year_text = str(abs(year))
        if double_year:
            year_text += "/" + _double_year_tail(abs(year))
        parts.append(year_text)
    return " ".join(parts)


def _quaker_date(
    prefix,
    code,
    modifier,
    modifier_word,
    year_1,
    month_1,
    day_1,
    double_year_1,
    year_2,
    month_2,
    day_2,
    double_year_2,
    bc_1,
    bc_2,
    qualifier_1,
    qualifier_2,
    *,
    unknown_modifier=False,
) -> RmDate:
    """A Quaker date, read as the Gregorian date it falls on.

    RootsMagic renders it in the Quaker way -- "12da 5mo 1588" -- and
    that is what the text carries. The value Gramps gets is the
    Gregorian date, which is the same date RootsMagic sorts by.
    """
    gregorian_year, gregorian_month, gregorian_day = _quaker_to_gregorian(
        year_1, month_1, day_1, double_year_1
    )
    stop_year, stop_month, stop_day = _quaker_to_gregorian(
        year_2, month_2, day_2, double_year_2
    )

    qualifier_modifier, quality, qualifier_word = qualifier_1
    if modifier == MOD_NONE and qualifier_modifier:
        modifier = qualifier_modifier

    text_out = modifier_word
    text_out += qualifier_word + _render_quaker(year_1, month_1, day_1, double_year_1)
    if year_2 or month_2 or day_2:
        text_out += _RANGE_SEPARATORS.get(code, " ")
        text_out += qualifier_2[2] + _render_quaker(
            year_2, month_2, day_2, double_year_2
        )

    return RmDate(
        year=gregorian_year,
        month=gregorian_month,
        day=_day_in_month(gregorian_year, gregorian_month, gregorian_day),
        modifier=modifier,
        quality=quality,
        text=text_out.strip(),
        stop_year=stop_year,
        stop_month=stop_month,
        stop_day=_day_in_month(stop_year, stop_month, stop_day),
        prefix=prefix,
        stop_qualifier=qualifier_2[2],
        unknown_modifier=unknown_modifier,
    )


def _quarter_date(
    prefix,
    code,
    modifier,
    modifier_word,
    year_1,
    month_1,
    year_2,
    month_2,
    bc_1,
    bc_2,
    qualifier_1,
    qualifier_2,
    *,
    unknown_modifier=False,
) -> RmDate:
    """A quarter date.

    The month field of a quarter date holds the quarter, not a month,
    so no month is invented for it: the year comes across and the
    quarter stays in the text.
    """
    quarter = month_1 if 1 <= month_1 <= 4 else 0
    stop_quarter = month_2 if 1 <= month_2 <= 4 else 0

    qualifier_modifier, quality, qualifier_word = qualifier_1
    if modifier == MOD_NONE and qualifier_modifier:
        modifier = qualifier_modifier

    text_out = modifier_word
    text_out += qualifier_word + _render_quarter(year_1, quarter, bc_1)
    if year_2 or stop_quarter:
        text_out += _RANGE_SEPARATORS.get(code, " ")
        text_out += qualifier_2[2] + _render_quarter(year_2, stop_quarter, bc_2)

    return RmDate(
        year=year_1,
        month=0,
        day=0,
        modifier=modifier,
        quality=quality,
        text=text_out.strip(),
        stop_year=year_2,
        stop_month=0,
        stop_day=0,
        prefix=prefix,
        quarter=quarter,
        stop_qualifier=qualifier_2[2],
        unknown_modifier=unknown_modifier,
    )


def _from_sort_date(sort_date: int | None, original: str) -> RmDate:
    """Build a date from the ``SortDate`` value alone.

    ``SortDate`` is a packed 64-bit integer, not a number: the year
    starts at bit 49, the month at bit 45, the day at bit 39, the
    second date's day, month and year follow, and the modifier code is
    in the lowest ten bits.

    A field RootsMagic left empty reads back as ten thousand years
    before the present, so an empty field is taken as no year rather
    than as a year that far back.
    """
    if not sort_date or sort_date == NO_SORT_DATE:
        # No date at all. RootsMagic writes a single dot for that.
        return RmDate(text=original if original != "." else "")

    year_bits = (sort_date >> 49) & 0xFFFF
    year = year_bits - 10000
    month = (sort_date >> 45) & 0xF
    day = (sort_date >> 39) & 0x3F
    stop_year_bits = (sort_date >> 20) & 0x3FFF
    stop_year = stop_year_bits - 10000
    stop_month = (sort_date >> 16) & 0xF
    stop_day = (sort_date >> 10) & 0x3F
    flag = sort_date & 0x3FF

    # RootsMagic writes 15 in the month and 63 in the day of a date
    # that carries a modifier: the month and day are then unknown.
    if month == 15:
        month = 0
    if day == 63:
        day = 0
    if stop_month == 15:
        stop_month = 0
    if stop_day == 63:
        stop_day = 0

    # A year field RootsMagic did not fill in reads back as ten
    # thousand years before the present: the bits are empty and the
    # offset is 10000. An empty field means no year, and a year
    # RootsMagic wrote is never that far back.
    if stop_year_bits == 0:
        # No second date at all, so the range has no end.
        stop_year = 0
    elif stop_year == NO_YEAR:
        stop_year = 0
    if year_bits == 0:
        year = 0
    elif year == NO_YEAR:
        # RootsMagic writes 6383 in the year of a date it knows the
        # month and the day of but not the year of.
        year = 0

    if flag in _SORT_DATE_MODIFIERS:
        modifier, word = _SORT_DATE_MODIFIERS[flag]
        unknown_modifier = False
    else:
        # A modifier this importer does not know. The date is kept and
        # the modifier is dropped, because Gramps has no equivalent for
        # it, so the date says so where the modifier's own word would
        # have stood, and the importer counts it. A modifier the
        # importer does know is not unknown, even when the modifier it
        # stands for is none at all: 12 is an ordinary date.
        modifier, word = MOD_NONE, f"{UNKNOWN_MODIFIER_MARKER} "
        unknown_modifier = True

    if not year and not month and not day:
        # No date in the SortDate either. RootsMagic's "." is its "no
        # date" marker rather than a date, so it does not come across
        # as one.
        return RmDate(text=original if original != "." else "")

    text_out = word + _render(year, month, day, False, year < 0)
    return RmDate(
        year=year,
        month=month,
        day=day,
        modifier=modifier,
        quality=QUAL_NONE,
        text=text_out.strip(),
        stop_year=stop_year,
        stop_month=stop_month,
        stop_day=stop_day,
        unknown_modifier=unknown_modifier,
    )


#: ``SortDate``'s modifier code → (modifier, the word RootsMagic shows).
_SORT_DATE_MODIFIERS: dict[int, tuple[str, str]] = {
    0: (MOD_BEFORE, "bef "),
    3: (MOD_BEFORE, "by "),
    6: (MOD_TO, "to "),
    9: (MOD_TO, "until "),
    12: (MOD_NONE, ""),
    15: (MOD_RANGE, "bet "),
    18: (MOD_SPAN, "from "),
    21: (MOD_SPAN, ""),
    24: (MOD_OR, ""),
    27: (MOD_FROM, "from "),
    30: (MOD_FROM, "since "),
    31: (MOD_AFTER, "aft "),
}
