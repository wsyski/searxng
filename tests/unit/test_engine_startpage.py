# SPDX-License-Identifier: AGPL-3.0-or-later
# pylint: disable=missing-module-docstring,disable=missing-class-docstring,invalid-name

"""Tests for the Startpage response parser.

Startpage embeds the SERP as a React bootstrap call whose second argument is
the props object: ``React.createElement(UIStartpage.AppSerpWeb, {"render": ...})``.
The engine parses that object with :py:func:`json.JSONDecoder.raw_decode`, which
is brace-counted and needs no end marker. These tests pin the parse against the
fixture shapes: the props object, brace sequences inside result snippets (an end
marker would cut the answer there), the missing-bootstrap failure, the captcha
redirect, the news category variant, and the request shape whose preferences
cookie must stay free of language/region entries.
"""

import json
import typing as t
from datetime import datetime, timezone
from json import JSONDecodeError
from unittest.mock import Mock, patch

import searx.engines
from searx.exceptions import (
    SearxEngineAccessDeniedException,
    SearxEngineCaptchaException,
    SearxEngineTooManyRequestsException,
)
from tests import SearxTestCase


class StartpageResponseTests(SearxTestCase):

    TEST_SETTINGS = "test_startpage.yml"

    def setUp(self):
        super().setUp()
        # The registry types every entry as the ``Engine`` protocol, which does
        # not carry module-level functions.
        self.web = t.cast(t.Any, searx.engines.engines["startpage"])
        self.news = t.cast(t.Any, searx.engines.engines["startpage news"])

    def _resp(self, text, headers=None):
        resp = Mock()
        resp.text = text
        resp.headers = {} if headers is None else headers
        return resp

    def _serp(self, categ, mainline):
        props = {"render": {"presenter": {"regions": {"mainline": mainline}}}}
        return "<script>React.createElement(UIStartpage.AppSerp%s, %s)}</script>" % (categ, json.dumps(props))

    def test_web_results_are_parsed_from_the_props_object(self):
        html = self._serp(
            "Web",
            [
                {
                    "display_type": "web-google",
                    "results": [
                        {
                            "title": "Speedtest",
                            "clickUrl": "https://www.speedtest.net/",
                            "description": "Speed <b>test</b> info",
                        },
                    ],
                }
            ],
        )
        results = self.web.response(self._resp(html))
        self.assertEqual(len(results), 1)
        self.assertEqual(results[0]["url"], "https://www.speedtest.net/")
        self.assertEqual(results[0]["title"], "Speedtest")
        self.assertEqual(results[0]["content"], "Speed test info")

    def test_a_brace_sequence_inside_a_snippet_does_not_truncate_the_answer(self):
        # An end-marker extraction would stop the props at the first `}})` --
        # inside the snippet below that is the middle of the answer.
        # raw_decode() is brace-counted, so both results survive.
        html = self._serp(
            "Web",
            [
                {
                    "display_type": "web-google",
                    "results": [
                        {"title": "First", "clickUrl": "https://example.org/1", "description": "code }}) closes"},
                        {"title": "Second", "clickUrl": "https://example.org/2", "description": "tail"},
                    ],
                }
            ],
        )
        results = self.web.response(self._resp(html))
        self.assertEqual([r["url"] for r in results], ["https://example.org/1", "https://example.org/2"])

    def test_a_missing_bootstrap_is_a_parsing_error(self):
        # JSONDecodeError is what the web layer maps to "parsing error".
        with self.assertRaises(JSONDecodeError):
            self.web.response(self._resp("<html><body>no bootstrap</body></html>"))

    def test_a_rate_limit_redirect_is_a_too_many_requests_exception(self):
        # Startpage throttles bursts with a 302 to this page (measured
        # 2026-12-09); without the check it surfaces as a "parsing error" and
        # the engine is never suspended, so the burst keeps the limit active.
        loc = "https://cdn.startpage.com/sp/cdn/error-pages/blocked-rate-limit.html"
        with self.assertRaises(SearxEngineTooManyRequestsException):
            self.web.response(self._resp("<html></html>", {"Location": loc}))

    def test_a_block_redirect_is_an_access_denied_exception(self):
        loc = "https://cdn.startpage.com/sp/cdn/error-pages/blocked.html"
        with self.assertRaises(SearxEngineAccessDeniedException) as ctx:
            self.web.response(self._resp("<html></html>", {"Location": loc}))
        self.assertNotIsInstance(ctx.exception, SearxEngineTooManyRequestsException)

    def test_a_captcha_redirect_is_a_captcha_exception(self):
        with self.assertRaises(SearxEngineCaptchaException):
            self.web.response(self._resp("<html></html>", {"Location": "https://www.startpage.com/sp/captcha"}))

    def test_news_results_come_from_the_news_bootstrap(self):
        html = self._serp(
            "News",
            [
                {
                    "display_type": "news-bing",
                    "results": [
                        {
                            "title": "News item",
                            "clickUrl": "https://example.com/n",
                            "description": "desc",
                            "date": "1796500000000",
                        },
                    ],
                }
            ],
        )
        results = self.news.response(self._resp(html))
        self.assertEqual(len(results), 1)
        self.assertEqual(results[0]["url"], "https://example.com/n")
        self.assertEqual(results[0]["title"], "News item")
        self.assertEqual(results[0]["publishedDate"], datetime.fromtimestamp(1796500000))

    def test_airfind_news_results_decode_the_redirect_url_and_iso_date(self):
        # Startpage's news provider is airfind: clickUrl is a tracking redirect
        # wrapping the article in a `redirectURL` query param, and the date is
        # an ISO 8601 `publishTime`, not epoch millis.
        html = self._serp(
            "News",
            [
                {
                    "display_type": "news-airfind",
                    "results": [
                        {
                            "title": "Airfind story",
                            "clickUrl": "https://api.airfind.com/stats/adrequest/v1"
                            "?redirectURL=https%3A%2F%2Fexample.com%2Fa&brand=startpage.udog",
                            "publishTime": "2026-12-06T03:01:19.000Z",
                            "thumbnailUrl": "/av/proxy-image?piurl=x",
                        },
                    ],
                }
            ],
        )
        results = self.news.response(self._resp(html))
        self.assertEqual(len(results), 1)
        self.assertEqual(results[0]["url"], "https://example.com/a")
        self.assertEqual(results[0]["title"], "Airfind story")
        self.assertEqual(results[0]["publishedDate"], datetime(2026, 12, 6, 3, 1, 19, tzinfo=timezone.utc))
        self.assertEqual(results[0]["thumbnail"], "https://www.startpage.com/av/proxy-image?piurl=x")


