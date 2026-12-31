# SPDX-License-Identifier: AGPL-3.0-or-later
# pylint: disable=missing-module-docstring,disable=missing-class-docstring,invalid-name
"""Tests for the di.se (Dagens industri) engine.

Every assertion pins something measured on the live site on 2026-12-31:

- the form field is ``query``; a ``q=`` parameter is silently ignored and
  yields 0 rows.
- paging is a second endpoint: page N>1 reads the ``show-more-articles``
  fragment, which carries the same ``news-item`` rows, and a page past the
  end answers 200 with a 0-byte body — zero rows, not an error.
- the site does not pad with near-misses (``zzqxvv`` returns 0 rows), so
  there is no whole-word filter and no ``dropped_rows``/``site_rows``.
- the site's own total (``search__total-hits``) is published as ``site_hits``
  on page 1 — including its ``0`` — and nowhere else: the fragment carries
  no element.
- the byline is optional: older rows (2010, 2011 and an 1899 row) carry
  none, and the ``<time datetime>`` carries a +01:00 or +02:00 offset.
"""

import os
import urllib.request
from datetime import datetime, timedelta, timezone
from typing import Any, cast
from unittest.mock import Mock, patch

import searx.engines
from searx.exceptions import SearxEngineResponseException
from searx.result_types import LegacyResult
from searx.search.processors import OnlineParamTypes
from searx.search.processors.online import skipped_pattern
from tests import SearxTestCase
from tests.unit.test_hard_sites import configured_skip_list


def _rows(results):
    """The article rows, with the ``engine_data`` entries filtered out."""
    return [r for r in results if "engine_data" not in r]


def _engine_data(results):
    """The ``{key: value}`` pairs the engine published."""
    return {r["key"]: r["engine_data"] for r in results if "engine_data" in r}


def _first(results):
    """The first row, narrowed to what this engine builds."""
    return cast(LegacyResult, _rows(results)[0])


def _params(**extra: Any) -> OnlineParamTypes:
    base: dict[str, Any] = {"headers": {}}
    base.update(extra)
    return cast(OnlineParamTypes, cast(object, base))


def _url(params: OnlineParamTypes) -> str:
    return params.get("url") or ""


def _row(path, title, teaser="", when="2026-12-30T17:48:17.193+01:00", byline=None):
    """One result row as the page renders it (measured 2026-12-31).

    The image <figure> and the time's rendered text are deliberately omitted,
    like placera's Tailwind class salad: the engine keys on the ``news-item``
    article block, the ``<time datetime>``, the optional
    ``news-item-left__byline`` and the ``<a>`` wrapping
    ``h2.news-item__heading`` and ``p.news-item__text`` — the part that is
    not a style decision.
    """
    byline_html = f'<p class="news-item-left__byline global-xs">{byline}</p>' if byline else ""
    teaser_html = f'<p class="news-item__text global-s">{teaser}</p>' if teaser else ""
    return (
        f'<article class="js_watch-teaser news-item js_news-item" data-day="{when[:10]}">'
        '<aside class="news-item-left news-item-left--bt">'
        f'<time class="news-item-left__time global-xs-bold" datetime="{when}"></time>'
        f"{byline_html}"
        "</aside>"
        '<div class="news-item__content"><div class="news-item__content-wrapper">'
        '<label class="news-item-vignette global-xxs-cond"></label>'
        f'<a href="{path}">'
        f'<div><h2 class="news-item__heading heading-xxs">{title}</h2></div>'
        f"<div>{teaser_html}</div>"
        "</a>"
        "</div></div></article>"
    )


# What a real /search/?query=saab page carries: the site's own total, then
# the rows. Measured 2026-12-31: 10 rows per page, every field present on
# every row except the byline, which older rows lack.
SAAB_ROWS = "".join(
    [
        _row(
            "/nyheter/kurskraschade-bolagen-tog-revansch-fiasko-for-biljatten/",
            "Kurskraschade bolagen tog revansch – fiasko för biljätten",
            "bästa (upp 55 procent), följt av kasinoleverantören Evolution (upp 47 procent) "
            "och försvarskoncernen <em>Saab</em>",
            byline="Victor Hultgren",
        ),
        _row(
            "/nyheter/svenska-ai-radgivaren-vinner-mark-bland-usa-s-borsjattar/",
            "Svenska AI-rådgivaren vinner mark bland USA:s börsjättar",
            "Bland Eidras kunder finns handelsplattformen Zalando och industribolagen <em>Saab</em> och Scania.",
            when="2026-12-28T21:00:49.188+01:00",
            byline="Emanuel Sidea",
        ),
        # No byline: measured on older rows (2010, 2011 and an 1899 row).
        _row(
            "/nyheter/en-gammal-artikel-utan-signatur/",
            "En gammal artikel utan signatur",
            "Text om <em>Saab</em>.",
            when="2010-04-23T07:06:00.000+02:00",
        ),
    ]
)

