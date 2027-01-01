# SPDX-License-Identifier: AGPL-3.0-or-later
"""The engines switched off in ``container/core-config/settings.yml``.

Live tests skip them. Run as a script it prints the names, comma-separated, for
``postman/run.sh``.
"""

import pathlib

import yaml

SETTINGS = pathlib.Path(__file__).resolve().parents[1] / "container" / "core-config" / "settings.yml"


def switched_off(settings: pathlib.Path = SETTINGS) -> set[str]:
    engines = yaml.safe_load(settings.read_text(encoding="utf-8")).get("engines") or []
    return {e["name"] for e in engines if e.get("inactive") or e.get("disabled")}


if __name__ == "__main__":
    print(",".join(sorted(switched_off())))
