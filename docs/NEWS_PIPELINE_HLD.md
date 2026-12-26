# TechWatch news pipeline: current high-level design

**As implemented on 1 December 2026.** This describes the running architecture and the main code paths, rather than a proposed design. All three application processes are containers built from this repository; they share PostgreSQL. They are separately running processes, not independently deployed microservices. The AI provider is an external service. A discovered story is not necessarily published, and the number of sources is not the number of cards.

## 1. System and data flow

```mermaid
flowchart LR
  subgraph Internet[External publishers and provider]
    F[Official RSS and Atom feeds\nHTML indexes and GitHub advisory API]
    O[Official linked articles and release pages]
    S[Official provider status APIs]
    A[OpenAI Responses API\nweb search and structured AI]
  end
  subgraph EC2[TechWatch EC2 host and Docker Compose]
    W[worker container\nscheduler, job queue consumer, source parsers, publication]
    D[discovery container\ntwice daily web discovery and candidate intake]
    P[(PostgreSQL\nsources, fetches, releases, revisions, facts, jobs, briefs, budgets)]
    API[api container\nFastAPI, static web, feed selectors]
  end
  C[Caddy HTTPS proxy]
  WEB[Mobile web pages]
  APP[Flutter Android and iOS clients]
  F -->|bounded HTTPS fetch| W
  O -->|second fetch when needed| W
  S -->|status snapshot and incident history| W
  A <-->|web discovery request| D
  A <-->|draft and verification requests| W
  D -->|official page fetch| O
  D -->|candidate, then normal intake| P
  W <-->|jobs and source-backed records| P
  API -->|published briefs and preferences| P
  WEB -->|same-origin API requests| C
  APP -->|HTTPS API requests| C
  C --> API
```

**Process responsibilities.** `worker` schedules and executes feed jobs, creates briefs, calls AI for drafting and verification, and monitors official service incidents. `discovery` runs web search and checks its suggested official pages before putting them into the same ingestion path. `api` serves the web files and read/write HTTP endpoints; ranking runs on API requests. PostgreSQL is both the persistent store and the job queue. The Compose definition is [compose.prod.yaml](../compose.prod.yaml); Caddy forwards the public host to the API as described in [DEPLOYMENT.md](../DEPLOYMENT.md).

## 2. Where every fetch starts

| Path | Trigger and cadence | Fetch and parser | Next step |
|---|---|---|---|
| Registered feeds | `worker.main → schedule_due`; priority security sources every 10 minutes, other enabled sources every 30 minutes | `fetch-index → get_html → fetch_html`; RSS/Atom via `parse_feed`, or source-specific parser | `store_entries` directly or `fetch-article` for article feeds |
| Article feeds | `fetch-index` finds a linked Node.js, DeepMind, Anthropic or Kafka item | `fetch-article → article_excerpt` | `store_entries` with article body excerpt and source date |
| Python downloads | Separate parser, disabled by default; when enabled, hourly | `fetch-index → discover_releases → fetch-release → parse_release` | `release_revisions`, `release_facts`, then `generate-brief` |
| AI web discovery | `discovery.main` checks every 5 minutes; eligible slots 08:00 and 14:00 IST, at most two web search calls per scheduled run | OpenAI returns structured *candidate leads*. `process_pending → process_candidate` checks registry, fetches each official article and runs `extract_official` | `store_entries`, then the normal queue. Manual `--full-sweep` is a separate one-time 7-day, up-to-four-call mode. |
| Official service status | Worker checks active status about every 5 minutes; a separate thread checks supported recent Statuspage incident history about every 15 minutes | `service_snapshot` and `recent_statuspage_incidents` parse provider-specific status formats | Health API directly; only qualifying incidents also become revision/fact/brief records via `sync_service_incidents` |
| User request | Browser or mobile client requests a section | API reads already published briefs; it does **not** fetch publisher news on a feed request | Ranking, filtering and JSON response |

The registered list currently contains **51 official feed/page/API sources**; Docker blog is registered but disabled, and the separate Python downloads source is disabled by default. The full source-by-source URL and default state are in [SOURCE_REGISTRY.md](SOURCE_REGISTRY.md). The registry in `backend/rss_source.py` is the source of truth; the discovery article allowlist is narrower than this registry.

### Source adapter routing

