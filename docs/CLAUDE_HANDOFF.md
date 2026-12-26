# TechWatch: handoff for Claude Code

Prepared 26 December 2026, Asia/Kolkata. This is a starting point for a new Claude session, not a live-status report. Verify dates, runtime state, and current user instructions before acting. More detailed and dated history is in `docs/CURRENT_HANDOFF.md`; later dated entries supersede earlier ones where they conflict. Never put secrets in this file.

## Start here

1. Work in `/home/vikas/Desktop/tech-news` and read `AGENTS.md` and `docs/CURRENT_HANDOFF.md`.
2. Inspect `git status --short` before changing anything. The working tree contains substantial existing uncommitted and untracked work; preserve it. As observed at handoff, the branch is `main` and HEAD is `53354ae`, but both the working tree and production contain substantial later work. Do not use reset, clean, force-push, or overwrite unrelated changes.
3. Read only additional code and documentation relevant to the user's next task. Wait for that task; do not automatically deploy or resume work merely because it appears below.
4. For web or Flutter UI changes, read and apply `.codex/skills/techwatch-ui-parity/SKILL.md` and consult `docs/native-web-parity-handoff.md`. The approved mobile web interface is the Flutter visual reference.
5. Protect production data and credentials. Do not print, paste, commit, or ask the user to send keys. Do not delete production data or take unsolicited database backups. Verify production state before modifying it. Ask before destructive or irreversible operations unless already authorized.

## Product and user priorities

TechWatch is a mobile-first developer technology-news application. The user wants genuinely important, understandable and source-grounded news about software engineering, AI, security, cloud, developer tools, releases and consequential outages. A large volume of irrelevant stories is not an acceptable substitute for relevance; likewise, the user is concerned about too few useful stories.

The key sections are **Trending | Feed | AI**, with Trending as default; the bottom navigation includes Briefs, Explore, Health, and Saved. Trending and AI offer Latest, This week, and This month views. Feed prioritizes followed technologies and can include labelled related stories. Health has provider status. Ranking is not simply an AI-generated ordering: inspect `backend/feed_selection.py`, `backend/ai_editorial.py`, and the relevant endpoint before describing live ranking or changing it. Snapshot counts and positions from prior sessions are not permanent guarantees.

The user especially cares about:

- Complete, compact headlines; no cut-off version-only titles.
- Plain-language, informative descriptions that explain what changed, who or what is affected, and source-supported implications or actions. Avoid padding or inventing facts to satisfy a word count.
- A compact source/read-more link at the lower left, below the description, with content that does not collide with it. Responsive layout must work on small phones. Existing web behavior can scroll longer content; visual device validation remains important.
- No required human review or approval for routine news publication. AI can draft, repair and independently verify where eligible; fallback and terminal outcomes must be transparent. A `review_required` state can occur transiently during processing, but should not become an unattended manual queue. Do not publish unsupported claims just to keep a story moving.
- AI may be used generously to improve editorial quality, but track actual provider and cost. The user previously preferred AWS Bedrock and expected AWS credits to cover it; that migration was blocked. Since a new OpenAI key was installed, production has used OpenAI instead. Verify before changing provider or promising credit coverage.
- Work should be carried through to a tested outcome, and deployment should be explicit and verified when requested or otherwise clearly authorized. Distinguish local changes, deployed web/API, and installed mobile builds.

## Architecture and files

The app uses a Python/FastAPI backend, PostgreSQL, Docker Compose, web frontend, and Flutter mobile source. The news pipeline includes official RSS, source-specific fetchers/advisories, provider incidents, and scheduled AI web discovery. Incoming leads need source validation and deduplication; intake uses deterministic lanes/scores, followed by AI drafting where configured, publication gates, fallback and feed ranking. AI does not independently rank or rewrite every item; source-only items exist.

- `docs/NEWS_PIPELINE_HLD.md`: detailed architecture and story flow; check it against current code.
- `docs/ENGINE_GUIDE.md`, `docs/SOURCE_REGISTRY.md`: pipeline and sources.
- `backend/engine.py`, `backend/worker.py`, `backend/rss_source.py`, `backend/special_sources.py`: ingestion, processing, enrichment, jobs.
- `backend/intelligence.py`, `backend/publication_policy.py`, `backend/briefing_copy.py`, `backend/ai_budget.py`: AI, factual/publication gates, copy limits and budget ledger.
- `backend/ai_discovery.py`, `backend/discovery_intake.py`, `backend/auto_pipeline.py`: AI discovery, intake and prioritization.
- `backend/historical_refresh.py`, `backend/editorial_quality.py`: existing published-card refresh and read-only quality audit.
- `backend/main.py`, `backend/feed_selection.py`: API and feed selection/ranking.
- `web/`: mobile web. `mobile/`: Flutter Android/iOS source. Check current code rather than relying on older visual or navigation descriptions.
- `docs/NEWS_DESCRIPTION_QUALITY_PLAN.md`, `docs/AI_EDITORIAL_PIPELINE_PLAN.md`: background plans; not every proposed item is implemented.

AI-first editorial scoring/grouping across sources and the full envisioned pipeline remain incomplete. Do not claim they are already implemented. The user historically wanted discovery twice daily at 08:00 and 14:00 IST; last documented configuration used up to two focused web searches per run, but verify schedule and actual yield before making claims.

