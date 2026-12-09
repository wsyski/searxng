# SPDX-License-Identifier: AGPL-3.0-or-later
# pylint: disable=missing-module-docstring,disable=missing-class-docstring,invalid-name

import typing as t

import searx.engines
from tests import SearxTestCase


class QwantNewsLocaleTests(SearxTestCase):

    TEST_SETTINGS = "test_qwant.yml"

    def setUp(self):
        super().setUp()
        self.news = t.cast(t.Any, searx.engines.engines["qwant news"])

    def _request(self, locale):
        params: dict[str, t.Any] = {
            "headers": {},
            "cookies": {},
            "url": "",
            "method": "GET",
            "pageno": 1,
            "safesearch": 0,
            "time_range": None,
            "searxng_locale": locale,
        }
        self.news.request("Gränges", params)
        return params["url"]

    def test_a_locale_qwant_news_has_no_region_for_is_not_requested(self):
        # Without a region Qwant answers en_US news, unrelated to the query.
        for locale in ("sv", "sv-SE", "pl", "da"):
            self.assertEqual(self._request(locale), "", locale)

    def test_all_and_supported_locales_are_requested(self):
        self.assertIn("locale=en_US", self._request("all"))
        self.assertIn("locale=en_US", self._request("en"))
        self.assertIn("locale=de_DE", self._request("de"))
