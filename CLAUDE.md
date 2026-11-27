# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## Project Architecture

This is a **SearXNG Docker Tavily Adapter** - a free Tavily API replacement using SearXNG. The system consists of:

- **SearXNG** (port 8999) - Meta-search engine that aggregates results from Google, DuckDuckGo, Brave, etc.
- **Tavily Adapter** (port 8000) - FastAPI service that provides Tavily-compatible API interface
- **Solograph Search** (port 8002) - Semantic vector search over ProductHunt (26k+ products, FalkorDB)
- **Redis/Valkey** - Caching layer for SearXNG
- **Unified Configuration** - Single `config.yaml` file configures all services

### Key Components

- `simple_tavily_adapter/` - FastAPI adapter service (Python)
  - `main.py` - FastAPI application: `/search`, `/extract`, `/transcript`, `/health`
  - `engine_selector.py` - smart engine routing per query type (ours, not upstream)
  - `tavily_client.py` - Drop-in replacement for Tavily Python client
  - `config_loader.py` - YAML config parsing
- `searxng/engines/` - Custom SearXNG engines
  - `sources_local.py` - Generic engine for Solograph vector search (ProductHunt, YouTube, etc.)
  - `reddit.py` - PullPush backend (fixes Reddit 403)
  - `reddit_api.py` - Reddit OAuth API engine
- `docker-compose.yaml` - Multi-service orchestration
- `config.yaml` - Unified configuration for SearXNG + adapter
- `Caddyfile` - Reverse proxy configuration

## Essential Commands

### Setup & Configuration
```bash
# Initial setup (required)
cp config.example.yaml config.yaml
# Edit config.yaml and change server.secret_key (minimum 32 chars)

# Start all services
docker compose up -d

# View logs
docker compose logs tavily-adapter
docker compose logs searxng

# Stop services
docker compose down
```

### Development Commands
```bash
# Local development of adapter
cd simple_tavily_adapter
pip install -r requirements.txt
python main.py

# Run adapter tests
python test_client.py

# Health checks
curl -f http://localhost:8000/health
curl "http://localhost:8999/search?q=test&format=json"

# Test API endpoint
curl -X POST "http://localhost:8000/search" \
     -H "Content-Type: application/json" \
     -d '{"query": "test query", "max_results": 3}'
```

### Generate Secret Key (Required)
```bash
# For config.yaml server.secret_key
python3 -c "import secrets; print(secrets.token_hex(32))"
# or
openssl rand -hex 32
```

## Configuration Notes

- **Critical**: Must change `server.secret_key` in `config.yaml` (32+ characters)
- SearXNG and Adapter share the same `config.yaml` file
- SearXNG config is at root level, Adapter config under `adapter:` section
- Adapter connects to SearXNG via internal Docker network: `http://searxng:8080`

## Endpoints

| Endpoint | What |
|---|---|
| `POST /search` | Tavily-compatible search. `include_raw_content` scrapes each result |
| `POST /extract` | One page as markdown. `size`: `s`=5k, `m`=10k, `l`=25k chars, `f`=full. Reports `source`: `negotiated` or `extracted` |
| `GET /extract/{id}/{page}` | Page N of a `size=f` extraction (cached 30 min) |
| `POST /transcript` | YouTube captions as text (ours, not upstream) |
| `GET /health` | Health check |

### Markdown content negotiation — tried before any conversion

`/extract` and the `/search` scraper ask for `text/markdown` ahead of html. A site
that implements negotiation then serves its own authored markdown, which beats any
extraction and is far smaller: visayes.app returns 8.3k chars against 51 KB of HTML,
and developers.cloudflare.com returns a more complete page than trafilatura recovers
from its HTML (5332 vs 2635 chars). Confirmed working on visayes.app, rustman.org and
developers.cloudflare.com.

`served_markdown()` decides. `text/markdown` is taken at face value. `text/plain` is
only trusted when `Vary` carries an `accept` token, because rustman.org negotiates but
labels its markdown `text/plain` — and **`Vary` must be parsed as a token list, not by
substring**: `Vary: Accept-Encoding` ships with nearly every gzip response and contains
"accept", which would mark every plain-text file as markdown.

