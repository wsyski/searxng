# This fork

`wsyski/searxng` tracks `searxng/searxng` (the `upstream` remote). Upstream
code is unmodified in intent; what follows is the delta.

## Local deployment layer

`container/` and `postman/` are fork-local and have no upstream equivalent.

Merging upstream updates this source checkout, not the running container. Run
`bin/deploy-docker.sh --apply` to build `localhost/searxng/searxng:latest` from
this checkout and deploy it locally.

- The instance is deployed with docker compose from `container/docker-compose.yml`
  plus `container/docker-compose.override.yml`. Keeping our settings in the
  *override* file (rather than editing the base file) means upstream changes to
  the compose file merge cleanly.
- `container/core-config/settings.yml` is bind-mounted over `/etc/searxng` and is
  the effective runtime config. It enables `search.formats: [html, json]`
  because the **Firecrawl** instance at `/opt/playground/firecrawl` uses this
  SearXNG as its search provider (`GET /search?q=...&format=json`).
- Its engine list records, per engine, whether it answers from this egress IP as
  of the probe date. Engines that CAPTCHA or rate-limit us are disabled. Re-probe
  before re-enabling one — the verdict is IP-specific and time-sensitive.
- `postman/run.sh` (newman) is the integration smoke test for a running
  instance; use it after any config or image change.
- `bin/deploy-docker.sh` builds and redeploys the local image: with no flag it
  prints the compose files, local image and running set; `--apply` runs
  `./manage container.build docker` and **recreates** the container from
  `localhost/searxng/searxng:latest` with pulling disabled. Recreating is the
  point — a running container keeps the image, mounts and environment it started
  with, so `up -d` alone would leave the old code in place without saying so.

## Two ways this instance answers, and looks fine

Both were live defects on 2026-10-15 and both are fixed; they are written down
because a *client* cannot tell the difference from a correct answer, and
Firecrawl searches through this instance.

- **A news query with a time range runs exactly one engine.** SearXNG *drops*
  every news engine without `time_range_support`, and only `bing news` has it.
  Re-measured 2026-10-30, `q=kghm`: 4 rows at `day`, 7 at `week`, 8 at `month`,
  all `bing news`, against 34 rows unranged from three engines. It **works** — an
  earlier 2026-10-24 reading of zero rows and a `bing news` parsing error does
  not reproduce. `bing news` keeps `enable_http3: false` because `bing_news.py`
  asks for HTTP/3 and UDP/443 is filtered on this egress. The cost of a range is
  breadth, not correctness: it narrows `news` to one source, so take a window and
  filter on `publishedDate` when you want all four.
- **Pinning an engine this instance does not have runs the default search.**
  `engines=mojeek news` returned 96 rows from `mwmbl`, `duckduckgo web` and
  `sii` when it was measured on 2026-10-15; `sii` is finance-only since
  2026-10-24, so a repeat would be short those rows. That is upstream behaviour.
  **The response says so since 2026-10-30:** `unknown_engines`, alongside
  `unresponsive_engines`, in `GET /search?format=json`. The fallback behaviour is
  unchanged — the default search still runs — but it is no longer silent. The
  skill's `sxq` reports that field and keeps its own inference for a stock
  instance that lacks it. `DESIGN.md` → Local deployment has the measurements.
- **Asking for a category this instance does not have is the same trap.** An
  unknown `categories=` name selects no engine, so the default search runs and
  `unknown_engines` is empty — nothing names the category. Since 2026-10-30 the
  response carries `unknown_categories` as well: `categories=finance-polnd`
  answered 36 general-web rows and now says which name was dropped.

**This instance has no authentication.** It is published on the LAN address so
LAN clients can reach it, which makes it an open search proxy. Keep it that way
and no wider.

`container/.env.prod` holds `SEARXNG_SECRET` and is gitignored. It is not a
credential between Firecrawl and this instance — there is no authentication at
all — but SearXNG **refuses to boot** with the default `secret_key`: with
`debug: false`, `searx/webapp.py` logs `server.secret_key is not changed` and
exits. Verified by running the pinned image without it. The secret also keys the
results cache and the preferences cookie, so losing it invalidates both.

## Fork-local engines

A new engine in `searx/engines/` is included when the local image is built. The
override also bind-mounts engine files individually so the running container
uses the worktree copies, including edits made after the image build:

```yaml
- ../searx/engines/liferay_forum.py:/usr/local/searxng/searx/engines/liferay_forum.py:ro
```

Register the engine in `container/core-config/settings.yml`, where
`use_default_settings: true` appends names it does not already know.

`liferay forum` (module `searx/engines/liferay_forum.py`, shortcut `!lf`)
queries the Discourse instance at `discuss.lifecycle.com`, whose
`search.json` returns JSON over plain HTTP. Three behaviours to know before writing the next one:

- **Discourse rate-limits anonymous clients hard.** A burst earns a 180 s
  suspension, surfaced by SearXNG as `Suspended: too many requests` in
  `unresponsive_engines` — not as an empty result. Search one at a time.
- **A quoted query with no matches returns no `topics` key at all**, so the
  result is empty rather than an error. Discourse also ANDs the terms, so
  multi-word phrases often legitimately have no hits.
- **`paging` is off**: `/search.json` accepts `page` but returns the same set for
  page 0 and page 1.

The other twelve fork-local engines are finance sources. Nine are per-company
sources, and the trap each one documents in its own module docstring is a
*measurement*, so read that before changing anything:

| Engine | Source | What bit us |
|---|---|---|
| `sii` (`!sii`) | sii.org.pl `/szukaj` | The parameter is `search`, **not `q`** — `?q=` answers 200 with one identical 62 kB page for every query including a nonsense one, so a wrong parameter reads as a healthy engine that found nothing. A zero-hit query is **404**, not an empty 200. And the site **ORs** the terms and matches fragments, so `zzqxv term` returned the same ten rows as `term`; the engine now keeps a row only when every query term appears in its title or teaser. |
| `dna rynkow` (`!dna`) | dnarynkow.pl `/spolki/?search=` | No search *page* — only a parameter, so every path-shaped probe 404s while the search works. Results are server-rendered into the HTML body, not into the `__NUXT_DATA__` payload. |
| `ksiazak` (`!ksz`) | konradksiazak.pl WordPress REST | `search` matches body text, so a hit does **not** mean the company is in the title. |
| `aktienyheterna` (`!akn`) | aktienyheterna.se WordPress REST | `search` matches a **substring** of the body: `?search=granges` returns two Spendrups posts naming **Grängesberg**, a town, and nothing about Gränges. The engine keeps a row only when every term is a whole word in title, excerpt or body — so its correct answer for Gränges is zero. |
| `placera` (`!pla`) | placera.se `/search?q=` | The path is `/search`, not `/sok` (404), and `/api/search` answers 200 with an empty object for every parameter name tried. The site ranks near-misses in — `granges` brings back press releases about *grants* — so the engine filters on whole words in the title and slug. No paging: `page`/`p`/`offset` all return the same 100-row page. |
| `biznesradar` (`!brz`) | biznesradar.pl `/wiadomosci/<SLUG>,<n>` | Tickers 301 to the canonical slug (`PKN` → `ORLEN`) and the slug is **case-sensitive** (`orlen` 404s, `ORLEN` serves 20 rows). `?page=` is silently ignored: page 2 exists only as `<SLUG>,2`, the href of the site's own "następna" link. Unknown symbols answer **404** = zero results. |
| `bankier` (`!bnk`) | bankier.pl `/wyszukiwarka?qt=` | The parameter is `qt`, **not `q`** — `?q=`/`?kw=` answer 200 with one identical no-results page for every term. `qt` is full text (19,098 hits for `KGHM`), not ticker-only. |
| `parkiet` (`!prt`) | parkiet.com `/szukaj/<terms>?page=<n>` | Rows are server-rendered `li.news-item` in `ul.news-list-page`; the term must live in the path (plain `/szukaj?q=...` 301s to `/`). Redesigned after 2026-11-08: the old `?ajax=1` JSON endpoint now returns the HTML page. A page without the `search_results` marker raises instead of reading as zero rows. |
| `gpw` (`!gpw`) | gpw.pl `POST /ajaxindex.php` (the `/komunikaty` ESPI/EBI filter form) | The WAF **resets the connection for any UA containing "Mozilla"** and serves script UAs — the opposite of most sites. The body must be the raw repeated-keys form encoding: curl_cffi's own array encoding of the checkbox fields is answered 200 + a "Request Rejected" page. No match is a whitespace-only fragment; paging is `offset += 15`. |

These nine, and `stooq`, `rdf` and `di` below, are in **both `finance` and a
per-market subset** —
not `general` or `news`. `finance` is the international/general finance category
and the **union** of the subsets; `finance poland` holds `sii`, `dna rynkow`,
`ksiazak`, `stooq`, `biznesradar`, `bankier`, `parkiet`, `gpw` and `rdf`, and
`finance sweden` holds `aktienyheterna`, `placera`
and `di`. A default search no longer runs them; request a category explicitly
(`-c finance` / `-c 'finance poland'` / `-c 'finance sweden'` or the tabs).
`finance poland frequent` is the part of the Polish set that takes a query per
company (not `sii`, which answers 429 after a few); the trader's rating jobs ask it. The
portfolio's DeGiro news pass asks for `finance poland` once per day for the
highest-weight uncovered holding, and the two Avanza books ask
`finance sweden` the same way, once per book per day.

`rdf` and `stooq` are `inactive: true` in `container/core-config/settings.yml`: the
first answers this egress with a captcha, the second does not answer it at all
without the VPN. That file is the only switch for an
engine. `inactive` keeps it from loading; a `disabled` one still runs when pinned.

