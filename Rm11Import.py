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

"Import a RootsMagic 11 tree into Gramps."

# -------------------------------------------------------------------------
#
# Standard Python Modules
#
# -------------------------------------------------------------------------
import logging
import os
import sys

# -------------------------------------------------------------------------
#
# Gramps modules
#
# -------------------------------------------------------------------------
from gramps.gen.const import GRAMPS_LOCALE as glocale

try:
    _trans = glocale.get_addon_translator(__file__)
except ValueError:
    _trans = glocale.translation
_ = _trans.gettext

# Gramps puts the addon's own directory on the path when it loads the
# plugin, but doing it here as well means the addon also works when it
# is imported directly — by the test suite, or by a script.
_ADDON_DIR = os.path.dirname(os.path.abspath(__file__))
if _ADDON_DIR not in sys.path:
    sys.path.insert(0, _ADDON_DIR)

from rmread import SchemaError

from rmimport.importer import Rm11Importer
from rmimport.reader import read_tree

# -------------------------------------------------------------------------
#
# Set up logging
#
# -------------------------------------------------------------------------
LOG = logging.getLogger(".Rm11Import")


def importData(db, filename, user):
    """Import a RootsMagic database into the open Gramps tree.

    Parameters
    ----------
    db
        The Gramps database to import into.
    filename
        The path of the RootsMagic ``.rmtree`` file.
    user
        The Gramps ``User`` — used for progress and for reporting
        errors.

    Returns
    -------
    An object with an ``info_text()`` method, which Gramps shows in its
    import statistics dialog, or ``None`` if the import did not run.
    """
    if db.readonly:
        user.notify_error(
            _("The family tree is read-only"),
            _("The RootsMagic tree cannot be imported into a read-only tree."),
        )
        return None

    LOG.info("Importing RootsMagic tree %s", filename)

    try:
        tree = read_tree(filename)
    except FileNotFoundError:
        user.notify_error(
            _("File not found"), _("%s could not be found.") % filename
        )
        return None
    except SchemaError as err:
        user.notify_error(
            _("Not a RootsMagic file"),
            _("%s is not a RootsMagic database.") % filename + "\n" + str(err),
        )
        return None
    except Exception as err:  # noqa: BLE001 - the GUI must not see a traceback
        LOG.exception("failed to read %s", filename)
        user.notify_error(
            _("Could not read the RootsMagic file"), str(err)
        )
        return None

    if not tree.people:
        user.notify_error(
            _("Nothing to import"),
            _("%s holds no people.") % filename,
        )
        return None

    importer = Rm11Importer(db, tree, user)
    try:
        return importer.run()
    except Exception as err:  # noqa: BLE001 - the GUI must not see a traceback
        LOG.exception("failed to import %s", filename)
        user.notify_error(_("The RootsMagic import failed"), str(err))
        return None