The `/extract` response reports which path ran in `source`: `negotiated` or `extracted`.

### Markdown conversion — two converters, picked per document

`html_to_markdown()` tries trafilatura first and falls back to markdownify over an
nh3-sanitized soup. This is not belt-and-braces, both cases happen:

- trafilatura wins on articles. It drops nav, ads and footers by structure, which
  stripping tags by name cannot do, and it keeps tables.
- trafilatura's markdown writer degrades to flat text on small or atypical
  documents: no headings, no bold, no links, no list bullets. Verified against a
  10-line test page (`test_extract.py::test_small_document_keeps_markdown_formatting`).

So trafilatura's output is accepted only when it actually contains markdown markers.
Do not "simplify" this to a single converter.

**`Brotli` is a required dependency, not an optional one.** The scrape headers
advertise `Accept-Encoding: ... br`; without it aiohttp raises
`ClientResponseError: Can not decode content-encoding: brotli`, and because
`fetch_raw_content` swallows exceptions, raw content came back empty for every
brotli-serving site with no error anywhere.

## Which engines actually work

Every engine this config declares, probed 23 Aug with a research-shaped query,
4 s apart so the probe did not trigger the limits it was measuring. `ok` means the
results came from that engine, checked by the per-result engine label.

| Engine | State | Note |
|---|---|---|
| `producthunt` | ok | 20, votes and comments. Best single source for "what shipped and did it land" |
| `hackernews` | ok | 26, and it returns the **whole post body**. Best for pain-points. Needs short queries: 6 words returned nothing, 5 worked |
| `apple app store` | ok | 40, with the full App Store description including the subscription terms |
| `google play apps` | ok | 30 |
| `reddit` (PullPush) | ok, with a catch | Must be quoted, see below. Rate-limits by IP after a few queries |
| `arxiv` | ok | 10, full abstracts |
| `google scholar` | ok | 10 |
| `youtube` | ok | 19 titles, no descriptions. Useful as a demand proxy per topic |
| `stackoverflow` | ok | 10 |
| `lobste.rs` | ok | 20 |
| `lemmy posts` / `lemmy communities` | ok | 10 each |
| `huggingface` / `huggingface datasets` | ok | 26 / 8 |
| `npm` | ok | 25 |
| `docker hub` | ok | 10 |
| `mdn` | ok | 10 |
| `fdroid` | ok | 20 |
| `brave` | ok when not banned | Recovers on its own; suspensions here last 2-10 min |
| `google`, `duckduckgo`, `google news` | CAPTCHA most of the time | `google cse` carries general queries instead |
| `mojeek` | access denied | |
| `marginalia` | rate-limited | The shared `public` key. Email contact@marginalia-search.com for a free one |
| `github` | inconsistent | Good on "obsidian sync plugin", returned rustdesk and ansible for "remotion". The adapter trims to 3 keywords because the API returns 0 for 4+ |
| `pypi` | **disabled** | pypi.org/search serves a Fastly bot challenge to anything that is not a browser: HTTP 200, 3 KB, `<title>Client Challenge</title>`, no `package-snippet` nodes. Cannot answer from a script |
| `wikipedia` | ok | Was not broken: upstream ships it as `display_type: ["infobox"]`, so its answer arrived in `infoboxes` and never in `results`. Fixed by adding `list` |
| `wikidata` | **broken** | Registers, then its processor fails to init: HTTP 403 from query.wikidata.org's SPARQL endpoint |
| `currency` | ok | Writes to `answers`, not `results`: "100.0 EUR = 116.75 USD" |
| `crowdview` | **removed** | No module in the image and no upstream entry — a name with nothing behind it |

**SearXNG answers on four channels and `results` is one of them.** The others are
`answers`, `infoboxes` and `suggestions`, and several engines write only there —
which is what made them look broken. Wikipedia's article text is an infobox;
`currency` returns a conversion as an answer with no result at all. The adapter
now carries `answers` and `infoboxes` through, and puts the first answer in
Tavily's own `answer` field. Before assuming an engine is dead, print every
non-empty key of the response, not just the result count.

