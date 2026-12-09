# TODO

## Sites that challenge automated clients (captcha or bot block)

Measured 2026-12-06 from the container logs, `settings.yml`, the engine sources
and live queries against the deployed instance.

| Site | Challenge | State |
|---|---|---|
| duckduckgo.com (web, news, images) | HTTP 202 bot challenge against the curl_cffi impersonation profile's UA string | answering: `searx/engines/duckduckgo_web.py` and `duckduckgo_extra.py` stamp `searxng_useragent()` on every request (fork-side patches, mounted via `docker-compose.override.yml`). Measured 2026-12-06 from inside the container: profile UA 6/6 challenged, SearXNG UA 6/6 answered, same IP and TLS fingerprint |
| duckduckgo (legacy engine) | CAPTCHA | disabled in the deployed config |
| qwant.com (news) | DataDome "access denied", intermittent | enabled; skips a language it has no region for (sv, pl, da, fi): `searx/engines/qwant.py` fork-side patch (mounted) |
| qwant.com (web) | CAPTCHA | disabled |
| google.com, google news | "access denied" | disabled |
| brave, google cse | API keys required | disabled; operator decision |
| mojeek, mojeek news | HTTP 403, or a 200 JavaScript-only captcha page the Altcha solver does not pass (measured 2026-12-09) | disabled in the deployed config |
| startpage, startpage news | Anubis proof-of-work on the search POST; 302 to blocked.html when the preferences cookie carries language/region entries | answering: activated in the deployed config; `searx/engines/startpage.py` carries fork-side patches (mounted): `raw_decode` parse of the single-brace React bootstrap, anubis solve + `spchal-auth` retry (difficulty 4, solve 0.12 s), language/region entries removed from the preferences cookie, `news-airfind` display_type branch; a burst gets a 302 to blocked-rate-limit.html, raised as "too many requests" (suspends the engine) |
| yahoo news | Cloudflare 403 | `inactive` upstream; not activated |
| geizhals.de | "access denied" | enabled: the only `shopping` engine; answers empty while blocked, kept for the category signal |
| rdf-przegladarka.ms.gov.pl (KRS registry) | Incapsula interstitial, 1 h suspension | enabled; fails while blocked (IP-dependent) |
| stooq.com, stooq.pl | SHA-256 proof-of-work wall and Google consent wall; robots.txt `Disallow: /` except Google and Bing | enabled; the engine solves the proof-of-work |
| sii.org.pl | 403 for a bad User-Agent, 429 rate limit; a few queries a day | enabled |
| investing.com | Cloudflare 403 | not a SearXNG engine (trader `intl_summary.py`) |

## Sites whose robots.txt blocks AI agents by name

| Site | Rule | State |
|---|---|---|
| di.se | `Disallow: /` for ClaudeBot, Claude-SearchBot, Claude-User, anthropic-ai | its RSS feed is used, an operator decision |
| VentureBeat, Ars Technica, Rest of World, Nikkei, Caixin | AI agents disallowed | not used |
| mfn.se, privataaffarer.se | text-and-data-mining reservation | not search engines; mfn.se RSS is used |

## Open

- wikipedia, wikidata, openstreetmap do not load: they require `general.contact_url`
  (`SEARXNG_CONTACT_URL`), which is sent to Wikimedia and OSM with every request.
  Decide on a contact value.
- torch, ahmia do not register: no Tor proxy is configured. Harmless; mark them
  `inactive: true` for quieter logs.