The filtered Swedish engines — `aktienyheterna` and `placera` — publish
`dropped_rows`/`site_rows` through `engine_data`, as `sii` does: an empty
answer with `site_rows` set means "nobody wrote about this name", and a
missing `engine_data.<name>` key means the engine never ran. `di` publishes
the site's own total as `engine_data.di.site_hits` instead.

Three fork-local finance engines are not per-company sources. `stooq` (`!stq`)
wraps stooq.com's `/search/`, which is a Polish **news** index of PAP items,
not a ticker lookup (`/q/s/` matches symbols only); the page sits behind a
SHA-256 proof-of-work gate plus a Google consent wall, both of which the
engine clears. `searx/engines/stooq.py` records the
measurement. `rdf` (`!rdf`) is the Ministry of Justice financial-documents
registry (KRS): a query is a KRS number and the rows are that entity's filed
reports, not articles; a non-JS client can be answered an Incapsula
interstitial, which the engine reports as a captcha state rather than as
zero results. `di` (`!di`) is Dagens industri, a Swedish business newspaper:
its search parameter is `query`, **not `q`** — `?q=` answers 200 with zero
rows — and paging is a second endpoint, `/search/show-more-articles/?query=&page=N`
HTML fragments, while `/search/?page=` is a no-op. The site does not rank
near-misses in (a nonsense query returns zero rows), so instead of
`dropped_rows`/`site_rows` the engine publishes the site's own total as
`engine_data.di.site_hits`. di.se's robots.txt is disregarded project-wide by
operator decision. `DI_USER`/`DI_PASSWORD` in
`container/.env.prod` are parked credentials: the container engine stays
anonymous because the container has no JS runtime for reCAPTCHA v3.

**Status 2026-11-26** (`-c 'finance poland'`, `q=orlen`, 65 rows): `parkiet`
was crashing on every query after a site redesign and has been rewritten;
`rdf` is suspended on an Incapsula CAPTCHA and `stooq` times out because
stooq.com itself is unreachable from this host. Both are site-side. Read
`.unresponsive_engines` before trusting a short answer, but an empty list is
not a clean bill: only `parkiet`, `gpw`, `stooq` and `rdf` raise on a page they
do not recognise. `sii`, `dna rynkow`, `biznesradar`, `bankier`, `placera` and `di`
raise only on a bad status, so a redesign served as 200 would read as zero rows.

One engine mount is not fork-local: `github.py` is an **upstream** engine
patched here to read the GitHub token from the environment. The mount keeps the
running container on the worktree copy, including edits made after the image build.

`sii` and `dna rynkow` are rate-limit-prone (`sii` answers 429 after two or
three searches in a burst and is then suspended for an hour). Keep Postman runs
to the sii folder or space the requests out.

## Choosing what a client may ask for

An empty `categories=` is read as *unspecified*, and the instance falls back to
`general` — it does not mean "match nothing" and it does not mean "all
categories". A category with no enabled engines returns HTTP 200, zero results
and an **empty** `unresponsive_engines`, so there is no error to notice.

The engine list is published by `/config`. Read that rather than
`searx/settings.yml` in this repo: the running instance merges the defaults from
the deployed image and the mounted core configuration.

## Unit tests

`bin/tests.sh` runs the complete SearXNG unit suite through the managed
toolchain (`./manage test.unit`, which invokes nose2 over `tests/unit`). It can
be called from any directory. It does not run Kanban tests, a local model, or
the slower Robot browser suite.

## Skills

`skills/searxng/` is the one skill this fork authors: it documents this instance
— its port, its categories, the finance engines that exist only here. It is
mirrored into the user hub every harness loads from (`~/.agents/skills/searxng`)
by `bin/deploy-skills.sh`:

    bin/deploy-skills.sh            # preview: the plan and the drift, nothing written
    bin/deploy-skills.sh --apply    # back up the hub copy, then mirror
    bin/deploy-skills.sh --check    # drift gate: exit 1 when the hub copy differs

`make skill.sync` and `make skill.check` are the same two runs. Run one after
editing the skill: the skill is *listed*, so no model loads it unprompted and a
stale hub copy keeps answering `/searxng` with the old text.

## Agent instructions

- `AGENTS.md` — the short list of rules that apply to every session.
- `DESIGN.md` — repo layout, build system (`./manage`), test infrastructure,
  toolchain quirks, and the local deployment details.

Bare requests against the instance live in `postman/` here and nowhere else.
Anything that goes *through* Firecrawl — the `/v2/search` mappers, and the
external sources that render client-side and so cannot be SearXNG engines —
belongs in the firecrawl project's collection.

## Housekeeping

`AI_POLICY.rst` (upstream) applies here and is enforced by CI: disclose AI
assistance in contributions, and write issue/PR descriptions yourself rather
than pasting model output.
