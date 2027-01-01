# Failing sites

## Sites that challenge automated clients (captcha or bot block)

Measured 2026-12-06 and 2026-12-09 from the container logs, `settings.yml`, the engine
sources, the trader jobs' `feed_health.log` (24 samples per engine, 2026-11-27 → 2026-12-09)
and live queries against the deployed instance.

| Site | Challenge | State |
|---|---|---|
| duckduckgo.com (web, news, images) | HTTP 202 bot challenge against the curl_cffi impersonation profile's UA string | answering: `searx/engines/duckduckgo_web.py` and `duckduckgo_extra.py` stamp `searxng_useragent()` on every request (fork-side patches, mounted via `docker-compose.override.yml`). Measured 2026-12-06 from inside the container: profile UA 6/6 challenged, SearXNG UA 6/6 answered, same IP and TLS fingerprint; 2026-12-09 re-probe: 200, 386 kB |
| duckduckgo (legacy engine) | CAPTCHA | disabled in the deployed config |
| qwant.com (news) | DataDome "access denied", intermittent | enabled; skips a language it has no region for (sv, pl, da, fi): `searx/engines/qwant.py` fork-side patch (mounted). 2026-12-09: 200, 5 news rows |
| qwant.com (web) | CAPTCHA | disabled |
| google.com, google news | "access denied" from the engine path; chrome impersonation plus `CONSENT=YES+` answers 200 with a JS-only SERP shell (2026-12-09: 93.6-94.1 kB, "Please click here if you are not redirected", `display:none` body, zero result links, no `/sorry/` or consent marker in four probes) | enabled (no override block in the live settings, so the pin runs the engine); the consent wall is cleared in-engine (`CONSENT=YES+`); the shell needs a DOM and the container has no JS runtime; a real browser renders real result rows but on 1 of 3 attempts on 2026-12-09 |
| brave, google cse | API keys required | disabled; operator decision |
| mojeek, mojeek news | HTTP 403, or a 200 JavaScript-only captcha page the Altcha solver does not pass (2026-12-09: 200, 6.6 kB, no result rows) | disabled in the deployed config; a disabled engine's `engines=` pin is ignored and the request falls back to the default set (2026-12-09: `engines=mojeek` returned mwmbl/yahoo/duckduckgo rows). A real browser clears it by clicking the altcha-widget label — the widget does not self-resolve within 35 s, and the headless first attempt is a 403 "automated queries" (2026-12-09) |
| startpage, startpage news | Anubis proof-of-work on the search POST; 302 to blocked.html when the preferences cookie carries language/region entries | answering: activated in the deployed config; `searx/engines/startpage.py` carries fork-side patches (mounted): `raw_decode` parse of the single-brace React bootstrap, anubis solve + `spchal-auth` retry (difficulty 4, solve 0.12 s), language/region entries removed from the preferences cookie, `news-airfind` display_type branch; a burst gets a 302 to blocked-rate-limit.html, raised as "too many requests" (suspends the engine) |
| yahoo news | Cloudflare 403; search.yahoo.com answers an OpenSSL error and then a 500 from this egress (2026-12-09) | `inactive` upstream; not activated |
| geizhals.de | "access denied" | enabled: the only `shopping` engine; answers empty while blocked, kept for the category signal |
| rdf-przegladarka.ms.gov.pl (KRS registry) | Incapsula, JS-computed and IP-dependent: a 200 "Pardon Our Interruption" interstitial (`reese84`, `incap-resubmit-token`) and a 403 iframe block, both measured 2026-12-09. Browser UA, warmed cookies, resubmit replay and full Sec-CH-UA/Referer/Origin headers clear neither; the container has no JS runtime to run the 89.6 kB obfuscated protection script. The successor host `rdf.ms.gov.pl` is Imperva-fronted but its API answers 401 Bearer: Keycloak realm `ms-ext`, client `prs-portal` is public ("Public client not allowed to retrieve service account"), no anonymous grant | `inactive: true`; feed_health 24/24 FAIL (2026-11-27 → 2026-12-09). Real browser 2026-12-09 from egress 185.174.159.106: 403 in headless **and** headed Chrome 159, so the old host's block is IP-level, not JS-level; the successor host `rdf.ms.gov.pl` serves the SPA over GET 200 even headless (real app content, version 3.2.1) but rejects POST with 405 and the JSON API still answers 401 Bearer |
| stooq.com, stooq.pl | SHA-256 proof-of-work wall (difficulty 4, token alphabet carries `_`, `POST /__verify` issues `auth`) and Google consent wall; robots.txt `Disallow: /` except Google and Bing; both names resolve to the same two IPs | `inactive: true`: no connection from this host without the VPN (2027-01-01). Where the site is reachable the engine solves the proof-of-work, 10 rows in 0.68 s on 2026-12-09. The feed_health FAILs 2026-12-06T19:31 → 2026-12-09T12:03 (13 of 24) sit inside a route failure of this egress: connect timeouts on 80 and 443, dead ping, traceroute into Hetzner, external readers fetching the real page |
| sii.org.pl | 403 for a bad User-Agent, 429 rate limit; a few queries a day | enabled |
| investing.com | Cloudflare 403 | not a SearXNG engine (trader `intl_summary.py`) |