```mermaid
flowchart TD
  R[technology_sources row reaches next_due_at] --> J[enqueue fetch-index in processing_jobs]
  J --> Q[claim highest-priority available job]
  Q --> H[fetch_html: HTTPS, allowlisted host, public DNS, redirect and size checks]
  H --> N{Response changed?}
  N -->|304 or same hash| STOP[record fetch; no new story]
  N -->|new content| T{Adapter/source}
  T -->|RSS or Atom| RSS[parse_feed: same-host article URL, title, date, excerpt, kind, initial score]
  T -->|GitHub advisory API| GH[parse_github_advisories: reviewed advisory, package and patch data]
  T -->|NGINX or Apache HTML| SEC[security-specific HTML parser]
  T -->|Anthropic or Kafka HTML index| NEWS[news_html parser]
  T -->|Linux or MySQL specialized feed| SPECIAL[source-specific parser]
  T -->|Python downloads| PY[discover releases; queue fetch-release; parse_release]
  RSS --> ART{Article body required?}
  NEWS --> ART
  ART -->|yes| PAGE[queue fetch-article; retrieve and extract official article]
  ART -->|no| STORE[store_entries]
  GH --> STORE
  SEC --> STORE
  SPECIAL --> STORE
  PAGE --> STORE
  PY --> FACT[store release, revision and fact]
  STORE --> FACT
```

`fetch_html` accepts only registered HTTPS hosts, rejects non-public DNS answers and unsafe redirects, limits response size to 2 MB, and uses a bounded timeout. Feed polling uses ETag/Last-Modified when available. Each attempt is recorded in `source_fetches`; failed jobs record errors and retry with backoff up to three attempts. The job queue uses priority, an idempotency key and a lease. A worker loop claims jobs in priority order, so high-risk verification and urgent security work move ahead of routine items. See `backend/fetcher.py`, `backend/engine.py`, `backend/rss_source.py`, and `backend/special_sources.py`.

### What web discovery actually contributes

```mermaid
sequenceDiagram
  participant D as discovery process
  participant AI as OpenAI web search
  participant DB as PostgreSQL
  participant O as Official publisher
  participant W as worker process
  D->>DB: Reserve unique IST time slot and budget
  D->>AI: Two focused web searches, 48-hour lookback, structured leads
  AI-->>D: Candidate title, URL, date and context (untrusted)
  D->>DB: Save up to 30 candidates; record usage and cost
  loop Each pending candidate
    D->>DB: Claim candidate
    D->>DB: Check duplicate canonical URL
    D->>O: Bounded HTTPS GET only if host and article path are registered
    O-->>D: Official HTML, final URL
    D->>D: Extract publisher headline, publication date and source text
    D->>D: Require usable body and publication within 7 days
    D->>DB: Mark rejected, duplicate or ingested
    D->>DB: Ingested entry uses store_entries and queues a normal brief
  end
  W->>DB: Claim queued brief and continue the standard pipeline
```

The model's suggested title, dates and claims are **never copied into the published card**. The code fetches the official article and derives those fields again. Only exact host/path pairs in `backend/discovery_intake.py` qualify. A search lead can fail because it duplicates an existing URL, points outside the registry, redirects away, lacks a source date, has thin article text, or is outside the freshness window. The AI search run can succeed while publication yield remains zero. The discovery report exposes run, candidate, duplicate, rejection, ingestion and publication counts.

## 3. From source entry to one published card

```mermaid
flowchart TD
  E[Official entry or article] --> DEDUP[Canonical URL and same-day matching-title dedup]
  DEDUP -->|unchanged or duplicate| NOOP[No new revision]
  DEDUP -->|new or changed| REV[(technology_releases + immutable release_revisions + release_facts)]
  REV --> INTAKE{intake_lane}
  INTAKE -->|missing/old date, editorial noise or low-priority routine| SKIP[Skip brief; record pipeline event]
  INTAKE -->|high or standard| QUEUE[enqueue generate-rss-brief or generate-brief]
  QUEUE --> DRAFT[Create tech_briefs draft; copy-length validation]
  DRAFT --> ELIG{AI enabled, eligible and within budget?}
  ELIG -->|yes| AI[analyze official excerpt; structured title, summary, severity, urgency, significance, exact quotes]
  ELIG -->|no| SRC[source_only_fallback]
  AI -->|invalid copy, absent exact quote, timeout or budget failure| SRC
  AI -->|valid low-risk routine and policy passes| PUB[(published)]
  AI -->|consequential and qualified| VERIFY[Second independent AI claim check against same official excerpt]
  AI -->|other nonpublishable draft| SRC
  VERIFY -->|all key claims supported, same severity, exact quotes| PUB
  VERIFY -->|unsupported or unavailable| SRC
  SRC -->|recent, complete source sentences and source-derived headline fit| PUB
  SRC -->|insufficient safe source text or stale| DISC[(discarded; reason logged)]
  PUB --> SUPER[Supersede older published revision of same release]
  PUB --> API[API reads status=published only]
```