# The site's own total, page 1 only. Measured: the count's separator is an
# ASCII space, and the fragment carries no element at all.
TOTAL_HITS = (
    '<div class="search__total-hits"><b>”<span class="js_search-string">saab</span>”</b> gav '
    '<b>10 005</b> träffar</div>'
)

# The zero-hit page carries the element with 0 (measured with zzqxvv), plus
# the no-hits furniture.
ZERO_HITS = (
    '<div class="search__total-hits"><b>”<span class="js_search-string">zzqxvv</span>”</b> gav <b>0</b> träffar</div>'
    '<div class="search__no-hits">Inga träffar</div>'
)

# Furniture that shares the page but is not a row: the Instrument table
# (ticker and price columns, no hrefs) and the "Ämnen och personer" section.
FURNITURE = (
    '<table class="instrument-table"><tbody><tr><td>SAAB B</td><td>123,45</td></tr></tbody></table>'
    '<div class="search__tags-hits"><div class="tag-hit">'
    '<a href="/amnen/saab-kockums/" class="tag-hit__name js_search-result-link">Saab Kockums</a>'
    "</div></div>"
)


def _resp(text, status_code=200, query="saab"):
    r = Mock()
    r.text = text
    r.status_code = status_code
    r.search_params = {"query": query}
    return r


class _DiTestCase(SearxTestCase):

    TEST_SETTINGS = "test_di.yml"

    def setUp(self):
        super().setUp()
        self.engine = searx.engines.engines["di"]


class DiRequestTests(_DiTestCase):

    def test_request_uses_the_query_parameter(self):
        """A q= parameter is silently ignored and yields 0 rows."""
        params = _params()
        self.engine.request("saab", params)
        self.assertIn("/search/?", _url(params))
        self.assertIn("query=saab", _url(params))

    def test_request_encodes_reserved_characters(self):
        """A raw f-string turns `AT&T` into query=AT plus a stray `T` parameter."""
        params = _params()
        self.engine.request("AT&T C#", params)
        self.assertIn("query=AT%26T+C%23", _url(params))

    def test_request_sends_no_sort(self):
        """The site default is dateDesc; sort=relevance was measured and its
        show-more paging clamps, so the engine leaves sort out."""
        params = _params()
        self.engine.request("saab", params)
        self.assertNotIn("sort", _url(params))

    def test_request_identifies_itself(self):
        """A real browser UA per operator instruction; di.se answers
        SearXNG/1.0 byte-identically, so the choice is recorded, not needed."""
        params = _params()
        self.engine.request("saab", params)
        self.assertIn("Chrome/159", params["headers"]["User-Agent"])

    def test_paging_is_enabled(self):
        """Page N>1 reads the show-more-articles fragment, which carries the
        same news-item rows."""
        self.assertTrue(self.engine.paging)

    def test_the_first_page_is_the_search_path(self):
        params = _params(pageno=1)
        self.engine.request("saab", params)
        self.assertIn("/search/?query=saab", _url(params))
        self.assertNotIn("show-more-articles", _url(params))

    def test_a_later_page_is_the_show_more_fragment(self):
        """The site's own "Visa fler" button also passes lastday=<last
        rendered day>; the server tolerates its absence, so it is omitted."""
        params = _params(pageno=2)
        self.engine.request("saab", params)
        self.assertIn("/search/show-more-articles/?", _url(params))
        self.assertIn("query=saab", _url(params))
        self.assertIn("page=2", _url(params))
        self.assertNotIn("lastday", _url(params))

    def test_the_engine_is_in_the_swedish_finance_categories(self):
        self.assertEqual(self.engine.categories, ["finance", "finance sweden"])


class DiStatusTests(_DiTestCase):

    def test_an_error_status_raises(self):
        for code in (404, 500, 503):
            with self.assertRaises(SearxEngineResponseException):
                self.engine.response(_resp("", status_code=code))

    def test_a_zero_byte_body_is_zero_rows_not_an_error(self):
        """A page past the end answers 200 with a 0-byte body (measured with
        the nonsense query)."""
        results = self.engine.response(_resp(""))
        self.assertEqual(len(_rows(results)), 0)
        self.assertEqual(_engine_data(results), {})


