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

"""The addon package and the listing the addon server serves.

Gramps' addon manager downloads a zip and unpacks it into the user
plugin directory, but only after it has read the archive and checked
that the addon's ``.gpr.py`` registers something for the running
version of Gramps. It reads the archive by executing the ``.gpr.py``
in an environment where ``register`` has been replaced by a recorder —
so an addon that imports its own ``register`` looks like it registered
nothing, and is quietly not installed.

These tests check that contract without touching the network.
"""

from __future__ import annotations

import importlib.util
import json
import tempfile
import unittest
import zipfile
from io import BytesIO
from pathlib import Path

from gramps.gen.const import VERSION_TUPLE
from gramps.gen.plug._pluginreg import make_environment
from gramps.gen.plug.utils import FakeRegistrar

from . import ADDON_DIR

REPO = Path(ADDON_DIR)


def _load_packager():
    """The packaging script, which lives outside the package."""
    path = REPO / "scripts" / "make_addon_package.py"
    spec = importlib.util.spec_from_file_location("make_addon_package", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


class TestPackage(unittest.TestCase):
    """The zip the addon server hands out."""

    @classmethod
    def setUpClass(cls):
        cls.packager = _load_packager()
        cls._dir = tempfile.TemporaryDirectory(prefix="rm11_import_pkg_")
        cls.work = Path(cls._dir.name)
        cls.package = cls.packager.build_package(cls.work / "Rm11Import.addon.zip")

    @classmethod
    def tearDownClass(cls):
        cls._dir.cleanup()

    def test_everything_is_inside_one_directory(self):
        # Gramps unpacks the archive straight into the user plugin
        # directory, so the addon has to be inside a directory of its
        # own or it lands loose in the plugin directory.
        with zipfile.ZipFile(self.package) as archive:
            names = archive.namelist()
        self.assertTrue(names)
        self.assertEqual({name.split("/")[0] for name in names}, {"Rm11Import"})

    def test_it_carries_the_runtime_files(self):
        with zipfile.ZipFile(self.package) as archive:
            names = set(archive.namelist())
        for wanted in (
            "Rm11Import/Rm11Import.gpr.py",
            "Rm11Import/Rm11Import.py",
            "Rm11Import/rmimport/__init__.py",
            "Rm11Import/rmimport/importer.py",
            "Rm11Import/rmread/__init__.py",
            "Rm11Import/rmread/db.py",
        ):
            self.assertIn(wanted, names)

    def test_it_carries_no_tests_or_byte_code(self):
        with zipfile.ZipFile(self.package) as archive:
            names = archive.namelist()
        for name in names:
            self.assertNotIn("__pycache__", name)
            self.assertFalse(name.endswith(".pyc"))
            self.assertFalse(name.startswith("Rm11Import/tests/"))

    def test_it_lists_its_directories(self):
        # Gramps' zip extractor creates each directory it finds in the
        # archive with os.mkdir, which creates no parents. An archive
        # that does not list its directories leaves the extractor
        # writing files into directories that were never made.
        with zipfile.ZipFile(self.package) as archive:
            names = archive.namelist()
        listed = {name for name in names if name.endswith("/")}
        for name in names:
            if name.endswith("/"):
                continue
            parent = name.rsplit("/", 1)[0]
            self.assertIn(parent + "/", listed)

    def test_gramps_can_unpack_it(self):
        """The extraction Gramps itself does when it installs an addon."""
        from gramps.gen.plug.utils import Zipfile

        target = self.work / "unpacked"
        target.mkdir()
        with open(self.package, "rb") as handle:
            archive = Zipfile(BytesIO(handle.read()))
        try:
            archive.extractall(str(target))
        finally:
            archive.close()

        installed = target / "Rm11Import"
        self.assertTrue((installed / "Rm11Import.gpr.py").is_file())
        self.assertTrue((installed / "Rm11Import.py").is_file())
        self.assertTrue((installed / "rmimport" / "importer.py").is_file())
        self.assertTrue((installed / "rmread" / "db.py").is_file())

    def test_gramps_finds_the_addon_in_the_archive(self):
        """The check Gramps itself makes before installing anything.

        This is the one that catches an addon whose ``.gpr.py``
        imports its own ``register``: the recorder Gramps installs is
        shadowed, nothing is recorded, and the addon is not installed.
        """
        with zipfile.ZipFile(self.package) as archive:
            gpr_files = [n for n in archive.namelist() if n.endswith(".gpr.py")]
            self.assertEqual(len(gpr_files), 1)
            contents = archive.read(gpr_files[0]).decode("utf-8")

        registrar = FakeRegistrar()
        env = make_environment(
            register=registrar.register,
            newplugin=registrar.newplugin,
            _=lambda text: text,
        )
        exec(compile(contents, gpr_files[0], "exec"), env)

        self.assertTrue(registrar.results, "the archive registered nothing")
        registration = registrar.results[0]
        self.assertEqual(registration.get("id"), "im_rm11")
        self.assertEqual(registration.get("extension"), "rmtree")
        self.assertEqual(
            registration.get("gramps_target_version"),
            "%d.%d" % VERSION_TUPLE[0:2],
            "the archive is not for the running version of Gramps",
        )


class TestListing(unittest.TestCase):
    """The JSON the addon manager reads."""

    @classmethod
    def setUpClass(cls):
        cls.packager = _load_packager()
        cls._dir = tempfile.TemporaryDirectory(prefix="rm11_import_listing_")
        cls.work = Path(cls._dir.name)
        cls.registration = cls.packager.read_registration(REPO / "Rm11Import.gpr.py")
        cls.listing = cls.packager.build_listing(
            cls.work / "addons-en.json", cls.registration
        )
        cls.entries = json.loads(cls.listing.read_text(encoding="utf-8"))

    @classmethod
    def tearDownClass(cls):
        cls._dir.cleanup()

    def test_it_is_a_list_of_addons(self):
        self.assertIsInstance(self.entries, list)
        self.assertEqual(len(self.entries), 1)

    def test_the_entry_has_the_keys_gramps_reads(self):
        entry = self.entries[0]
        for key in ("n", "i", "t", "d", "v", "g", "s", "z"):
            self.assertIn(key, entry)
            self.assertTrue(entry[key])

    def test_it_is_an_importer(self):
        # 3 is Gramps' IMPORT type.
        self.assertEqual(self.entries[0]["t"], 3)

    def test_the_version_is_the_version_the_addon_declares(self):
        # A version that disagrees makes Gramps offer an update that
        # installs the same thing.
        self.assertEqual(self.entries[0]["v"], self.registration["version"])

    def test_the_id_is_the_id_the_addon_registers(self):
        # Gramps matches the listing's id against the installed
        # plugin's, so that it can tell an update from a fresh
        # install.
        self.assertEqual(self.entries[0]["i"], self.registration["id"])

    def test_the_download_file_exists(self):
        package = self.work / "download" / self.entries[0]["z"]
        self.packager.build_package(package)
        self.assertTrue(package.is_file())


if __name__ == "__main__":
    unittest.main()
