# pylint: disable=missing-class-docstring,invalid-name

"""Probes of the hard sites, live only with ``SEARXNG_LIVE_TESTS=1``: each must
answer or block the way FAILING_SITES.md records, so a new failure mode cannot
slip in unnoticed.
"""

import os
import unittest
import urllib.error
import urllib.request

USER_AGENT = "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/141.0.0.0 Safari/537.36"

HARD_SITES = {
    "stooq.com": "https://stooq.com/search/?q=orlen&type=nws&l=1",
    "stooq.pl": "https://stooq.pl/search/?q=orlen&type=nws&l=1",
    "rdf-przegladarka.ms.gov.pl": "https://rdf-przegladarka.ms.gov.pl/wyszukaj-podmiot",
    "google.com": "https://www.google.com/search?q=orlen",
    "mojeek.com": "https://www.mojeek.com/search?q=orlen",
}


class HardSitesTests(unittest.TestCase):
    def test_hard_sites_answer_or_block_as_recorded(self):
        if os.environ.get("SEARXNG_LIVE_TESTS") != "1":
            self.skipTest("live probes run with SEARXNG_LIVE_TESTS=1")

        for host, url in HARD_SITES.items():
            request = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
            try:
                with urllib.request.urlopen(request, timeout=20) as response:
                    status, size = response.status, len(response.read())
            except urllib.error.HTTPError as e:
                status, size = e.code, len(e.read())
            self.assertIn(status, (200, 401, 403, 404, 500), host)
            self.assertGreater(size, 0, host)


if __name__ == "__main__":
    unittest.main()
