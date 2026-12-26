# Proposed AI editorial pipeline and cost review

Prepared 4 December 2026. **Proposal for approval; not implemented.** Costs are estimates in USD, before tax and credits. Account-level provider invoices and AWS credit eligibility are authoritative. The proposal preserves existing app data and existing UI; changes to either mobile interface require the TechWatch UI parity skill.

## Goal and recommendation

Choose useful software engineering news before writing the card, group reports that describe the same event, and publish clear source-backed copy. Use a staged Bedrock pilot for editorial work, with the existing OpenAI discovery service retained initially so search continues while AWS search access and prices are verified. Start with GPT-6 Luna on Bedrock because the current app already uses that model; evaluate a stronger model on the same data before selecting it. A model change alone does not ensure better editorial judgment.

```mermaid
flowchart TD
 A[Official feeds, pages, advisories and web discovery] --> B[Extract official text and date; exact deduplication]
 B --> C[AI assessment: relevance, significance, scope, urgency, topic and reason]
 C --> D[Candidate grouping using source IDs and evidence-backed AI proposals]
 D --> E[Editorial selection for Trending, personalized Feed and AI]
 E --> F[AI writes complete title and clear summary]
 F --> G[Validate source claims, length and readability]
 G -->|correctable error| H[Bounded AI repair and recheck]
 H --> G
 G -->|supported| I[Published story with source links and versioned scores]
 G -->|insufficient evidence| J[Re-fetch or hold with recorded reason]
 I --> K[Page-specific ranking, freshness and diversity]
```

## Current measured baseline

Read-only production ledger query, complete UTC dates December 1–3. Records are internal estimates, not an invoice. Calls count requests, including failures; missing usage is charged conservatively, and daily revisions can include changes to existing releases.

| Day UTC | Source revisions | Draft and verification AI calls | Web discovery runs / recorded tool calls | Internal estimated AI spend |
|---|---:|---:|---:|---:|
| Dec 1 | 247 | 98 | 2 / 5 | $0.0941 |
| Dec 2 | 225 | 92 | 2 / 6 | $0.1009 |
| Dec 3 | 161 | 49 | 2 / 6 | $0.0786 |
| **Three-day total** | **633** | **239** | **6 / 17** | **$0.2736** |

The 30-day extrapolation is **$2.74/month** if usage and outcomes resemble these three days; this is not a billing forecast. The separate web-discovery ledger accounted for $0.1888 of the $0.2736. The ledger charges $0.01 per recorded search tool call plus token estimates; scheduled runs requested at most two tool calls, yet the returned output counted 5–6 search-call items per day across two runs. Confirm provider billing semantics rather than assuming output-item count equals billable searches. The current internal cap is $5/month shared, with a $2 discovery allocation and 300 total / 150 routine AI calls per UTC day. The recent increase to those call limits does not raise the shared monthly cap. Current costs are paid to OpenAI; Bedrock credits do not automatically apply to them.

The prior live sample found 84 source-only versus 25 AI-evidence cards among 110 recent published records, plus one provider-status card. Reasons included quote mismatch, incomplete responses, publication eligibility, HTTP errors and call limits. A separately budgeted repair retry for quote and length errors has since been deployed, but its impact is not yet measured.

## Proposed implementation

### 1. Normalize source content

Continue the existing official feeds, status monitoring and web discovery, with safe HTTPS fetching and the official article registry. Preserve source URL, source date, timestamp, content hash and a sufficiently complete excerpt. Deduplicate identical URLs and revisions; retain every distinct source attached to an event. Assess all fresh, usable candidates after a light noise filter, including candidates currently skipped by the title score. Do not use unverified AI search snippets as source facts.

### 2. Assess before selecting

Add a versioned `editorial_assessments` record keyed to the exact source revision and model/prompt version. For each candidate, return structured relevance, significance, breadth, urgency and novelty scores, topic, intended audience, confidence, evidence spans, reasons and uncertainty. Use source text and explicit scoring rubrics; do not infer actual adoption or exploitation. Keep security incident protection independent of a low model score. Treat missing/thin evidence as unknown and re-fetch when possible.

Initial scoring weights and publication thresholds are **pilot parameters**, not guaranteed values. Calibrate them on labeled examples rather than publishing arbitrary AI numbers as truth. Include a disagreement and uncertainty queue for analysis; do not require an editor for every story.

### 3. Group related reports safely

