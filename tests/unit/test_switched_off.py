# SPDX-License-Identifier: AGPL-3.0-or-later
# pylint: disable=missing-module-docstring,missing-class-docstring,missing-function-docstring,invalid-name

import pathlib
import tempfile

from tests import SearxTestCase
from tests.switched_off import switched_off


class SwitchedOffTests(SearxTestCase):
    def test_inactive_and_disabled_engines_are_off_and_the_rest_are_on(self):
        with tempfile.TemporaryDirectory() as folder:
            settings = pathlib.Path(folder) / "settings.yml"
            settings.write_text(
                "engines:\n"
                "  - {name: gone, inactive: true}\n"
                "  - {name: quiet, disabled: true}\n"
                "  - {name: on, disabled: false}\n"
                "  - {name: plain}\n",
                encoding="utf-8",
            )
            self.assertEqual(switched_off(settings), {"gone", "quiet"})

    def test_a_file_without_engines_switches_nothing_off(self):
        with tempfile.TemporaryDirectory() as folder:
            settings = pathlib.Path(folder) / "settings.yml"
            settings.write_text("use_default_settings: true\n", encoding="utf-8")
            self.assertEqual(switched_off(settings), set())
