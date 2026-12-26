# TechWatch news engine

> **Current-state note (30 November 2026):** Later sections of this guide supersede older descriptions of four tabs, mandatory review, old limits and a discovery pilot. Start with [CURRENT_HANDOFF.md](CURRENT_HANDOFF.md), then verify the current implementation and runtime settings.

This describes the running implementation. [02_CONTENT_ENGINE.md](02_CONTENT_ENGINE.md)
records broader product intent; this guide explains what the code does today.

## Source to screen

```text
official feed or status API → bounded fetch → canonical URL/title dedupe
→ immutable revision + source excerpt → draft → optional AI briefing
→ evidence and publication gate → published event → four feed selectors
→ unread Breaking indicator and per-installation reading state
```

`backend/worker.py` schedules and consumes durable jobs. `backend/engine.py`
owns fetch, dedupe, revisions, jobs, drafts and publication. Parsers live in
`backend/rss_source.py`, `backend/special_sources.py`,
`backend/python_source.py` and `backend/service_health.py`; network bounds are
in `backend/fetcher.py`. [SOURCE_REGISTRY.md](SOURCE_REGISTRY.md) lists sources.

An official feed establishes *who published the item* within the connector's
TLS and host checks. It does not prove a generated claim about blast radius,
affected versions or required action. AI treats source text as data, and
TechWatch checks its proposed claims against retained source excerpts.

## Priority before AI

AI eligibility needs a recent item, at least 100 source characters and no
promotional/community title signal. Security, outage and breaking terms in the
title or first 500 source characters raise **queue priority**; they are not a
final severity judgment. The worker orders second checks, urgent AI drafting,
urgent article/draft work, advisory source polls, ordinary source discovery,
normal article/draft work and routine AI. Fetching a normal source therefore
cannot get stuck behind an existing routine AI backlog.
Jobs have leases, bounded retries and idempotency keys. Quota-paused AI jobs
wait for the UTC reset without using a retry attempt. Four advisory sources
are polled every 10 minutes, other feeds every 30 minutes, and Python release
discovery hourly. Source errors appear in Settings → Source health.

Official provider status is a separate path. Health shows active incidents
directly, even if the related news draft has insufficient evidence. A provider
report of “major” or an AWS regional incident does not by itself prove global
impact. Polling intervals and the Health cache are not delivery guarantees.

## AI, publication and importance

`backend/intelligence.py` sends one bounded official-source excerpt per
eligible revision to `gpt-6-luna`. Its structured result contains a one-screen
title, 2–4 sentence summary, implication, action, severity, confidence,
unknowns and exact source quotes. AI is used to **interpret and summarize**;
it does not re-authenticate an official publisher.

`backend/publication_policy.py` checks freshness, length, uncertainty and
exact source support. A low-risk, supported routine item can publish after
one call. Consequential security, outage and breaking claims get one more AI
call that checks TechWatch's wording and severity against the same source.
If evidence is thin, contradictory or uncertain, the draft stays unpublished.
The second call checks our claims, not whether GitHub or another official
publisher really posted the item. Daily human review is not required for
routine operation; admin correction and withdrawal remain available.

Publication and importance are separate. `backend/feed_selection.py` assigns:

| Tier | Score | Rule |
| --- | ---: | --- |
| Breaking / Critical | 110 | Structured critical severity with a supporting second check, or source-backed editorial/official-status critical verdict |
| High | 85 | Serious security, disruption or breaking change. Keywords alone can reach High, never Breaking. |
| Notable | 70 or 65 | Meaningful medium impact, major/stable release or significant release score |
| Routine | 0 | Relevant to followers but no supported broad importance |

The AI prompt reserves `critical` for a **confirmed widespread outage** or
**active exploitation of a critical vulnerability**. A single-region AWS
issue or a Python advisory with unknown affected versions must keep that scope
explicit. The initial source score can influence order, but cannot promote a
story to Breaking by itself.

Trending considers all published stories, selects recent significant items,
and orders Breaking before High before Notable. It shows at most 20. Freshness,
source score, selected signals and diversity change order only *within* a
tier. Feed selects user topics and follows; roles are the fallback. Your Stack
requires a technology follow. AI filters by subject. A Breaking story can
therefore appear in Trending and the alert indicator without changing the
user's chosen Feed topics.