**Do not pass `categories` alongside `engines` to "help" a quiet engine.** It looks
like a narrowing filter and is the opposite: it ADDS every engine in the category
and then hides the fact that the one you asked for said nothing. Measured:
`engines=pypi&categories=packages` returns 24 results and not one from pypi
(lib.rs, docker hub, crates.io, pub.dev, pkg.go.dev), and
`engines=wikipedia&categories=general` returns 20, all from google cse.
`engines=` alone is correct — `engines=apple app store` returns 40, all from that
engine. An engine that answers nothing on its own is broken, and should look broken.

**Reddit queries must be quoted, and the engine does it for you.** PullPush has no
relevance ranking. Unquoted, `organize home videos` sorted by score returned a desk
lamp build and a PMP exam question; quoted, the same query returns "I am looking
for a system to organize home videos by people, events" and "Home movies in
Jellyfin?". Phrase precision beats recall here — without it the engine is unusable.

## Live state, Sep-Oct 2026

Measured on the home deployment after the 23 Aug table above; where they disagree, this is newer.
`make search-status` / `make search-up` are the workspace's wrappers around `docker compose`.

- API `http://localhost:8013` (Tavily-shaped `POST /search`), UI `http://localhost:8999`.
- **It runs on Pearl at home since 27.11.2026, not on a VPS.** Google and Bing CAPTCHA-wall
  datacenter IPs, so a Hetzner or Cloudflare box gets blocked on the first queries; a
  residential IP is the only mitigation that needs no proxy. It left the Mac because colima +
  four containers ate it. Pearl has no Docker: SearXNG is the amd64 image's rootfs under
  `runc`, adapter and MCP are uv venvs, all on 127.0.0.1 (8999/8013/8014), and Pearl is the
  replica of tunnel searxng-mac. The Mac's localhost:8013/8999 are an ssh forward kept by
  launchd. Scripts live in the private control-bot repo: `gnome/gnome-home/push-search.sh`
  (install/update, `--status`), `host/search-node.sh` (the loop), `search-forward.sh` (Mac).
  The Docker stack here still works as a fallback: `make search-up-local` in solopreneur.
- **Tunnel ingress is `http://127.0.0.1:8013` and `^/mcp -> http://127.0.0.1:8014`** since
  27.11.2026 (was the compose container names). A compose node joining the tunnel needs
  `network_mode: host` on its cloudflared, or the ingress put back.
- **searxng >= 2026.11 needs `general.contact_url`** (`SEARXNG_CONTACT_URL`), or wikipedia and
  wikidata fail to load and the adapter's /health lists them as missing.
- **Four engines carry general queries** (measured 2026-09-12): `google cse` 45%,
  `google` 23%, `bing` 23%, `brave` 9% — 68/32 Google to non-Google. Before that day
  it was `google cse` alone at 100%, with everything else dead and nothing saying so.
  The specialist engines (`github`, `stackoverflow`, `hackernews`, `arxiv`, `reddit`
  via PullPush, `youtube`) answer reliably. Check with `make search-status`.
- **28 Oct 2026, measured**: `google` answered "access denied" and `brave` "too many
  requests" all day, so general queries ran on `google cse` plus `bing`. On 10 doc queries
  `google cse` alone put the expected site in the top 3 for 10/10, `bing` for 4/10 (it
  answers "погода в Анталье" with Phoenix weather). Auto-routed requests carry
  `categories=general`, which adds every *enabled* general engine, so the `ENGINES_*`
  lists barely steer them; what is enabled in `config.yaml` does. `yahoo` and `yandex`
  (off upstream) were switched on: auto-routed doc queries went from 7/10 to 10/10 in
  the top 3 and 3/10 to 8/10 at #1. A burst of ~80 queries in five minutes (an eval)
  got `google cse` suspended for hours: measure with 10 queries, paced, never 80.
