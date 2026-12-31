# SPDX-License-Identifier: AGPL-3.0-or-later
"""Dagens industri (di.se)

Sweden's business daily — the Bonnier paper of record for the Stockholm
market. Its search answers what the business press says about a holding, and
its archive reaches back to at least 1899 (a row dated ``1899-12-30`` was
measured on the ``sort=dateAsc`` page), which makes it the deep-history
source of this set alongside :py:mod:`searx.engines.placera`.

The search is server-rendered::

    https://www.di.se/search/?query=<terms>

.. attention::

   **The form field is ``query``, not ``q``.** Measured 2026-12-31: a ``q=``
   parameter is silently ignored and yields **0 rows** — the "healthy answer,
   empty page" shape of the sii ``?search=`` trap and placera's
   ``/api/search``. urlencode it, like placera does: a raw f-string turns
   ``AT&T`` into ``query=AT`` plus a stray ``T`` parameter.

.. attention::

   **Paging is a second endpoint.** Page 1 is ``/search/?query=``; page N>1
   is ``/search/show-more-articles/?query=<terms>&page=<N>`` — an HTML
   fragment (measured 17 kB against page 1's 467 kB) carrying the same
   ``news-item`` article rows, stateless: no cookies, and the browser
   User-Agent below answers it identically. The site's own "Visa fler" button
   also passes ``lastday=<last rendered day>``, but the server tolerates its
   absence, so the engine omits it and stays stateless. 10 rows per page.

   A page past the end answers **200 with a 0-byte body** (measured with the
   nonsense query): zero rows, not an error.

.. attention::

   **``sort`` exists and the engine leaves it out.** Measured 2026-12-31:
   ``sort=relevance|dateDesc|dateAsc``, the site default is ``dateDesc``.
   ``sort=relevance`` was tried and rejected: its show-more paging clamps —
   ``page=3&sort=relevance`` returned the same first row as ``page=2`` — so
   the engine sends no ``sort`` and takes the site default.

.. attention::

   **No whole-word filter: the site does not pad with near-misses.** Measured
   2026-12-31, the nonsense query ``zzqxvv`` returns **0 rows** — placera
   returns 1 (a ROKiT press release) and aktienyheterna returns partial-word
   matches. Every row di.se's search returns is a hit for the term, so there
   is nothing to filter, and the engine publishes no ``dropped_rows`` or
   ``site_rows``: placera publishes those because it filters, di.se does not.

The site's own total — ``<b>10 005</b> träffar`` inside
``class="search__total-hits"``, measured identically logged-in and anonymous —
is parsed on page 1 and published as ``engine_data`` under ``site_hits``. The
show-more fragment and the 0-byte past-the-end body carry no such element and
publish nothing. The zero-hit page *does* carry the element — with ``0`` — and
it is published: the convention this engine follows publishes counts on every
path, zero included (see :py:func:`searx.engines.aktienyheterna._with_counts`),
and that is what makes an empty answer say "the engine ran and the site has
nothing" rather than "the engine did not run".

The rows are keyed on the ``news-item`` article block: the inner
``<a href="/section/slug/">`` wrapping ``h2.news-item__heading`` (title) and
``p.news-item__text`` (teaser), the ``<time datetime>`` (publishedDate — an
ISO stamp with a ``+01:00``/``+02:00`` offset, both measured; the rendered
text reads "I går", which is useless) and ``p.news-item-left__byline``
(author — measured absent on older rows: 2010, 2011 and an 1899 row carry
none). Hrefs are relative and are prefixed with ``https://www.di.se``; title
and teaser go through :py:func:`searx.utils.html_to_text`, like placera does
for titles.

The page also carries an Instrument table (ticker and price columns, no
hrefs) and an "Ämnen och personer" section. Neither is a row; both are future
work if a consumer wants them.

The engine sends a real browser User-Agent (Chrome/159, Linux) per operator
instruction. Measured 2026-12-31: di.se answers a ``SearXNG/1.0`` UA
byte-identically, so the browser string is a choice, not a requirement —
recorded here so the choice is visible.

di.se's robots.txt reserves §15a TDM and Disallows ``/`` for named AI agents;
SearXNG engines never read robots.txt and the operator decided to ignore it.

**Credentials.** ``container/.env.prod`` holds ``DI_USER``/``DI_PASSWORD``
(``docker-compose.override.yml`` loads ``./.env`` then ``./.env.prod``, so
they reach the container). Measured: ``POST /konto/logga-in/?redirect=%2F``
needs a reCAPTCHA v3 token — 400 "Problem vid inloggningen" without one, 401
"E-postadressen och lösenordet matchar inte" on a mismatched field pairing —
and a browser login with the credentials answers 302 and unlocks the
tapet-paywall article bodies. The container has no JS runtime, so it cannot
mint the v3 token, and anonymous search rows and counts are byte-identical
logged-in vs anonymous: the engine stays **anonymous** and does not read
``DI_USER``/``DI_PASSWORD``. The session is exercised where it works — a
browser — not here.

**Skip lever.** di.se is skippable the way stooq and mojeek are: a bare-domain
pattern ``di.se`` in ``SEARXNG_SKIP_HOSTS`` matches ``www.di.se``
(:py:func:`searx.search.processors.online.skipped_pattern`), the engine then
costs no request and the response names it ``skipped: di.se``. It is not on
the list today (``container/.env``: ``mojeek.*,rdf-przegladarka.ms.gov.pl``)
and must not be added by default — anonymous search answers fully.

:py:mod:`searx.engines.placera`'s docstring lists di.se among the rejected
Bonnier candidates (§15a TDM reservation); the operator has since decided
otherwise.
"""

