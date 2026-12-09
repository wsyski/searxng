# SPDX-License-Identifier: AGPL-3.0-or-later
# pylint: disable=missing-module-docstring,disable=missing-class-docstring,invalid-name,protected-access

"""Tests for the User-Agent the DuckDuckGo engines send.

DDG answers the User-Agent of the curl_cffi impersonation profile (a browser UA
string) with its HTTP 202 bot challenge on this egress, and the SearXNG UA with
the real page -- measured 2026-12-06: profile UA 6/6 challenged, SearXNG UA
6/6 answered, same IP and TLS fingerprint. Both engines therefore stamp
``searxng_useragent()`` onto every request they make, before the first network
call. These tests pin that: dropping the UA would silently return empty
answers (a challenged first page yields no rows and no error), so the failure
has to be loud here instead.
"""

import typing as t
from unittest.mock import Mock, patch

import searx.engines
from searx.search.processors import OnlineParamTypes
from searx.utils import searxng_useragent
from tests import SearxTestCase


def _params(**extra: t.Any) -> OnlineParamTypes:
    """A request-params dict as the online processor builds it."""
    base: dict[str, t.Any] = {
        "headers": {},
        "cookies": {},
        "data": {},
        "json": {},
        "pageno": 1,
        "safesearch": 0,
        "time_range": None,
        "searxng_locale": "all",
    }
    base.update(extra)
    return t.cast(OnlineParamTypes, t.cast(object, base))


def _url(params: OnlineParamTypes) -> str:
    return params.get("url") or ""


class DuckduckgoUserAgentTests(SearxTestCase):

    TEST_SETTINGS = "test_duckduckgo_ua.yml"

    def setUp(self):
        super().setUp()
        # The registry types every entry as the ``Engine`` protocol, which does
        # not carry module-level functions or the engine cache.
        self.web = t.cast(t.Any, searx.engines.engines["duckduckgo web"])
        self.news = t.cast(t.Any, searx.engines.engines["duckduckgo news"])

    # -- duckduckgo web ------------------------------------------------------

    def test_web_stamps_the_ua_before_the_first_page_fetch(self):
        params = _params()
        seen: dict[str, t.Any] = {}

        def fake_fetch(query: str, headers: dict[str, str]) -> str:  # pylint: disable=unused-argument
            seen["ua"] = headers.get("User-Agent")
            return "https://links.duckduckgo.com/d.js?q=test&vqd=4-abc"

        with patch.object(self.web, "_fetch_first_page_link", side_effect=fake_fetch):
            self.web.request("test", params)

        self.assertEqual(seen["ua"], searxng_useragent())
        self.assertEqual(params["headers"]["User-Agent"], searxng_useragent())
        self.assertIn("o=json", _url(params))

    def test_web_keeps_the_paged_url_from_the_cache(self):
        params = _params(pageno=2)
        with patch.object(
            self.web.CACHE,
            "get",
            return_value="https://links.duckduckgo.com/d.js?q=test&vqd=4-abc",
        ):
            self.web.request("test", params)
        self.assertEqual(params["headers"]["User-Agent"], searxng_useragent())

    # -- duckduckgo news/images/videos ---------------------------------------

    def test_news_stamps_the_ua_before_the_vqd_fetch(self):
        params = _params()
        seen: dict[str, t.Any] = {}

        def fake_get_vqd(query: str, params: OnlineParamTypes) -> str:  # pylint: disable=unused-argument
            seen["ua"] = params["headers"].get("User-Agent")
            return "4-abc"

        with patch.object(self.news, "get_vqd", side_effect=fake_get_vqd):
            self.news.request("test", params)

        self.assertEqual(seen["ua"], searxng_useragent())
        self.assertEqual(params["headers"]["User-Agent"], searxng_useragent())
        self.assertIn("vqd=4-abc", _url(params))

    def test_the_ua_is_the_searxng_one_and_not_a_browser_string(self):
        # A browser UA is what DDG challenges; the honest UA is what passes.
        params = _params()
        with patch.object(self.news, "get_vqd", return_value="4-abc"):
            self.news.request("test", params)
        ua = params["headers"]["User-Agent"]
        self.assertTrue(ua.startswith("SearXNG/"))
        self.assertNotIn("Mozilla", ua)

    # -- the jsa challenge solver (duckduckgo web) ----------------------------
    # The solver walks the challenge's tiny JS: multiply by a constant, or add
    # the length of an HTML snippet, then fetch links.duckduckgo.com/<token><jsa>.
    # Every branch is pinned, including the one that gives up.

    # Each step of a real challenge is either a multiply or a snippet-add; a
    # step with neither makes the solver give up (pinned below).
    JSA_CHALLENGE = (
        "let jsa = 5;\n"
        "let f1 = function(num) {return num * 3;};\n"
        "let f2 = function(num) {return num + `<br><div></br><br></div`;};\n"
        "jsa = f1(jsa);\n"
        "jsa = f2(jsa);\n"
        "DDG.deep.initialize('TOKEN');"
    )

    JSA_SNIPPET_CHALLENGE = (
        "let jsa = 1;\n"
        "let g = function(num) {return num + `<li><div></li><li></div`;};\n"
        "jsa = g(jsa);\n"
        "DDG.deep.initialize('T2');"
    )

    JSA_GIVEUP_CHALLENGE = (
        "let jsa = 1;\n"  # the step below is neither a multiply nor a snippet-add
        "let h = function(num) {return num;};\n"
        "jsa = h(jsa);\n"
        "DDG.deep.initialize('T3');"
    )

    def _jsa_resp(self, text):
        resp = Mock()
        resp.text = text
        resp.search_params = _params()
        return resp

    def test_jsa_solver_multiplies_and_adds_then_fetches(self):
        follow = Mock()
        with patch.object(self.web, "get", return_value=follow) as fake_get:
            out = self.web._solve_jsa(self._jsa_resp(self.JSA_CHALLENGE))
        # 5 * 3 + html_len["<br><div></br><br></div"] = 15 + 23 = 38
        self.assertTrue(fake_get.call_args.args[0].endswith("/TOKEN38"))
        self.assertIs(out, follow)

    def test_jsa_solver_adds_the_html_snippet_length(self):
        follow = Mock()
        with patch.object(self.web, "get", return_value=follow) as fake_get:
            self.web._solve_jsa(self._jsa_resp(self.JSA_SNIPPET_CHALLENGE))
        # 1 + html_len["<li><div></li><li></div"] = 1 + 29 = 30
        self.assertTrue(fake_get.call_args.args[0].endswith("/T230"))

    def test_jsa_solver_returns_the_challenged_response_when_it_gives_up(self):
        resp = self._jsa_resp(self.JSA_GIVEUP_CHALLENGE)
        with patch.object(self.web, "get") as fake_get:
            out = self.web._solve_jsa(resp)
        fake_get.assert_not_called()
        self.assertIs(out, resp)
