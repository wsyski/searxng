# SPDX-License-Identifier: AGPL-3.0-or-later
"""Parkiet (parkiet.com) — Polish business daily (Bloomberg Polska), search

The rows are server-rendered into the search page itself::

    https://www.parkiet.com/szukaj/<terms>?page=<n>

.. attention::

   **The site was redesigned between 2026-11-08 and 2026-11-26.** Before, the
   page was an empty shell and the rows came from ``?ajax=1`` as JSON
   ``{"html": ...}``; now ``?ajax=1`` returns the full HTML page and the old
   ``content--block`` markup is gone. Measured 2026-11-26: one row is a
   ``li.news-item`` inside ``ul.news-list-page`` — the title anchor in
   ``h2.news-item__title`` (absolute URL), ``p.news-item__lead`` teaser and
   ``time.news-item__time[datetime]`` in ISO 8601. Other ``news-item`` lists
   on the page are sidebars, not hits.

   **Plain ``/szukaj?q=...`` is dead.** ``/szukaj?q=KGHM`` answers 301 to
   ``/``; the term must live in the *path*, spaces percent-encoded.

   **Empty vs broken.** Every search page carries the ad-targeting marker
   ``"pageType","value":"search_results"``; a page with that marker and no
   ``news-list-page`` is zero results. A page without the marker is not a
   search page and raises, so the next redesign is a visible failure rather
   than a silent empty answer — which is how this one went unnoticed.

A script UA (``SearXNG/...``) is served the same page as a browser.
"""

from datetime import datetime
from urllib.parse import quote, urlencode

from lxml import html

from searx.exceptions import SearxEngineResponseException
from searx.result_types import EngineResults
from searx.utils import eval_xpath, eval_xpath_getindex, eval_xpath_list, extract_text

about = {
    "website": "https://www.parkiet.com",
    "official_api_documentation": None,
    "use_official_api": False,
    "require_api_key": False,
    "results": "HTML",
}

categories = ["finance", "finance poland"]
paging = True

base_url = "https://www.parkiet.com"

_SEARCH_PAGE_MARKER = '"pageType","value":"search_results"'


def request(query, params):
    params["url"] = f"{base_url}/szukaj/{quote(query.strip())}"
    if params.get("pageno", 1) > 1:
        params["url"] += "?" + urlencode({"page": params["pageno"]})
    params["raise_for_httperror"] = False
    return params


def response(resp) -> EngineResults:
    if resp.status_code != 200:
        raise SearxEngineResponseException(f"parkiet: unexpected status {resp.status_code}")
    if _SEARCH_PAGE_MARKER not in resp.text:
        raise SearxEngineResponseException("parkiet: not a search results page (layout changed?)")

    results = EngineResults()
    dom = html.fromstring(resp.text)
    for item in eval_xpath_list(
        dom,
        '//ul[contains(@class, "news-list-page")]/li[contains(@class, "news-item")]',
    ):
        url = eval_xpath_getindex(item, './/h2[contains(@class, "news-item__title")]/a/@href', 0, default=None)
        title = extract_text(eval_xpath(item, './/h2[contains(@class, "news-item__title")]/a'))
        if not url or not title:
            continue
        results.add(
            results.types.LegacyResult(
                {
                    "url": url,
                    "title": title,
                    "content": extract_text(eval_xpath(item, './/p[contains(@class, "news-item__lead")]')) or "",
                    "publishedDate": _published(eval_xpath_getindex(item, ".//time/@datetime", 0, default="")),
                }
            )
        )

    return results


def _published(value: str) -> datetime | None:
    try:
        return datetime.fromisoformat(value)
    except ValueError:
        return None