import re
from datetime import datetime
from urllib.parse import urlencode

from searx.exceptions import SearxEngineResponseException
from searx.result_types import EngineResults
from searx.utils import html_to_text

about = {
    "website": "https://www.di.se",
    "official_api_documentation": None,
    "use_official_api": False,
    "require_api_key": False,
    "results": "HTML",
}

categories = ["finance", "finance sweden"]
paging = True

base_url = "https://www.di.se"

# A real browser UA per operator instruction; di.se answers "SearXNG/1.0"
# byte-identically, so this is a choice, not a requirement (see docstring).
headers = {
    "User-Agent": "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) "
    "Chrome/159.0.0.0 Safari/537.36",
}

# One result row: the news-item article block. The class list is measured as
# "js_watch-teaser news-item js_news-item"; \bnews-item\b keys on the bare
# token, which "js_news-item" does not contain (no word boundary after "_").
_ARTICLE_RE = re.compile(r'<article[^>]*\bclass="[^"]*\bnews-item\b[^"]*"[^>]*>.*?</article>', re.S)

# The site's own total, page 1 only: "gav <b>10 005</b> träffar". The count's
# separator is an ASCII space (measured); the fragment carries no element.
_TOTAL_HITS_RE = re.compile(r'search__total-hits[^>]*>.*?<b>([^<]*)</b>\s*träffar', re.S)

# Within a row: the <a> wrapping the heading, the heading, the teaser, the
# <time datetime> and the optional byline.
_HREF_RE = re.compile(r'<a[^>]*\bhref="(/[^"]*)"')
_TITLE_RE = re.compile(r'<h2[^>]*\bclass="[^"]*\bnews-item__heading\b[^"]*"[^>]*>(.*?)</h2>', re.S)
_TEASER_RE = re.compile(r'<p[^>]*\bclass="[^"]*\bnews-item__text\b[^"]*"[^>]*>(.*?)</p>', re.S)
_TIME_RE = re.compile(r'<time[^>]*\bdatetime="([^"]+)"')
_BYLINE_RE = re.compile(r'<p[^>]*\bclass="[^"]*\bnews-item-left__byline\b[^"]*"[^>]*>(.*?)</p>', re.S)


def request(query, params):
    # urlencode, not an f-string: `AT&T` interpolated raw becomes query=AT
    # plus a stray `T` parameter, and `C#` truncates the query at the fragment.
    # No sort parameter: the site default is dateDesc and sort=relevance
    # clamps its show-more paging (see the docstring).
    pageno = params.get("pageno", 1)
    if pageno > 1:
        # The show-more-articles fragment: the same news-item rows, stateless.
        # The site's own "Visa fler" button also passes lastday=<last rendered
        # day>; the server tolerates its absence, so it is omitted.
        params["url"] = f"{base_url}/search/show-more-articles/?" + urlencode({"query": query, "page": pageno})
    else:
        params["url"] = f"{base_url}/search/?" + urlencode({"query": query})
    params["headers"].update(headers)
    return params


def response(resp) -> EngineResults:
    results = EngineResults()

    if resp.status_code != 200:
        raise SearxEngineResponseException(f"unexpected status {resp.status_code}")

    text = resp.text
    rows = 0

    for block in _ARTICLE_RE.findall(text):
        href = _HREF_RE.search(block)
        title = _TITLE_RE.search(block)
        if not href or not title:
            continue
        rows += 1
        teaser = _TEASER_RE.search(block)
        stamp = _TIME_RE.search(block)
        byline = _BYLINE_RE.search(block)
        results.add(
            results.types.LegacyResult(
                {
                    "url": f"{base_url}{href.group(1)}",
                    "title": html_to_text(title.group(1)).strip(),
                    "content": html_to_text(teaser.group(1)).strip() if teaser else "",
                    "publishedDate": _date(stamp.group(1)) if stamp else None,
                    "author": html_to_text(byline.group(1)).strip() if byline else "",
                }
            )
        )

    # The site's own total, page 1 only: the fragment and the 0-byte
    # past-the-end body carry no element, so they publish nothing. The
    # zero-hit page carries the element with 0, and it is published: the
    # convention publishes counts on every path, zero included, and that is
    # what makes an empty answer say "ran, the site has nothing" rather than
    # "did not run". See the docstring.
    hits = _TOTAL_HITS_RE.search(text)
    if hits:
        total = re.sub(r"\s", "", hits.group(1))
        if total.isdigit():
            results.add(results.types.LegacyResult(engine_data=total, key="site_hits"))
            if int(total) > 0 and not rows:
                logger.debug("the site reports %s hit(s) but no article row parsed: markup drift?", total)

    return results


def _date(value):
    if not value:
        return None
    try:
        # The datetime attribute carries the offset (+01:00 / +02:00, both
        # measured); the rendered text reads "I går".
        return datetime.fromisoformat(value)
    except ValueError:
        return None