## Sites that refuse a VPN exit address

Measured 2027-01-01 from this host with Surfshark on, then off. Check the VPN before
changing an engine: these need no change, only an egress without it.

| Site | VPN on | VPN off |
|---|---|---|
| gpw.pl | no DNS answer (the VPN intercepts port 53) and no connection to its address | 200, 15 rows |
| parkiet.com | 403 | 200, 10 rows |
| konradksiazak.pl | connection timeout | 200 |
| aktienyheterna.se | captcha page in a browser, 403 to the REST API and `/feed` | 200 |

## Sites that answer, with nothing to say

`feed_health` separates EMPTY (the source answered, the query found nothing) from FAIL
(unreachable or blocked), so the EMPTY engines are not failures. Re-probed from this egress
2026-12-09 with browser-like headers:

| Site | Probe | feed_health (2026-11-27 → 2026-12-09) | State |
|---|---|---|---|
| dnarynkow.pl (dna rynkow) | 200, 204 kB | EMPTY 22, OK 2 | enabled; query-dependent |
| aktienyheterna.se | 200, 78 kB | EMPTY 13, OK 11 | enabled; query-dependent |
| konradksiazak.pl (ksiazak) | 200, 242 kB | EMPTY 22, OK 2 | enabled; query-dependent |
| placera.se | 200, 279 kB | EMPTY 1, OK 23 | enabled |
| gpw.pl | `Could not resolve host` from this host on 2026-12-09 (0.06 s) | FAIL 2, OK 22 | enabled; the container resolves it |
| bankier.pl, biznesradar.pl, parkiet.com | 200 / 404 on the bare path / 403 on the bare path | OK 24 each | enabled; the bare path is not the engine's request shape (`biznesradar` requests `/wiadomosci/<slug>,<page>`) |

## Sites whose robots.txt blocks AI agents by name

| Site | Rule | State |
|---|---|---|
| di.se | `Disallow: /` for ClaudeBot, Claude-SearchBot, Claude-User, anthropic-ai | answering as search engine `di` (`searx/engines/di.py`); robots.txt is disregarded project-wide by operator decision. Subscription credentials DI_USER/DI_PASSWORD live in `container/.env.prod` — the container engine stays anonymous (no JS runtime to mint the reCAPTCHA v3 token) |
| VentureBeat, Ars Technica, Rest of World, Nikkei, Caixin | AI agents disallowed | not used |
| mfn.se, privataaffarer.se | text-and-data-mining reservation | not search engines; mfn.se RSS is used |

## Open

- wikipedia, wikidata, openstreetmap do not load: they require `general.contact_url`
  (`SEARXNG_CONTACT_URL`), which is sent to Wikimedia and OSM with every request.
  Decide on a contact value.
- torch, ahmia do not register: no Tor proxy is configured. Harmless; mark them
  `inactive: true` for quieter logs.
