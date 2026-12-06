# TODO

## Sites that challenge automated clients (captcha or bot block)

Measured 2026-12-06 from the container logs, `settings.yml` and the engine sources.

| Site | Challenge | Source | State |
|---|---|---|---|
| duckduckgo.com (news, images) | HTTP 202 bot challenge on the vqd token request, then 403 | container logs | news disabled; images failing |
| duckduckgo.com (web) | same 202 on the vqd token | container logs | answers (the html endpoint needs no token) |
| duckduckgo (legacy engine) | CAPTCHA | `settings.yml` | disabled |
| qwant.com (news) | "Access denied", about 15% of queries | container logs | enabled |
| qwant.com (web) | CAPTCHA | `settings.yml` | disabled |
| google.com, google news | "access denied" | `settings.yml` | disabled |
| brave, google cse | 429 with 180 s suspensions | `settings.yml` | disabled |
| mojeek, startpage, yahoo news | proof-of-work captchas | `settings.yml` | inactive upstream |
| geizhals.de | "access denied" | `settings.yml` | enabled: the only `shopping` engine |
| rdf-przegladarka.ms.gov.pl (KRS registry) | Incapsula interstitial, 1 h suspension | container logs, `searx/engines/rdf.py` | enabled; fails while blocked |
| stooq.com, stooq.pl | SHA-256 proof-of-work wall and Google consent wall; robots.txt `Disallow: /` except Google and Bing | `searx/engines/stooq.py`, trader notes | enabled; the engine solves the proof-of-work |
| sii.org.pl | 403 for a bad User-Agent, 429 rate limit; a few queries a day | `searx/engines/sii.py` | enabled |
| investing.com | Cloudflare 403 | trader `intl_summary.py` | not used |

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
- duckduckgo images fails on the same vqd challenge as duckduckgo news.
