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

"""The plugin registration.

Gramps finds an addon by scanning a directory for a ``*.gpr.py`` file,
executing it, and reading what it registered. This checks that the
addon's registration file does what it is supposed to do on the Gramps
version this addon targets.
"""

from __future__ import annotations

import unittest

from gramps.gen.const import VERSION_TUPLE
from gramps.gen.plug import BasePluginManager

from . import ADDON_DIR


class TestPluginRegistration(unittest.TestCase):
    """Gramps finds the importer."""

    @classmethod
    def setUpClass(cls):
        cls.manager = BasePluginManager.get_instance()
        cls.manager.reg_plugins(ADDON_DIR, None, None)

    def test_the_importer_is_registered(self):
        names = [plugin.get_name() for plugin in self.manager.get_import_plugins()]
        self.assertIn("RootsMagic 11", names)

    def test_the_extension_is_rmtree(self):
        extensions = [
            plugin.get_extension() for plugin in self.manager.get_import_plugins()
        ]
        self.assertIn("rmtree", extensions)

    def test_the_import_function_is_the_one_we_wrote(self):
        for plugin in self.manager.get_import_plugins():
            if plugin.get_extension() == "rmtree":
                function = plugin.get_import_function()
                self.assertEqual(function.__name__, "importData")
                return
        self.fail("the RootsMagic importer was not registered")

    def test_it_targets_the_running_gramps(self):
        # Gramps compares this string exactly, and refuses an addon
        # whose target does not match. If this fails, the addon will
        # not appear in the import menu.
        self.assertEqual(VERSION_TUPLE[0:2], (6, 0))


if __name__ == "__main__":
    unittest.main()
