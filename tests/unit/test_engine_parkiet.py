# SPDX-License-Identifier: AGPL-3.0-or-later
# pylint: disable=missing-module-docstring,disable=missing-class-docstring,invalid-name,protected-access

"""Tests for the Parkiet (parkiet.com) search engine.

Pinned behaviours, measured on the live site 2026-11-26 (the site was
redesigned after 2026-11-08: ``?ajax=1`` now returns the full HTML page, not
JSON, and the rows are server-rendered into it):

- the term is a PATH segment (``/szukaj/<terms>``); the query form
  ``/szukaj?q=...`` 301s to ``/`` and can never yield rows.
- rows are ``li.news-item`` inside ``ul.news-list-page``; the link is
  absolute, the date is ``time[datetime]`` in ISO 8601.
- no matches is a search page (``"pageType","value":"search_results"``)
  with no ``news-list-page`` list — zero results.
- a page without that marker (a redirect to the home page, a new layout)
  is an engine failure, not an empty result set.
"""

import typing as t
from datetime import datetime, timedelta, timezone
from unittest.mock import Mock

import searx.engines
from searx.exceptions import SearxEngineResponseException
from searx.result_types import LegacyResult
from searx.search.processors import OnlineParamTypes
from tests import SearxTestCase


def _params(**extra: t.Any) -> OnlineParamTypes:
    base: dict[str, t.Any] = {"headers": {}}
    base.update(extra)
    return t.cast(OnlineParamTypes, t.cast(object, base))


def _url(params: OnlineParamTypes) -> str:
    return params.get("url") or ""


def _resp(payload, status_code=200):
    r = Mock()
    r.text = payload
    r.status_code = status_code
    return r


MARKER = '<script>var t={"targets":[{"key":"pageType","value":"search_results"}]};</script>'

# Real markup, trimmed from /szukaj/orlen on 2026-11-26.
PAGE = "<html><head>" + MARKER + """</head><body>
<ul class="news-item-list"><li class="news-item"><h2 class="news-item__title">
<a href="https://www.parkiet.com/gielda/art1-sidebar">Not a search row</a></h2></li></ul>
<ul class="news-list-page" data-listing-items>
<li class="news-item" data-mrf-placement="1">
<a class="news-item__media contentLink" href="https://www.parkiet.com/surowce-i-paliwa/art45541441-mniej-ropy"><picture></picture></a>
<div class="news-item__body">
<a class="news-item__kicker" href="https://www.parkiet.com/firmy/surowce-i-paliwa">Surowce i paliwa</a>
<h2 class="news-item__title"><a class="contentLink" href="https://www.parkiet.com/surowce-i-paliwa/art45541441-mniej-ropy">Mniej ropy i gazu z <mark class="search-mark">Orlenu</mark>. Koncern liczy na akwizycje</a></h2>
<p class="news-item__lead">W tym roku płocka spółka planuje do 16 odwiertów.</p>
<div class="news-item__footer">
<a class="quote quote--up" href="https://www.parkiet.com/firmy/239031-orlen-sa"><span class="quote__ticker">PKN</span></a>
<time class="news-item__time" datetime="2026-11-26T05:13:00+01:00" data-relative-time>26.11.2026, 05:13</time>
</div></div></li>
<li class="news-item" data-mrf-placement="2">
<div class="news-item__body">
<h2 class="news-item__title"><a class="contentLink" href="https://www.parkiet.com/gielda/art45539441-indeksy">Indeksy w Warszawie nadal mają pod górkę</a></h2>
<div class="news-item__footer"></div>
</div></li>
</ul></body></html>"""

NO_MATCHES = "<html><head>" + MARKER + "</head><body><p>Brak wyników</p></body></html>"


class ParkietEngineTests(SearxTestCase):

    TEST_SETTINGS = "test_parkiet.yml"

    def setUp(self):
        super().setUp()
        self.engine = t.cast(t.Any, searx.engines.engines["parkiet"])

    def test_request_puts_the_term_in_the_path(self):
        params = _params()
        self.engine.request("KGHM", params)
        self.assertIn("/szukaj/KGHM", _url(params))
        self.assertNotIn("?q=", _url(params))
        self.assertNotIn("ajax", _url(params))

    def test_request_percent_encodes_spaces(self):
        params = _params()
        self.engine.request("cyfrowy polsat", params)
        self.assertIn("/szukaj/cyfrowy%20polsat", _url(params))

    def test_request_carries_the_page_number(self):
        params = _params(pageno=2)
        self.engine.request("KGHM", params)
        self.assertIn("page=2", _url(params))

    def test_paging_is_enabled(self):
        self.assertTrue(self.engine.paging)

    def test_the_category_is_finance_poland(self):
        self.assertEqual(self.engine.categories, ["finance", "finance poland"])

    def test_response_parses_the_search_list_only(self):
        results = [t.cast(LegacyResult, r) for r in self.engine.response(_resp(PAGE))]
        self.assertEqual(len(results), 2)
        first = results[0]
        self.assertEqual(
            first["url"],
            "https://www.parkiet.com/surowce-i-paliwa/art45541441-mniej-ropy",
        )
        self.assertEqual(first["title"], "Mniej ropy i gazu z Orlenu. Koncern liczy na akwizycje")
        self.assertEqual(first["content"], "W tym roku płocka spółka planuje do 16 odwiertów.")
        self.assertEqual(
            first["publishedDate"],
            datetime(2026, 11, 26, 5, 13, tzinfo=timezone(timedelta(hours=1))),
        )

    def test_a_row_without_lead_or_date_is_kept(self):
        second = t.cast(LegacyResult, list(self.engine.response(_resp(PAGE)))[1])
        self.assertEqual(second["title"], "Indeksy w Warszawie nadal mają pod górkę")
        self.assertEqual(second["content"], "")
        self.assertIsNone(second["publishedDate"])

    def test_no_matches_is_zero_results(self):
        self.assertEqual(len(self.engine.response(_resp(NO_MATCHES))), 0)

    def test_a_page_that_is_not_a_search_page_is_a_failure(self):
        # A redirect to the home page or another redesign must not read as
        # "zero results": that is how the 2026-11 layout change went unnoticed.
        with self.assertRaises(SearxEngineResponseException):
            self.engine.response(_resp("<html><body><ul class='news-list-page'></ul></body></html>"))

    def test_an_unexpected_status_is_a_response_exception(self):
        with self.assertRaises(SearxEngineResponseException):
            self.engine.response(_resp("<html>boom</html>", status_code=404))