The top-left controls in Briefs are temporary view filters. Feed can browse
any published topic or technology, including one outside the installation's
follows; the unfiltered Feed still uses onboarding preferences. Your Stack
can narrow to one or more *already followed* technologies; an empty selection
means all follows. Trending uses its top-left control to select Latest, This week, or This month; it has no topic or technology filter. AI filters narrow that section.
These selections stay in client memory for the current page visit, remain when
switching tabs, and reset on reload or reopening the app. They never write
`/v1/preferences`. Permanent changes use Settings (or onboarding). The API
accepts `topic` and repeated `technology` parameters on `/v1/feed`; a Feed
view filter bypasses the normal preference inclusion gate, while the Stack
endpoint intersects its technology filter with saved follows.

## Reading and alerts

`GET /v1/alerts` exposes recent published Breaking items for three days, with
up to three items returned and a total unread count. `story_engagement`
stores `seen_at`, `read_at` and `dismissed_at` for each installation/event.
Four seconds of visible card time records *seen*. Swiping away does not clear
the alert. Opening Impact & actions or the original source records *read*;
the user can also dismiss the alert explicitly. The small header indicator
opens the story in Trending without inserting a duplicate tile or using
summary space. A later materially changed revision becomes a new event.

This is **in-app only**. There is no push delivery, account sync or cross-device
read state. The installation ID is in browser local storage. `DELETE /v1/me`
removes its preferences, bookmarks and reading state.

## AI billing and excerpt strategy

One source revision is one AI unit. The model receives at most 4,000 source
characters, not a whole day's RSS collection. The request also includes the
title, URL, instructions and strict output schema. Draft output is capped at
1,000 tokens; the optional second check at 450. Sending all news in one call
would mix events, delay urgent items and make retries and evidence attribution
harder. Chunking every article would add calls and repeat context. The pilot
uses bounded excerpts; if important facts are outside the excerpt, the draft
must be held. A future connector may select relevant paragraphs before the
4,000-character cap.

The app uses `store: false` and disables reasoning. It allows 100 calls per UTC
day, with at most 30 routine calls, and a fixed $5 monthly **app ledger** cap.
It reserves an estimated ceiling before each call. At a limit, even important
jobs wait. A draft older than the seven-day auto-publication window stays
unpublished. The provider's bill and limits are authoritative, so configure
a provider-side spending limit separately.