### Stored records and their meaning

| Table | Purpose |
|---|---|
| `technology_sources` | Enabled source, adapter, polling interval, next due time, ETag and last error. |
| `source_fetches` | Timestamped fetch status, error, digest and retained bounded response where applicable. |
| `processing_jobs` | Durable jobs for fetch, article, brief, AI analysis and verification; status, priority, retries and lease. |
| `technology_releases` | Stable story identity: canonical URL or stable provider incident key; current content hash, type and source date. |
| `release_revisions` | A source-content version; a changed source produces a new revision. |
| `release_facts` | Retained official excerpt and evidence URL used for drafting and checks. |
| `tech_briefs` | Card copy, state, source link, score and optional intelligence metadata. Only `published` enters readers' feeds. |
| `ai_discovery_runs` / `ai_discovery_candidates` | Search slots, usage, lead URLs and intake outcomes. |
| `ai_budget_months` / `ai_requests` | Shared spend reservations and per-revision AI call audit. |
| `pipeline_events` / `review_audit` | Reasons for automatic holds, skips and source-only publication; human/automatic publication actions. |

A canonical URL identifies the normal feed story, while a hash of title plus excerpt detects changes. Exact duplicate content does not produce a new brief. A changed article creates a new revision. When its new brief publishes, an older published brief for the same release is superseded. Repeated routine changes with an unchanged lead can be suppressed; protected security and breaking-change signals bypass that shortcut.

### Intake is priority, not verified severity

`backend/auto_pipeline.py` requires a valid source date within seven days. Security, incident, deprecation and explicit risk signals take the high lane regardless of numeric source score. Other score ≥80 enters high; selected releases at 72–79 and noteworthy developer AI updates enter standard. Editorial noise and lower routine items are skipped before AI spending. `backend/rss_source.py` derives an initial 0–100 score from title class, terms and age. That is an intake heuristic, **not** a CVSS score or proof of impact.

### The two AI points

1. **Discovery AI** searches for leads. Scheduled runs are 08:00 and 14:00 IST, at most two web calls per run; it does not write final cards. A budget reservation, unique slot and daily/monthly caps bound requests.
2. **Per-story AI** receives up to 4,000 characters of retained official source text. It proposes a short title, 130–510-character summary, implication, action, severity, urgency and change significance. Evidence quotes must be exact substrings of that text and card copy must pass `validate_briefing_copy`. Recent, high-confidence, low-risk routine updates may auto-publish. Consequential security/breaking drafts that qualify receive a second AI call; that checker must support the title, summary, action and severity using exact source quotes. These rules are in `backend/intelligence.py` and `backend/publication_policy.py`. The model does **not** determine final ordering.

If AI is disabled, over budget, fails evidence or copy checks, or fails publication eligibility, the worker attempts `source_only_fallback`. It composes a headline within the 55-character card limit from the official title and uses complete official source sentences. AWS security summaries start at the first CVE sentence. These cards are labelled **Source only**, and their implication explicitly says impact has not been independently assessed. The fallback still requires a recent, usable official excerpt. A card can therefore still be discarded for unsafe or insufficient source information; a long original headline alone no longer causes discard. Unresolved drafts are also revisited after about 30 minutes. Manual review endpoints exist for held items, but normal production publication does not require a human to approve every story.

### Provider incident branch

Official provider status is a separate data path. `GET /v1/service-health` shows the current snapshot directly, including smaller incidents that never become news. The worker scores incident scope and significance via `backend/incident_ranking.py`; qualifying changes create stable incident revisions and may use source-only publication from the official status text. Resolved/status changes can replace earlier revisions. A missing provider response is not treated as a resolution. Not every red status badge appears as a news card.

## 4. Published record to page or mobile card

