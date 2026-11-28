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

"""Gramps plugin registration for the RootsMagic 11 importer."""

# Gramps executes this file with a prepared environment that already
# carries ``register``, the plugin type constants and a gettext
# function as ``_``. This addon has to use *those* names rather than
# importing its own: when the addon manager inspects a downloaded
# archive it replaces ``register`` with a recorder, and an imported
# one would shadow it — the addon would then look as if it had
# registered nothing, and would not be installed.
#
# The environment has no ``__file__``, so the addon's own translator
# cannot be looked up from here — the plugin's name and description are
# translated with the core catalogue, which is what the rest of Gramps
# does at this point.
register(
    IMPORT,
    id="im_rm11",
    name=_("RootsMagic 11"),
    description=_(
        "Import a RootsMagic 11 tree into the open family tree. "
        "Reads the RootsMagic database directly, so people, families, "
        "events, places, sources, citations, notes, media and "
        "repositories all come across."
    ),
    version="1.0.0",
    gramps_target_version="6.0",
    status=STABLE,
    fname="Rm11Import.py",
    import_function="importData",
    extension="rmtree",
    authors=["tmills80"],
)
