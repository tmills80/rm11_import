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

"""RootsMagic's detail fields.

RootsMagic keeps a *citation's* own details — the page it was taken
from, the date a web page was accessed, the URL — in a BLOB on the
citation row, and a *source's* own details — the author, the
publisher, the date of publication — in a BLOB of the same shape on
the source row. The BLOB is an XML fragment:

.. code-block:: xml

    <?xml version="1.0" encoding="UTF-8"?>
    <Root><Fields>
      <Field><Name>Page</Name><Value>p. 295</Value></Field>
      <Field><Name>AccessDate</Name><Value>12 Feb 2012</Value></Field>
    </Fields></Root>

The names are the source template's own field names, so they are
whatever that template defines: the built-in templates call the page
field "Page", the free-form source calls it "Page Number", and a
Find-a-Grave template has a dozen fields and no page at all. The
values are the researcher's own words.

This is a fact about the RootsMagic file format, so it lives here
rather than in the reader or in the builders — the same reason
:mod:`rmimport.rmdate` holds the date codes.
"""

from __future__ import annotations

import xml.etree.ElementTree as ElementTree
from dataclasses import dataclass


class FieldsError(Exception):
    """The detail blob is not the XML RootsMagic writes.

    Raised rather than swallowed, because a blob this importer cannot
    read is content the researcher wrote, and the import has to say so
    rather than carry on as if the source or citation had no details.
    """

    def __init__(self, message: str, text: str = "") -> None:
        super().__init__(message)
        #: Whatever text could be recovered from the blob. Kept so the
        #: content can still be carried into the source's or the
        #: citation's note even though it could not be read as fields.
        self.text = text


@dataclass(frozen=True)
class DetailField:
    """One field of a RootsMagic source's or citation's details."""

    #: The template's field name — "Page", "AccessDate", "URL"…
    name: str = ""
    #: The researcher's own value for it.
    value: str = ""


#: The detail-field names that hold a citation's page.
#:
#: "Page" is what the built-in source templates call it. The
#: free-form source calls it "Page Number". Matched case-insensitively
#: because a template's field names are the researcher's to write.
PAGE_FIELD_NAMES = frozenset({"page", "page number"})


def fields_text(blob: bytes | str | None) -> str:
    """The detail blob as text.

    Parameters
    ----------
    blob
        The raw BLOB, or ``None``.

    Returns
    -------
    str
        The blob decoded as UTF-8, or an empty string when there is
        nothing there or the bytes are not text at all.
    """
    if blob is None:
        return ""
    data = blob.encode("utf-8") if isinstance(blob, str) else bytes(blob)
    if not data.strip():
        return ""
    try:
        return data.decode("utf-8")
    except UnicodeDecodeError:
        return ""


def parse_fields(blob: bytes | str | None) -> tuple[DetailField, ...]:
    """Read a source's or citation's detail fields out of its ``Fields`` blob.

    Parameters
    ----------
    blob
        The raw BLOB from ``SourceTable.Fields`` or
        ``CitationTable.Fields``.

    Returns
    -------
    tuple[DetailField, ...]
        The fields, in the order RootsMagic stores them. An empty
        tuple when the blob holds nothing.

    Raises
    ------
    FieldsError
        When the blob is not the XML RootsMagic writes. The error
        carries whatever text could be recovered from it, so the
        content is not lost with the parse.
    """
    if blob is None:
        return ()
    data = blob.encode("utf-8") if isinstance(blob, str) else bytes(blob)
    if not data.strip():
        return ()
    try:
        data.decode("utf-8")
    except UnicodeDecodeError as exc:
        raise FieldsError(f"detail fields are not UTF-8 text: {exc}", "") from exc

    try:
        root = ElementTree.fromstring(data)
    except ElementTree.ParseError as exc:
        raise FieldsError(
            f"detail fields are not the XML RootsMagic writes: {exc}",
            data.decode("utf-8", "replace"),
        ) from exc

    return tuple(
        DetailField(
            name=_child_text(field, "Name"),
            value=_child_text(field, "Value"),
        )
        for field in root.iter("Field")
    )


def page_from(details: tuple[DetailField, ...]) -> str:
    """The page a citation's details point at.

    Parameters
    ----------
    details
        The citation's detail fields.

    Returns
    -------
    str
        The value of the page field, or an empty string when the
        citation has no page field — a Find-a-Grave citation, say,
        has a dozen fields and none of them is a page.
    """
    for detail in details:
        if detail.name.strip().casefold() in PAGE_FIELD_NAMES:
            value = detail.value.strip()
            if value:
                return value
    return ""


def _child_text(element, tag: str) -> str:
    """The text of a child element, or an empty string."""
    child = element.find(tag)
    if child is None:
        return ""
    return "".join(child.itertext()).strip()


__all__ = [
    "PAGE_FIELD_NAMES",
    "DetailField",
    "FieldsError",
    "fields_text",
    "page_from",
    "parse_fields",
]
