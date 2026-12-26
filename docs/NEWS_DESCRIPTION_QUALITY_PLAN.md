# News description quality: implementation and rollout

## Reader-facing standard

Every published news description should normally contain at least 35 words, with a target of 45–70 words where the source supports them. The existing card has a 510-character summary budget, so the target is guidance rather than a promise that every 70-word summary fits. A short, complete, informative title identifies the subject and change; it must not be cut mid-sentence merely to meet a number.

The description should make the news understandable without opening the source:

1. **What happened:** name the organization/product and the actual change, incident or security issue.
2. **Who or what is affected:** include relevant users, products, versions, platforms, regions or availability when the source states them.
3. **Why it matters and what to do:** explain a source-supported implication or available fix, next step or limitation. State material unknowns instead of guessing.

Use plain language and explain a technical term when space and source evidence permit. The visible summary should contain context; the separate impact and action fields supplement it, not act as substitutes. Do not force unsupported impacts, pad with generic advice or present vendor claims as independently established facts. A word count is only a floor, not a quality test.

## Source-to-publication design

1. Fetch the canonical allowlisted article or structured advisory for each selected story. Extract the substantive body and structured details (affected and patched versions for advisories; status and scope for incidents), retain provenance, and distinguish missing data from a negative claim. Avoid treating marketing leads, list navigation and package names as substantive explanation. Respect timeouts, size limits and source-specific parsers.
2. Ask the configured, budgeted AI provider for a concise title, 35+ word summary, impact and action using only retained source facts. Require evidence covering every material claim, not merely one quote supporting the opening sentence. Use a second check where risk requires it. Model output, sources and URLs are untrusted inputs; never let them alter instructions. Repair a failed draft with bounded retry and record cost and reason.
3. Validate word and character limits, a complete title, required copy and source support at **every** publication route, including auto-publish, fallback, editor approval and re-publication. An automatic extract can be used only when it is readable, complete and actually explains the story; word count by itself must not qualify it. Hold insufficient-source drafts for enrichment, not discard them for length or invent filler.
4. Keep urgent incidents and security updates visible in the existing Health/status experience while their news descriptions are enriched. Do not label a short status update as a complete news article or suppress an existing, accurate alert because a longer revision is unavailable. Track the age and state of held stories so the rule does not silently stop news.
5. Review layout on narrow and tall mobile web screens and Flutter; summaries must be readable in full without clipping, and scrolling/gestures must remain usable. Release the native build separately.

## Existing stories and rollout

- Inventory current published descriptions by word count, age, source and importance; retain the original brief until a replacement is validated. Preserve saved links, revision history and audit records.
- Start with current feed candidates and important advisories, then process the rest in bounded batches. Fetch their official source afresh, generate and verify a replacement, and publish it atomically only when it meets the standard. Re-fetch failures and insufficient evidence remain visible in a report for retry; never fabricate or silently delete stories.
- First deploy source enrichment and a **shadow** quality check; measure pass, hold and failure counts by source and incident type. Test prompt quality against a fixed, diverse set of source-backed examples, including thin sources, long package names, security, AI launches and outages. Review examples for accuracy, readability and measurable feed impact.
- Enable the hard gate for new news once extraction, provider access, coverage, retries and urgent-status handling are demonstrated. Then decide how to transition older articles based on measured coverage, rather than hiding a large fraction of the feed at once. The desired end state is that every article shown as news meets the standard.
- Monitor AI errors by HTTP status/category, cost and limits, enrichment success, draft hold age, publication delay, story counts and quality outcomes. Expose actionable health information without logging keys or response bodies that may contain sensitive content.

## Current implementation constraints (14 December 2026)

The prior local 35-word experiment is not deployed and causes legacy tests to fail; its length gate alone does not check explanatory substance or all source claims. The live pipeline has 130-character minimum source-only publication for new stories. Its AI evidence checks do not establish support for every claim. In a 13 December sample, 65 of 100 feed stories were under 35 words; this is a historical snapshot. The OpenAI provider has returned HTTP errors, and Bedrock access has not been established. Do not promise AI-written coverage, historical backfill, live rollout or working AWS credits until independently verified. The live manual correction of the .NET example does not solve the general problem.
