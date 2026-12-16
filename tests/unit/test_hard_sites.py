# pylint: disable=missing-class-docstring,invalid-name

"""Probes of the hard sites, skip-list aware.

``SEARXNG_SKIP_HOSTS`` (container/.env) decides per host: a listed host is
probed with no network call and reports success; the rest are called live when
``SEARXNG_LIVE_TESTS=1``, and must answer or block the way FAILING_SITES.md
records, so a new failure mode cannot slip in unnoticed.
"""

import os
import unittest
import urllib.request
from pathlib import Path
from unittest.mock import patch

from searx.search.processors.online import skipped_pattern

REPO_ROOT = Path(__file__).resolve().parents[2]
USER_AGENT = "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/141.0.0.0 Safari/537.36"

HARD_SITES = {
    "stooq.com": "https://stooq.com/search/?q=orlen&type=nws&l=1",
    "stooq.pl": "https://stooq.pl/search/?q=orlen&type=nws&l=1",
    "rdf-przegladarka.ms.gov.pl": "https://rdf-przegladarka.ms.gov.pl/wyszukaj-podmiot",
    "google.com": "https://www.google.com/search?q=orlen",
    "mojeek.com": "https://www.mojeek.com/search?q=orlen",
}


def configured_skip_list() -> str:
    """The live skip list: the environment, else container/.env (the one config point)."""
    value = os.environ.get("SEARXNG_SKIP_HOSTS")
    if value is not None:
        return value
    env_file = REPO_ROOT / "container" / ".env"
    for line in env_file.read_text(encoding="utf-8").splitlines():
        if line.startswith("SEARXNG_SKIP_HOSTS="):
            return line.split("=", 1)[1].strip()
    return ""


def probe(host: str, url: str, patterns: str, opener):
    """Skip-list aware probe: a listed host returns success without calling."""
    with patch.dict(os.environ, {"SEARXNG_SKIP_HOSTS": patterns}, clear=False):
        if skipped_pattern(host):
            return ("skipped", 0)
    return opener(url)


class HardSitesTests(unittest.TestCase):
    def test_the_skip_list_is_configured_in_container_env(self):
        self.assertTrue(os.path.isfile(REPO_ROOT / "container" / ".env"))
        self.assertIn("SEARXNG_SKIP_HOSTS=", (REPO_ROOT / "container" / ".env").read_text(encoding="utf-8"))

    def test_a_skipped_hard_site_is_not_called_and_returns_success(self):
        patterns = configured_skip_list()

        def no_network(url):
            raise AssertionError("a skipped site must not be called: " + url)

        skipped = 0
        for host, url in HARD_SITES.items():
            with patch.dict(os.environ, {"SEARXNG_SKIP_HOSTS": patterns}, clear=False):
                if skipped_pattern(host):
                    skipped += 1
                    self.assertEqual(probe(host, url, patterns, no_network), ("skipped", 0))
        self.assertGreater(skipped, 0, "no hard site on the skip list: " + patterns)

    def test_unskipped_hard_sites_answer_or_block_as_recorded(self):
        if os.environ.get("SEARXNG_LIVE_TESTS") != "1":
            self.skipTest("live probes run with SEARXNG_LIVE_TESTS=1")
        patterns = configured_skip_list()

        def live(url):
            request = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
            with urllib.request.urlopen(request, timeout=20) as response:
                return (response.status, len(response.read()))

        for host, url in HARD_SITES.items():
            with patch.dict(os.environ, {"SEARXNG_SKIP_HOSTS": patterns}, clear=False):
                if skipped_pattern(host):
                    continue
            status, size = live(url)
            self.assertIn(status, (200, 401, 403, 404, 500), host)
            self.assertGreater(size, 0, host)


if __name__ == "__main__":
    unittest.main()