- **Only three engines actually refuse this IP**: `duckduckgo`, `mojeek` (403 in September, yet 10/10 on 28 Oct),
  `marginalia` (moved to marginalia-search.com, api2 answers 400). Everything else that
  looked captcha'd was our own config or protocol. `duckduckgo` is **disabled**, not just
  out of the defaults: it went from captcha to dropping TCP entirely (DNS resolves,
  connect never completes, curl exit 28) while we kept hammering it, and every request
  extends that. Retest it by asserting **results**, never the absence of a captcha
  marker — an empty body greps clean, so a dropped connection reads identical to a good
  page. `startpage` no longer exists upstream (271 engines in /config, none of them it).
- **Engine lists live in two places.** `default_engines` in `config.yaml` *and* the
  hardcoded `ENGINES_*` groups in `simple_tavily_adapter/engine_selector.py` plus
  `ENGINE_FALLBACKS` in `main.py`. A search only sees an engine if both agree; removing
  one from the config alone leaves it firing and costing a timeout per query. `bing` needs `network: {enable_http2: false}` — it drops the connection
  mid-request over HTTP/2 under curl_cffi's chrome impersonation while answering 200
  to wget in the same container. Probe an engine with plain curl before believing a
  note that calls it blocked.
- Bursts get engines suspended. `search.suspended_times` in `config.yaml` is cut from
  the upstream 1-15 days down to 2-10 minutes, so a suspension is a pause, not a loss.

## Reddit: every API path is closed, use a browser

Checked 2026-08-23, all four:

| Path | State |
|---|---|
| `reddit` engine (PullPush) | Works when PullPush lets you in. Free community API, rate-limits by IP and returns 429 under any real use. Also 403s a `Python-urllib` User-Agent while accepting curl, a browser, or none |
| `reddit.com/search.json` | 403, even from a residential IP. Reddit fingerprints, it is not just datacenter ranges |
| `old.reddit.com/search` | 302 to a login page |
| `reddit api` (OAuth) | 401 without credentials, and SearXNG runs an explicitly named engine even when the config disables it |

What works is `www.reddit.com/search/?q=...` in a real browser (Playwright MCP),
which returns results with no login. Pull the posts out of the DOM by matching
`a[href*="/comments/"]` and reading `/r/(sub)/comments/(id)`. Use PullPush when it
answers, since it gives score, comment count and selftext that the search page
does not, and fall back to the browser.

## MCP server

`searxng_mcp/` exposes `web_search`, `web_extract` and `youtube_transcript` over MCP.
It depends on `mcp` and `httpx` and nothing else.

Kept separate from the solograph MCP server on purpose, from two incidents: a broken
import in solograph took all 16 of its tools down at once, search included, and
solograph is registered per-project so sessions in other repos had no search at all.

```bash
uv run --project searxng_mcp searxng-mcp     # stdio
```

Register it as `searxng`, so tools resolve as `mcp__searxng__web_search`.

## Upstream

Fork of [vakovalskii/searcharvester](https://github.com/vakovalskii/searcharvester),
which rewrote itself from scratch as Searcharvester 2.0 in April 2026. There is no
shared git history with that rewrite, so no merge or cherry-pick path exists; changes
move by hand. `/extract` was ported that way.

Ours keeps what upstream dropped: `engine_selector.py`, the Reddit PullPush and OAuth
engines, `sources_local.py` for solograph vector search, `/transcript`, and the curated
30-engine config. Upstream's `/research` (Hermes multi-agent orchestrator) was
deliberately not taken: it needs an LLM API key and a Hermes runtime to do what a
coding agent already does.

## API Compatibility

The adapter provides 100% Tavily API compatibility:
- Same request/response format
- Drop-in replacement for `tavily-python` client
- Supports `include_raw_content` with web scraping
- No API keys required (ignored if provided)

## Web Scraping Feature

When `include_raw_content: true`:
1. SearXNG returns search results with URLs
2. Adapter scrapes each URL in parallel
3. HTML goes through `html_to_markdown()` (see above)
4. Content is truncated to `adapter.scraper.max_content_length` and returned in `raw_content`

Scraping timeout and limits configured in `config.yaml` under `adapter.scraper`.
For a single page read in full, use `POST /extract` instead: same conversion, but
sized and paginated rather than truncated.