As checked against [OpenAI Standard pricing](https://developers.openai.com/api/docs/pricing)
on 2026-11-13, Luna costs $0.10 per million uncached input tokens and $0.50
per million output tokens; cached reads cost $0.01 per million input tokens.
The [prompt caching guide](https://developers.openai.com/api/docs/guides/prompt-caching)
lists a 1.25× charge for a 30-minute cache write. The ledger conservatively
charges input at $0.125 per million tokens, so cached reads are generally
overestimated. A 1,000-input/300-output call is about $0.00025 at uncached
Standard rates or $0.000275 in the ledger. One hundred such calls every day for
30 days are roughly $0.75–$0.83; actual token mix and provider billing vary.
Batch processing has a longer turnaround and is not used for urgent news.

Inspect usage with `docker compose -f compose.prod.yaml exec -T worker
python -m backend.review_cli ai-usage`. Prompt/schema changes need new
idempotency versions in `backend/ai_budget.py`. Change caps and prices there
after checking actual usage; update this guide at the same time.

## File map and change checks

| Change | Files | Verify |
| --- | --- | --- |
| Sources and parsing | `backend/rss_source.py`, `backend/special_sources.py`, `backend/python_source.py` | Parser tests, Source health |
| Polling, queue, dedupe, publication transitions | `backend/engine.py`, `backend/worker.py`, `migrations/008_job_priority.sql`, `migrations/010_discovery_priority.sql` | `tests/test_engine.py`, worker logs |
| AI prompt/schema/eligibility | `backend/intelligence.py` | AI and quote tests |
| Auto-publication evidence gates | `backend/publication_policy.py` | Positive and negative gate tests |
| Breaking/High/Notable ranking | `backend/feed_selection.py` | `tests/test_feed_selection.py` |
| API and reading state | `backend/main.py`, `migrations/009_story_engagement.sql` | API tests |
| Header alert and swipe UI | `web/app.js`, `web/breaking-alert.css` | Mobile browser preview |
| AI model, daily/monthly limits, ledger | `backend/ai_budget.py` | Budget tests and `ai-usage` |

Run `.venv/bin/python -m pytest -q` and `node --check web/app.js`. After a
deployment, check `/health`, Trending, `/v1/alerts`, worker status, Source
health and the AI ledger.

### Trending period ranking

The clients request `period=latest`, `week`, or `month` for Trending. These are rolling UTC calendar-date windows of 3, 7 and 30 days, respectively. Published significant stories receive a deterministic `editorial_score` (version 1): severity-derived impact (35 points), a curated broad-technology category (25), AI-assessed urgency (15), source verification (15), and AI-assessed significance of the change (10). Older briefs lack the new AI signals and receive zero for them; this is a conservative fallback, not a retrospective reassessment. Global GitHub package advisories receive the broad-technology weight only when the technology itself is named in the title, because an ecosystem package is not necessarily the underlying platform. Latest ranks published significant stories from the last three UTC dates first. Latest is capped at 12 stories and fills only from the preceding seven UTC dates, excluding older narrow package advisories. Week uses a 14-day outer limit; month can draw from up to 90 days. Stories outside the selected period carry an Earlier label and source date. No guarantee is made if insufficient qualifying stories exist. Clients request include_related=true to receive these expanded period fallbacks and labelled related stories in sparse Feed, AI and Your Stack views; explicit filters remain exact. Older clients receive the previous period windows and no related additions. Same-technology stories with a shared CVE and identical normalized headlines are collapsed within a result. Pagination is applied after ranking and filtering.

The AI supplies urgency and change significance during normal source-backed drafting; it does not choose the final order. Their assessment is not independent proof of exploitation or reach, and the existing publication and evidence gates remain in force. Reach categories are curated, not measured user counts. See `python -m backend.review_cli attention` for recent high-impact unpublished drafts and a general hold reason; it is an operator queue, not an automatic alert. Operators can apply a score override with a reason, expiry within 30 days, and an exact source quote through the authenticated review API or local review CLI; this does not bypass publication checks.

### Automated intake and bounded processing

When `AUTOMATED_PIPELINE=1`, fresh discoveries are classified before a briefing job is created. Security, incident, deprecation and risk signals are protected regardless of score. Other items scoring at least 80 enter the high lane; release announcements scoring 72–79 enter the selective lane; other items, including 70–71, are skipped. Source dates must be at most seven days old by UTC date, with older records retained as source history but not sent into the live AI queue. This is an initial priority, not a verified severity or popularity score. No automated historical replay is configured.

An unchanged lead on a non-security revision is suppressed only when that source already has a published briefing. High-priority and material security changes are not deduplicated by this rule. When AI is unavailable, budget-limited, fails or fails verification, the pipeline may publish the exact original source headline and complete source sentences as a labelled source-only update. If that is not possible within safe bounds, it marks the draft discarded and records a warning. No unverified AI claims are published. Drafts waiting over 30 minutes are resolved similarly; queued AI jobs are cancelled, and in-flight results cannot overwrite an already resolved draft. Routine lower-impact incidents remain in Health; a major provider incident may get a source-only briefing when suitable source text exists.

`docker compose -f compose.prod.yaml exec -T worker python -m backend.review_cli pipeline-health` reports pending/failed jobs, current drafts and recent pipeline events. Warnings are also written to the worker log. These are operator-visible diagnostics, not push or email alerts. `pipeline_events` retains 30 days of metadata. The existing quota remains 100 total calls per UTC day, at most 30 routine calls and a $5 monthly app-ledger cap. To disable the automated pipeline, set `AUTOMATED_PIPELINE` to `0` in the Compose service environment and recreate the services.

### Merged personalized Feed

The current mobile clients show Trending, Feed and AI, opening on Trending. The Feed requests `section=stack&personalized_feed=true`: published updates matching followed technologies come first, followed by explicitly labelled topic and role matches. If fewer than 30 are available, labelled related developer stories can fill the gap. Explicit technology filters remain exact and do not change followed preferences. The legacy `section=feed` and `section=stack` behavior remains available to older clients.

### AI web discovery and automatic intake

The discovery service searches twice daily at 08:00 and 14:00 IST (02:30 and 08:30 UTC), within a 90-minute startup window, with a 48-hour lookback and two topic-focused web searches per run. Search output is an untrusted lead. Only article paths on explicitly registered official publisher hosts in `backend/discovery_intake.py` can enter the intake. The bounded fetcher rechecks HTTPS, public DNS, redirects and response size. The article's own headline, publication date and text are extracted; AI-provided claims and dates are not published. Fresh source-backed candidates then use the existing deduplication, intake threshold, queue, AI analysis, evidence gates and source-only fallback. Unsupported sites, missing dates and thin content are rejected, so web search does not guarantee coverage of every publisher. The discovery report shows statuses and reasons: `docker compose -f compose.prod.yaml exec -T worker python -m backend.review_cli discovery-report`.

The request sets a two-tool-call limit, but the provider may return multiple web-search output items; each is conservatively charged as a search call. The discovery allocation is $3 monthly within the shared $5 app ledger. It conservatively reserves $0.20 per run, counts towards the 100 daily call ceiling and leaves five calls for processing. Unknown usage is charged at the reserved amount. The discovery report includes per-run candidate, intake and publication yield. Provider charges are authoritative.

Requests carry `techwatch_job` metadata with `web_discovery` or `news_processing`, but metadata does not guarantee a usage-dashboard filter and responses use `store: false`. Optionally set `OPENAI_DISCOVERY_API_KEY` to a separate tracked key in the same OpenAI project to distinguish discovery by key in the OpenAI usage console; otherwise the existing key is used. Never commit keys. Provider billing and spending settings are separate from the app ledger.

### Developer AI coverage

The AI section selects published stories from the last 90 days whose title is about an AI model, coding assistant, agent or MCP developer tool and whose subject or source-backed summary relates to developer use. It ranks direct developer launches and technical updates ahead of weaker matches, and does not pad the AI section with unrelated general news. It can therefore contain fewer than 30 stories. This selection is heuristic, not a guarantee of relevance. Security releases retain their Security topic even when they also appear in AI.

Fresh, source-backed AI model launches, availability, developer integrations and security changes can enter the normal intake as a selective lane even if the generic release score is low. The worker reconsiders a bounded set of fresh, previously skipped AI updates when it starts. GitHub MCP Server and NVIDIA OpenShell stable release feeds are monitored. Scheduled discovery alternates broad developer news with focused developer AI searches. The Google Cloud blog and Claude's official article host are allowed for discovery; each candidate still requires a recognized official source, usable source text and date, and the normal publication gates. Provider announcements can be omitted if source extraction or verification fails.

### Significant outages as news

Health continues to show the monitored providers' active incidents. The separate news gate admits an official status report only when it describes a significant disruption, has lasted at least 30 minutes, establishes broad regional or global scope, and carries provider major/critical impact (or explicitly reports global scope when the provider has not supplied an impact level). Explicitly small-customer incidents are excluded. These are conservative text-based heuristics, not measured audience or proof of worldwide impact. Broad regional events score 75 (Notable); global or multi-region events score 90 (High). Provider severity alone never makes an event Breaking. The source-backed description retains stated scope, known cause and resolution, without guessing reach.

Active status is still refreshed every five minutes. Separately, recent resolved Statuspage incidents are checked in a background thread about every 15 minutes so monitoring cannot stall the primary worker, and qualifying resolved incidents can remain as dated news. Only provider histories with Statuspage's supported incident API are included in this resolved-history sweep; other adapters continue to supply active status. Each incident uses a stable provider incident ID and one current published briefing. A later resolution replaces its earlier briefing; unavailable providers are not treated as resolved. If later official information does not meet the gate, a prior published briefing can be superseded. Significant incident stories can appear in Trending and are surfaced after the first five followed items in the personalized Feed, labelled as related when the reader does not follow the provider/topic. Small incidents remain in Health and are not promoted just to fill the feed.
