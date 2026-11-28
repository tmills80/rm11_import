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

"""The ``gi.repository`` names Gramps' gen layer needs, and no more."""

import os


def _home() -> str:
    return os.path.expanduser("~")


def _app_data() -> str:
    return os.environ.get("APPDATA") or os.path.join(_home(), "AppData", "Roaming")


def _local_app_data() -> str:
    return os.environ.get("LOCALAPPDATA") or os.path.join(_home(), "AppData", "Local")


class _UserDirectory:
    """The subset of ``GLib.UserDirectory`` Gramps asks for."""

    DIRECTORY_PICTURES = 0
    DIRECTORY_DOCUMENTS = 1
    DIRECTORY_DOWNLOAD = 2


class _GLib:
    """The subset of ``GLib`` Gramps' gen layer asks for."""

    UserDirectory = _UserDirectory

    @staticmethod
    def get_user_data_dir() -> str:
        return _local_app_data()

    @staticmethod
    def get_user_config_dir() -> str:
        return _app_data()

    @staticmethod
    def get_user_cache_dir() -> str:
        return _local_app_data()

    @staticmethod
    def get_user_special_dir(directory: int) -> str:
        names = {
            _UserDirectory.DIRECTORY_PICTURES: "Pictures",
            _UserDirectory.DIRECTORY_DOCUMENTS: "Documents",
            _UserDirectory.DIRECTORY_DOWNLOAD: "Downloads",
        }
        return os.path.join(_home(), names.get(directory, "Pictures"))


GLib = _GLib()