Generate possible groups using shared canonical URL, CVE, vendor/product, date and title similarity. Ask AI to compare plausible pairs against their source text and state whether they describe the same event. Require matching specific event identifiers and support; do not group distinct CVEs or product changes solely because they share a vendor. Persist group membership, model version, confidence and source links. Unknown matches remain separate. Grouping must be reversible and update when sources or events change.

### 4. Select and write

Select high-importance, recent groups for Trending; allow relevant niche stories for a user's followed stack; select developer-oriented AI stories for AI. Account for topic/vendor diversity without hiding a critical event. No guaranteed quota or fabricated filler.

For selected groups, draft a complete headline and a brief readable explanation of what changed, who is affected, why it matters and what action is supported. Ask for plain language and explain necessary jargon. Record claim-to-source links. Validate factual support, dates, identity, readability and existing card limits. For formatting or exact-quote errors, make a bounded repair request and repeat all relevant checks. Retry extraction when content is insufficient; hold unsupported claims rather than fabricate. A clearly labeled source-only fallback remains available when safe.

### 5. Publish and deliver

Persist a canonical event, assessment, source evidence, approved card version, state and timestamps. Maintain explicit states for assessed, grouped, selected, drafting, validation, published, held and superseded. Publish only after validation, then rank on each page using the assessment, freshness, interests and diversity. Preserve search, bookmarks and existing links during migration; do not delete old records. Store model, prompt and scoring versions to permit audit and rollback.

### 6. Bedrock and accounting

Add a provider interface for structured assessment, drafting and claim checking. Integrate Bedrock with IAM role credentials, no static keys, per-stage model and region settings, timeout/retry rules, structured-output validation and usage records. The currently observed EC2 role did not have Bedrock inference permissions. Verify approved model/profile access, region, quotas, IAM permissions, credit terms and actual prices in the user's AWS account. AWS documents Bedrock Web Search only in supported regions and with additional tool permissions: https://docs.aws.amazon.com/bedrock/latest/userguide/web-search.html. Our host is in ap-south-1, so validate the actual supported source region and permitted cross-region processing; do not assume Mumbai availability.

Keep the existing OpenAI discovery calls during the pilot. Bedrock Web Search can replace them after account/region access, actual per-call rates, fetch behavior, citations and cost attribution are verified. Use source URLs only as leads and fetch official pages independently. Implement a provider-specific budget ledger from confirmed rates; separate OpenAI and Bedrock costs, stage, requests, retries and tool actions. A local cap is an application safeguard, not an AWS invoice cap. Add AWS Budgets alerts and verified service quotas, with a practical daily limit and a pause/rollback switch.

## Cost assumptions and reproducible calculation

The following **planning workload is illustrative**, not measured token usage: 200 candidates/day assessed, 70 drafted, 20 verified, 15 repaired, and 20 grouping comparisons. No cache, batch discount, tax, infrastructure change, embeddings, human review or hidden tool fees are assumed. At standard short-context GPT-6 Luna input $0.10 and output $0.50 per 1 million tokens on OpenAI, and the same published Bedrock Global cross-region rates, the per-stage model estimates are:

| Stage | Calls/day | Input / output tokens per call | 30-day model cost |
|---|---:|---:|---:|
| Assessment | 200 | 1,500 / 250 | $1.65 |
| Group comparisons | 20 | 2,000 / 300 | $0.21 |
| Card writing | 70 | 2,500 / 600 | $1.16 |
| Verification | 20 | 2,500 / 350 | $0.26 |
| Repairs | 15 | 2,500 / 600 | $0.25 |
| **Model total** | **325** | **602,500 input + 114,000 output per day** | **$3.52/month** |

Formula: `30 × (602,500 × $0.10/1,000,000 + 114,000 × $0.50/1,000,000) = $3.5175`. Rounding is per row. Assumptions must be tested on real responses; a candidate can require more than one source, grouping pairs may grow quickly, and stronger models can cost much more. The proposed workload exceeds today's 300-call/day ceiling and would require new, explicit stage-level limits and a reviewed cap change. The current $5 total cap would be too tight for this workload plus discovery.

### Side-by-side monthly scenarios