```mermaid
sequenceDiagram
  participant B as Browser or Flutter client
  participant C as Caddy HTTPS
  participant API as FastAPI api container
  participant DB as PostgreSQL
  B->>C: GET / and web assets (web only)
  C->>API: Static app response
  B->>C: GET /v1/feed?section=trending&period=latest&include_related=true
  Note over B,API: Client sends X-Installation-ID for feed and preferences
  C->>API: Forward request
  API->>DB: Read tech_briefs where status=published, join releases
  DB-->>API: Published cards and source dates
  API->>API: Add topic, importance, editorial score; apply section selector and filters
  API-->>B: JSON items, source links, labels, next_cursor
  B->>B: Render vertical cards, details, source link and navigation
```

The browser's `web/app.js` opens **Trending** by default and requests `/v1/feed` with `section=trending`, the chosen `period`, and `include_related=true`. Flutter uses the same API and renders its own UI. The API does not push a story into an open page; clients request updated lists. Publishing changes DB state, making the card eligible for the next feed request. Caddy terminates HTTPS and forwards to FastAPI. `backend/main.py` maps the published rows to API objects; the client displays source attribution and links to the publisher.

| Page/section | Selection after publication |
|---|---|
| Trending: Latest | Significant published items from the last 3 UTC calendar days first. If sparse, add eligible older items from the preceding 7-day span, labelled Earlier; cap 12 with expanded mode. Ranking uses `editorial_score`, source date, and deduplication of same CVE/headline. |
| Trending: This week / This month | Significant published items from 7/30-day core windows, with bounded older fallback when expanded. |
| Feed | Installation follows, selected topics and role preferences; related stories can fill sparse results and are labelled. |
| AI | Published developer-relevant AI models, coding tools, assistants, agents and MCP stories within 90 days; heuristic relevance and AI-specific ordering. |
| Explore/Search | Published stories matched by keyword or technology. “Most covered technologies” counts published matching stories, not source count or popularity. |
| Health | Current official provider status snapshot, independent of the published news feed. |
| Saved/Alerts | Saved published IDs and recent top-tier published breaking items, scoped by installation ID. |

`backend/feed_selection.py` calculates `importance` from supported severity, official incident metadata or conservative source-derived indicators. `editorial_score` combines impact, broad technology relevance, source/evidence strength, AI-assessed urgency and change significance. Package advisories receive a narrower breadth score if the named package is merely in an ecosystem. Diversity ordering penalizes repeated technologies and topics, especially in Latest's older fallback. AI contributes bounded attributes; deterministic code applies the final selection. A published story may be absent from Trending because it is routine, outside the time window, below the significance threshold, or collapsed with another card, while remaining available through Feed, AI or Search where applicable.

## 5. One concrete story journey

An AWS security bulletin can appear first in the AWS RSS feed or as an official article found by web discovery. The feed path polls `aws-security`; the discovery path first receives an untrusted URL, checks the exact AWS security-bulletin path and fetches the official page. Both paths normalize to a source entry, store its official title/date/text as a revision and fact, and deduplicate by canonical URL. The intake lane protects its security signal and queues `generate-rss-brief`. The worker creates a draft, asks AI for source-backed card copy if enabled and budgeted, then checks exact quotes and card length. A high-impact draft may receive an independent verification call. If that path cannot safely publish, source-only fallback creates a shorter source-derived headline and complete CVE-focused summary. Once status becomes `published`, the API can return the card; Trending may then rank it, while the client renders the card and official source link. The original web-search wording never becomes evidence for that card.

## 6. Operational checkpoints

| Question | Where to inspect |
|---|---|
| Did a source fetch? | `technology_sources` schedule/health, `source_fetches`, `GET /v1/source-health`. |
| Did discovery run and find leads? | `ai_discovery_runs`, `ai_discovery_candidates`, `python -m backend.review_cli discovery-report`. |
| Was a lead duplicated or rejected? | Candidate `intake_status` and `intake_reason`; official registry and article extraction checks. |
| Did an ingested item get a job? | `processing_jobs` with kind, status, attempts, error, lease and priority; `pipeline_events`. |
| Why did AI not publish? | `ai_requests`, brief intelligence, `pipeline_events`, `GET /admin/pipeline-health`, attention/review queue. |
| Is it published but missing from a page? | Confirm `tech_briefs.status='published'`, source date, `importance`, section filter, deduplication and `editorial_score`. |
| Is a provider incident in Health only? | Check status snapshot and `assess_incident`; small incidents need not become news. |

**Important boundary:** a source's publication, an AI-generated draft, an ingested candidate, a published brief and a visible Trending card are five different states. Each stage has its own checks. The source and evidence checks protect factual accuracy; the final feed selectors decide which already-published stories appear on each page.