class DiRowTests(_DiTestCase):

    def test_navigation_furniture_is_not_a_result(self):
        """The Instrument table and the "Ämnen och personer" section share
        the page but are not rows."""
        self.assertEqual(len(_rows(self.engine.response(_resp(FURNITURE)))), 0)

    def test_the_url_is_absolute(self):
        """Hrefs are relative; the engine prefixes them."""
        results = self.engine.response(_resp(_row("/nyheter/x/", "X")))
        self.assertEqual(_first(results).url, "https://www.di.se/nyheter/x/")

    def test_title_and_teaser_become_text(self):
        results = self.engine.response(
            _resp(_row("/nyheter/x/", "Kurskraschade &amp; <em>revansch</em>", "bästa <em>Saab</em>"))
        )
        row = _first(results)
        self.assertEqual(row.title, "Kurskraschade & revansch")
        self.assertEqual(row.content, "bästa Saab")

    def test_the_published_date_is_the_time_element(self):
        """The rendered text reads "I går"; the datetime attribute carries
        the ISO stamp with a +01:00 offset (winter, measured)."""
        results = self.engine.response(_resp(_row("/nyheter/x/", "X")))
        self.assertEqual(
            _first(results).publishedDate,
            datetime(2026, 12, 30, 17, 48, 17, 193000, tzinfo=timezone(timedelta(hours=1))),
        )

    def test_a_summer_offset_is_parsed(self):
        """+02:00 measured on summer pages; both offsets occur."""
        results = self.engine.response(_resp(_row("/nyheter/x/", "X", when="2026-06-15T12:00:00.000+02:00")))
        self.assertEqual(
            _first(results).publishedDate,
            datetime(2026, 6, 15, 12, 0, tzinfo=timezone(timedelta(hours=2))),
        )

    def test_the_byline_is_the_author_when_present(self):
        results = self.engine.response(_resp(_row("/nyheter/x/", "X", byline="Victor Hultgren")))
        self.assertEqual(_first(results).author, "Victor Hultgren")

    def test_a_row_without_a_byline_has_no_author(self):
        """Older rows carry none (measured: 2010, 2011 and an 1899 row)."""
        results = self.engine.response(_resp(_row("/nyheter/x/", "X")))
        self.assertEqual(_first(results).author, "")

    def test_a_near_miss_row_is_kept_because_the_site_does_not_pad(self):
        """zzqxvv returned 0 rows: every row the search returns is a hit, so
        there is nothing to filter — unlike placera, whose near-misses are
        dropped."""
        results = self.engine.response(_resp(_row("/nyheter/x/", "Något om annat"), query="saab"))
        self.assertEqual(len(_rows(results)), 1)


class DiHitsTests(_DiTestCase):

    def test_the_sites_own_total_is_published_on_page_1(self):
        results = self.engine.response(_resp(TOTAL_HITS + SAAB_ROWS))
        self.assertEqual(len(_rows(results)), 3)
        self.assertEqual(_engine_data(results), {"site_hits": "10005"})

    def test_the_fragment_publishes_no_total(self):
        """The show-more-articles fragment carries no search__total-hits."""
        results = self.engine.response(_resp(SAAB_ROWS))
        self.assertEqual(len(_rows(results)), 3)
        self.assertEqual(_engine_data(results), {})

    def test_a_zero_hit_page_publishes_the_sites_zero(self):
        """The zero-hit page carries the element with 0, and it is published:
        an empty answer must say "ran, the site has nothing", not "did not
        run"."""
        results = self.engine.response(_resp(ZERO_HITS, query="zzqxvv"))
        self.assertEqual(len(_rows(results)), 0)
        self.assertEqual(_engine_data(results), {"site_hits": "0"})


class DiLiveTests(_DiTestCase):
    """The live probe, gated on the skip list alone.

    tests/unit/test_hard_sites.py gates its probes behind
    ``SEARXNG_LIVE_TESTS=1``; this one does not — the gate is
    ``SEARXNG_SKIP_HOSTS`` itself: di.se is not on the list today
    (container/.env), so the probe runs, and a bare ``di.se`` entry would
    skip it without a request.
    """

    def test_the_live_site_answers_with_rows(self):
        patterns = configured_skip_list()
        with patch.dict(os.environ, {"SEARXNG_SKIP_HOSTS": patterns}, clear=False):
            if skipped_pattern("www.di.se"):
                self.skipTest("di.se is on the skip list: " + patterns)

        url = "https://www.di.se/search/?query=saab"
        # The Engine type-hint class does not declare `headers`; at runtime
        # the engine is the module, which does.
        request = urllib.request.Request(url, headers=dict(getattr(self.engine, "headers")))
        with urllib.request.urlopen(request, timeout=20) as response:
            text = response.read().decode("utf-8")

        results = self.engine.response(_resp(text, query="saab"))
        rows = _rows(results)
        self.assertGreater(len(rows), 0, "the live search answered no rows")
        for row in rows:
            self.assertTrue(row["url"].startswith("https://www.di.se/"), row["url"])
            self.assertTrue(row["title"], "a row without a title")
            self.assertIsNotNone(row["publishedDate"], "a row without a publishedDate")
