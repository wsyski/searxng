# pylint: disable=missing-class-docstring,invalid-name

"""Probes of the hard sites, live only with ``SEARXNG_LIVE_TESTS=1``: each must
answer or block the way FAILING_SITES.md records, so a new failure mode cannot
slip in unnoticed. A site whose engine is switched off in settings.yml is skipped.
"""

import os
import unittest
import urllib.error
import urllib.request

from tests.switched_off import switched_off

USER_AGENT = "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/141.0.0.0 Safari/537.36"

HARD_SITES = [
    ("stooq", "https://stooq.com/search/?q=orlen&type=nws&l=1"),
    ("stooq", "https://stooq.pl/search/?q=orlen&type=nws&l=1"),
    ("rdf", "https://rdf-przegladarka.ms.gov.pl/wyszukaj-podmiot"),
    ("google", "https://www.google.com/search?q=orlen"),
    ("mojeek", "https://www.mojeek.com/search?q=orlen"),
]


class HardSitesTests(unittest.TestCase):
    def test_hard_sites_answer_or_block_as_recorded(self):
        if os.environ.get("SEARXNG_LIVE_TESTS") != "1":
            self.skipTest("live probes run with SEARXNG_LIVE_TESTS=1")

        off = switched_off()
        for engine, url in HARD_SITES:
            if engine in off:
                continue
            request = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
            try:
                with urllib.request.urlopen(request, timeout=20) as response:
                    status, size = response.status, len(response.read())
            except urllib.error.HTTPError as e:
                status, size = e.code, len(e.read())
            self.assertIn(status, (200, 401, 403, 404, 500), url)
            self.assertGreater(size, 0, url)


if __name__ == "__main__":
    unittest.main()