class StartpageRequestTests(SearxTestCase):

    TEST_SETTINGS = "test_startpage.yml"

    def setUp(self):
        super().setUp()
        self.web = t.cast(t.Any, searx.engines.engines["startpage"])

    def test_the_preferences_cookie_carries_no_language_or_region_entry(self):
        # Startpage answers a search POST whose preferences cookie carries
        # `language`, `language_ui` or `search_results_region` with a 302 to
        # blocked.html (measured 2026-12-06, each entry individually, every UA
        # tested).  The language reaches Startpage through the POST data, which
        # does not trigger the redirect -- re-adding a cookie entry here would
        # silently break every live search.
        params: dict[str, t.Any] = {
            "headers": {},
            "cookies": {},
            "data": {},
            "json": {},
            "content": b"",
            "url": "",
            "method": "GET",
            "pageno": 1,
            "safesearch": 0,
            "time_range": None,
            "searxng_locale": "all",
        }
        with patch.object(self.web, "get_sc_code", return_value="SC123"):
            self.web.request("test", params)
        prefs = params["cookies"]["preferences"]
        for entry in ("languageEEE", "language_uiEEE", "search_results_regionEEE"):
            self.assertNotIn(entry, prefs)
        self.assertIn("lang_homepageEEEs/device/en/", prefs)
        # the language still reaches Startpage through the POST data
        self.assertIn("language", params["data"])
