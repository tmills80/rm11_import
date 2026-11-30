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

"""Build the addon package and the listing the addon server serves.

Gramps' addon manager works like this:

* the user adds a *project* — a base URL — to the addons project
  settings;
* Gramps fetches ``<url>/listings/addons-<lang>.json``, a list of
  addons;
* to install one, it fetches ``<url>/download/<file>`` and unpacks it
  into the user plugin directory.

So an addon server is three things: a JSON listing, a directory of
downloads, and a base URL that reaches both. This script builds the
first two from the addon source, and the README says what the third
is.

The listing is generated from the ``.gpr.py`` rather than written by
hand, so the version in the listing cannot drift away from the version
the addon actually declares. A version that disagrees with the addon
makes Gramps offer an "Update" that installs the same thing.

Usage::

    python scripts/make_addon_package.py

"""

from __future__ import annotations

import ast
import json
import zipfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parent

#: The directory GitHub Pages serves. Its layout is the server's
#: layout: ``listings/`` and ``download/`` under the site root.
SITE = REPO / "docs"

#: The addon as it is installed: the entry points and the two
#: packages. The tests and the build scripts do not belong in an
#: installed addon.
RUNTIME_FILES = ("Rm11Import.py", "Rm11Import.gpr.py")
RUNTIME_PACKAGES = ("rmimport", "rmread")

#: The name of the built package and of the listing it is listed in.
PACKAGE_NAME = "Rm11Import.addon.zip"
LISTING_NAME = "addons-en.json"

#: A fixed timestamp for every entry, so that rebuilding an unchanged
#: addon produces an identical file and git sees no change.
FIXED_TIMESTAMP = (2026, 1, 1, 0, 0, 0)

#: Gramps' status codes, from ``gramps.gen.plug._pluginreg``.
STATUS_CODES = {"UNSTABLE": 0, "EXPERIMENTAL": 1, "BETA": 2, "STABLE": 3}


def read_registration(gpr_path: Path) -> dict:
    """The arguments the ``.gpr.py`` passes to ``register()``.

    The file is read rather than executed: executing it would call
    Gramps' real ``register`` and put the plugin in the registry of
    whatever process ran this.
    """
    tree = ast.parse(gpr_path.read_text(encoding="utf-8"))
    for node in ast.walk(tree):
        if not isinstance(node, ast.Call):
            continue
        if getattr(node.func, "id", None) != "register":
            continue
        values = {}
        for keyword in node.keywords:
            if keyword.arg is None:
                continue
            values[keyword.arg] = _literal(keyword.value)
        return values
    raise ValueError(f"no register() call in {gpr_path}")


def _literal(node):
    """The value of an expression, as far as it can be read statically.

    ``_("some text")`` is the gettext call the registration uses for
    the name and description, so a call to it counts as a literal
    string.
    """
    if isinstance(node, ast.Call) and getattr(node.func, "id", None) == "_":
        return _literal(node.args[0])
    if isinstance(node, ast.Name) and node.id in STATUS_CODES:
        return STATUS_CODES[node.id]
    try:
        return ast.literal_eval(node)
    except ValueError:
        return None


def runtime_files() -> list[Path]:
    """Every file that belongs in the installed addon."""
    files = [REPO / name for name in RUNTIME_FILES]
    for package in RUNTIME_PACKAGES:
        for path in sorted((REPO / package).rglob("*")):
            if path.is_dir():
                continue
            if "__pycache__" in path.parts or path.suffix in (".pyc", ".pyo"):
                continue
            files.append(path)
    return files


def build_package(target: Path) -> Path:
    """Write the addon's zip, and return its path.

    Gramps unpacks the archive straight into the user plugin directory,
    so the addon has to be inside a directory named after it: the
    archive holds ``Rm11Import/Rm11Import.gpr.py`` and the rest, and
    lands as ``<user plugins>/Rm11Import/``.

    The archive also has to list its directories. Gramps' own zip
    extractor walks the entries and creates each directory it finds with
    ``os.mkdir``, which creates no parents — so a zip without directory
    entries leaves the extractor trying to write a file into a
    directory that was never made, and the install is skipped.
    """
    target.parent.mkdir(parents=True, exist_ok=True)
    files = runtime_files()
    directories = sorted(
        {str(path.parent.relative_to(REPO)) for path in files},
        key=lambda name: (name.count("/"), name),
    )
    with zipfile.ZipFile(target, "w", zipfile.ZIP_DEFLATED) as archive:
        for name in directories:
            arcname = str(Path("Rm11Import") / name).replace("\\", "/")
            info = zipfile.ZipInfo(arcname + "/")
            info.date_time = FIXED_TIMESTAMP
            info.compress_type = zipfile.ZIP_DEFLATED
            info.external_attr = (0o755 << 16) | 0x10
            archive.writestr(info, b"")
        for path in files:
            arcname = str(Path("Rm11Import") / path.relative_to(REPO)).replace(
                "\\", "/"
            )
            info = zipfile.ZipInfo(arcname)
            info.date_time = FIXED_TIMESTAMP
            info.compress_type = zipfile.ZIP_DEFLATED
            # A fixed permission, so the archive does not depend on the
            # machine that built it.
            info.external_attr = 0o644 << 16
            archive.writestr(info, path.read_bytes())
    return target


def build_listing(target: Path, registration: dict) -> Path:
    """Write the listing the addon manager reads.

    The keys are Gramps' own: ``n`` name, ``i`` plugin id, ``t`` type
    (3 is an importer), ``d`` description, ``v`` version, ``g`` the
    Gramps version it targets, ``s`` status (3 is stable), ``z`` the
    file to download, ``h`` where to read about it.
    """
    entry = {
        "n": registration.get("name"),
        "i": registration.get("id"),
        "t": 3,
        "d": registration.get("description"),
        "v": registration.get("version"),
        "g": registration.get("gramps_target_version"),
        "s": registration.get("status", 3),
        "z": PACKAGE_NAME,
        "h": "https://github.com/tmills80/rm11_import",
    }
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(
        json.dumps([entry], indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
    )
    return target


def main() -> int:
    registration = read_registration(REPO / "Rm11Import.gpr.py")
    missing = [key for key in ("id", "name", "version") if not registration.get(key)]
    if missing:
        print(f"the registration is missing: {', '.join(missing)}")
        return 1

    package = build_package(SITE / "download" / PACKAGE_NAME)
    listing = build_listing(SITE / "listings" / LISTING_NAME, registration)

    print(f"package: {package.relative_to(REPO)} ({package.stat().st_size} bytes)")
    print(f"listing: {listing.relative_to(REPO)}")
    print()
    print(listing.read_text(encoding="utf-8"))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