## Production and deployment

- User-facing site: `https://techwatch.vediho.com/`; an older domain is `https://techwatch.zivantaai.com/`. Check the requested domain and current endpoint.
- Last known deployment: AWS EC2 instance `i-0afa5311a28d6d635`, app directory `/opt/techwatch`, Docker Compose `compose.prod.yaml`, region `ap-south-1`; deployments have used AWS SSM and a deploy bucket. These are historical observations, not a substitute for verifying the current environment. See `DEPLOYMENT.md` and recent `docs/CURRENT_HANDOFF.md` entries.
- Local and production files can differ. In particular, the local `backend/intelligence.py` contains unvalidated Bedrock integration. Previous production changes staged the current live file and applied only reviewed prompt changes; do not blindly deploy the full local file or replace `.env`.
- The user supplied a new OpenAI key via AWS SSM SecureString on 24 December; it was loaded into production without disclosing the value. Never display the parameter value or print the environment. OpenAI usage is billed separately from AWS credits.
- Bedrock model access had previously failed with `INVALID_PAYMENT_INSTRUMENT` / `NOT_AUTHORIZED` and zero quota; user had an AWS payment/Marketplace issue and changing credit balances. These were historical findings. Do not switch or claim free-credit coverage without fresh account access, minimal inference, quota and billing verification.
- Production web/API deploys do not update installed Android/iOS apps. Prior Flutter source changes need a fresh build and device installation to reach users.

## Latest editorial rules and backfill

As deployed on 25 December, production Compose enables `EDITORIAL_ENFORCE_MIN_WORDS=1`. For new cards the rule requires at least 35 words and a complete title of no more than nine words and 55 characters; the AI prompt aims for 45–65 summary words and up to 50 headline characters. The summary cap is 510 characters. These are content limits, not a guarantee that every phone's whitespace will be perfectly filled. A real draft must also pass applicable source, evidence and publication checks.

The automated pipeline can repair some failed drafts, use an independent AI check for eligible source-rich drafts, or publish a suitable source-only fallback. When these are not safe or possible it records `not_published` instead of awaiting a human. Existing published versions are preserved where applicable. A later source revision may be processed again. Some posts cannot be expanded truthfully from sparse sources; do not misrepresent them as fixed.

The Kubernetes `kuberc` screenshot example was reprocessed from its official article and published with a six-word title and a 64-word summary; it had been manually source-checked after the automated gate held it. It did not appear in a sampled Trending This Week result after its importance changed. Earlier Linux kernel screenshot examples were enriched with actual changelog text, AI drafted and published. These are examples, not proof all cards are fixed.

`backend/historical_refresh.py` handles older published cards using retained source excerpts, a recorded AI draft/optional repair and a separate source-quote verifier. It leaves existing copy intact on failure, excludes human-edited cards, does not fetch richer source material, and does not automatically retry already-attempted revisions, including an attempt interrupted after drafting. A systemd timer `techwatch-historical-refresh.timer` was installed on production for daily 00:15 UTC (05:45 IST), processing up to 30 source-backed candidates per run. It shares the normal daily routine quota and monthly budget with new news. Check `systemctl list-timers techwatch-historical-refresh.timer`, its journal, worker health, the AI ledger, and database audit read-only before drawing conclusions.

At the 25 December initial-sweep snapshot: 27 cards were updated; 20 failed verification, 19 had provider/validation errors, and six lacked source material. The run stopped at the daily AI-call limit. A near-final audit showed 357 of 709 published descriptions under 35 words and 324 unattempted candidates, including sparse-source items. The internal monthly ledger showed about $2.775 of a $5 cap spent. These figures and timer results are stale immediately after the snapshot: recheck. Historical-refresh work and ordinary news compete for quota; monitor for starvation. Do not claim all legacy cards now meet the rule.

## Verification

- Last full backend run for the historical-refresh change: `.venv/bin/python -m pytest -q` — 135 passed on 25 December. `git diff --check` passed and the live `/health` returned `ok: true`. This is not a current release certification; rerun appropriate checks after changes.
- Flutter: `cd mobile && /home/vikas/.local/opt/flutter/bin/flutter analyze --no-pub && /home/vikas/.local/opt/flutter/bin/flutter test --no-pub`, if those tools/dependencies are still installed. Web swipe test: `node --test tests/web_section_swipe.test.cjs`, when relevant. Inspect current project instructions before builds.
- Android preview and iOS handoffs are dated. No iOS signing, TestFlight, or App Store approval is established; refer to `docs/IOS_MAC_HANDOFF.md` and `docs/IOS_RELEASE_READINESS.md` for current known gaps.

## Claude Remote Control

The user explicitly authorized trusting `/home/vikas/Desktop/tech-news` in Claude Code. The folder was marked trusted in the local Claude configuration; Codex and Claude keep separate trust settings. A Claude Remote Control session named TechWatch was started and reported connected after one reconnect. This runs work on the user's local computer; it is not proof of a separate cloud-hosted workspace. Remote Control requires the computer and session to remain running. The previous terminal may still show an old trust prompt; avoid killing unrelated sessions. Do not assume that session or connection remains active without checking.