| Setup | Draft/assessment model estimate | Search and discovery | Combined estimate |
|---|---:|---:|---:|
| Current setup, three-day extrapolation | Included below | Included below | **$2.74**, internal ledger estimate |
| Proposed: Bedrock Global Luna editorial + existing OpenAI discovery | $3.52 | ~$1.96 at 6 recorded OpenAI search calls/day plus roughly 43k input and 1.8k output tokens/day | **~$5.47/month** |
| Proposed, 3× all candidate/comparison/draft/verify/repair volumes + same OpenAI discovery | $10.55 | ~$1.96 | **~$12.51/month** |
| Proposed: Bedrock editorial + Bedrock discovery | $3.52 | **Not yet priced** | **$3.52 + Bedrock search/fetch and discovery tokens** |

The OpenAI search line assumes 180 billable calls × $0.01 = $1.80 plus 30 × (43,000 × $0.10 + 1,800 × $0.50) / 1,000,000 = $0.156. $5.47 is $3.5175 + $1.956. Actual search actions and billing must be reconciled; actual run output previously exceeded the intended two calls. The 3× scenario scales every editorial stage and token count proportionally while holding discovery fixed; actual scaling can differ. AWS’s public pricing page did not expose a verified numerical Bedrock Web Search rate in the retrieved content, so no Bedrock all-in estimate is claimed.

Provider prices and sources checked 4 December 2026: [OpenAI GPT-6 Luna](https://developers.openai.com/api/docs/models/gpt-6-luna), [OpenAI API pricing](https://developers.openai.com/api/docs/pricing), [AWS GPT-6 Luna model and regional prices](https://docs.aws.amazon.com/bedrock/latest/userguide/model-card-openai-gpt-6-luna.html), and [AWS Bedrock pricing](https://aws.amazon.com/bedrock/pricing/). Bedrock in-region/US geographic Luna rates in the cited AWS model card are $0.11 input / $0.55 output per million, 10% above Global; confirm profile availability and region. Credits may have eligibility and expiry conditions and are not assumed to cover every charge.

A provisional cap for the normal pilot could be **$15/month combined estimated AI spend**, with a lower daily ceiling and alerts; this is a proposal requiring approval, not a provider billing guarantee. If real costs or volume exceed assumptions, pause optional evaluation/grouping before exhausting the allowance needed for important security coverage. Estimates exclude the time-limited shadow comparison, which runs both old and new processes and therefore costs extra.

## Validation, rollout and rollback

1. **Baseline and labeled evaluation:** sample at least 100 recent source revisions, including relevant security, AI, cloud, languages, narrow package advisories, duplicate events, misleading source titles, stale and thin sources. Have a person label relevance, factual support, grouping and plain-language readability; record current ranking and source-only rate. Include examples the user finds good and bad.
2. **Offline replay:** run the proposed scorer, grouping and writing against retained official sources. Compare per-stage cost, publish yield, top-20 relevance, duplicate/incorrect-merge rate, unsupported claims, readability and repair rate. Include security recall and examples where a low score hides an important story. Calibrate thresholds and model choice.
3. **Shadow mode:** write new assessments, groups and would-be cards to separate records for several days while the current pipeline continues controlling publication. Measure marginal AI cost independently. Inspect side-by-side results; do not automatically overwrite existing cards, bookmarks or human edits.
4. **Small rollout:** route a limited percentage or narrow source set to the new publication path only after the agreed evaluation passes, checking evidence and source links. Monitor freshness, latency, queue depth, job failures, AI failures, source-only rate, output quality, incorrect groupings, token usage and daily/monthly spending.
5. **Expand or roll back:** feature flags select the old flow without deleting records. Pause new calls and restore old selection on factual errors, unsafe merges, stalled processing or spend above cap. Keep audit records and preserve user data.

Before production cutover, agree measurable acceptance thresholds with the user after seeing baseline labels. Suggested initial gates for discussion: zero unsupported material claims in reviewed published samples; no unsafe grouping in reviewed cases; improved top-20 relevance and readability against the old flow; no regression in recall for labeled important security stories; and measured spending within the approved cap. These are review gates, not guarantees about future stories.

## Decisions for review

- Approve or adjust the proposed **$15/month combined estimated cap**, with a smaller separate budget for a limited shadow evaluation. Verify credit scope and provider bills first.
- Approve the hybrid pilot: Bedrock Luna for editorial assessment/writing and existing OpenAI web discovery until Bedrock search pricing and access are confirmed.
- Choose how to label an initial evaluation set and inspect side-by-side examples. The system should not switch the ranking solely because an AI score exists.
