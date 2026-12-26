# Security source coverage audit — 20 November 2026

## Confirmed miss

The live service did not return an NGINX story when searched for NGINX or CVE-2026-123007 / CVE-2026-123633. GitHub listed both records as unreviewed and the configured advisory endpoint requests `type=reviewed`. Neither the live technology catalogue nor the live source registry included NGINX. These facts establish a discovery gap; public endpoints do not prove the complete history of drafts or review decisions.

## Implemented locally

- Add NGINX as a followable technology to the shared catalogue and both mobile clients' stack groups.
- Poll `https://nginx.org/news.html` as `nginx-security` every 10 minutes, extracting dated announcements that cite CVEs. Date anchors retain distinct source identities. The normal evidence, budget, editorial review and publication gates remain in force.
- Tests cover the November 18 announcement, CVE extraction, dated identity, review-queue ingestion and invalid-page failure. A live fetch returned the expected notice and both CVEs.

This source detects dated CVE-bearing NGINX news releases. It does not guarantee discovery of every NGINX advisory before a release is announced, or guarantee publication. The initial excerpt is the NGINX release announcement, not a full per-CVE advisory. Further source enrichment is required for configuration-specific impact and mitigation if the announcement does not support those details.

## Other confirmed gaps and risks

1. **Docker:** its only dedicated registered source is disabled. Do not enable blindly without resolving its recorded TLS problem and validating the actual production endpoint. GitHub reviewed advisories may cover some packages, but that is not complete Docker product coverage.
2. **General CVE coverage:** only GitHub-reviewed records are polled, with 50 returned per request and a parser limit of 12. Unreviewed vendor-confirmed CVEs, products without ecosystem packages, and busy-source overflow can be missed. GitHub labels do not establish whether a vendor disclosure is real.
3. **Direct-source breadth:** most tracked technologies have one direct registered source. A product blog or release feed is not proof that its security advisories are covered. `AI models` is a category, not an individual direct-source product.
4. **Coverage versus health:** the source-health endpoint checks configured source operation, not missing product/advisory coverage, pipeline progress, publication timeliness, or a particular event.
5. **Delivery gates:** discovery is followed by draft creation, AI eligibility and budget limits, evidence checks, publication and ranking. A sourced event can be held; Trending is capped at 20 and Breaking has a narrower rule. In-app alerts are not push notifications. These are separate from source coverage.
6. **Narrow source choice:** NGINX's `news.html` provides dated release summaries; it does not by itself supply complete per-CVE conditions, severity, or pre-release warnings. It should be augmented with vendor advisory/CVE evidence rather than inventing details.

## Recommended next work

- Build a product-to-source matrix distinguishing release, security and incident coverage, with an explicit owner and fallback for each technology. Prioritize web servers/reverse proxies (NGINX, Apache HTTP Server), container infrastructure (Docker, Kubernetes, containerd), critical runtimes (Node.js, PHP, Java, Python, OpenSSL), databases (PostgreSQL, MySQL, Redis), and supported cloud vendors. Validate official endpoints and licensing/rate limits before enabling each connector.
- Add a separately controlled discovery path for authoritative CVE and known-exploited data, mapping products using verified aliases/CPEs and retaining source evidence. Unreviewed records are discovery leads, not automatic truth or publication. CISA KEV provides exploitation evidence only for listed records; absence from KEV does not establish safety.
- Correlate CVE IDs and source references across sources and preserve per-CVE affected versions, fixed versions, status changes and source timestamps. Support correction/withdrawal and avoid duplicate alerts.
- Add measured end-to-end observability: source last success, discovered count, queue age, held/rejected reasons, publish latency, quota/budget pauses, missed-event regression cases and alert delivery. Surface coverage gaps separately from fetch failures.
- Assess publication and ranking rules, including time-sensitive vendor-confirmed critical fixes that have no evidence of active exploitation. Do not relax evidence requirements or label exploitation without a source.
- Backfill known recent authoritative advisories with explicit dates and provenance, running them through existing review/publication gates; inspect the production review queue and worker state before claiming a particular story is live.

No source list can guarantee every relevant incident is captured. Track coverage and test it against representative real advisories, including the NGINX case.

## Infrastructure coverage expansion (local changes)

The first tranche adds followable Apache HTTP Server, OpenSSL and containerd, plus project security advisories for containerd and Docker Engine. Apache uses its official HTTP Server 2.4 CVE index; containerd and Docker Engine use their projects' published high/critical GitHub advisories (up to 100 returned per request); OpenSSL uses its official release feed. An OpenSSL release that mentions a CVE or a security patch in its description is classified as security. Release feeds are not comprehensive security advisory feeds. The official Docker security RSS has no usable dates or descriptions, so it was not enabled as if it were a complete source.

Next priorities, subject to validating each source and technology mapping before enabling:

1. Add official OpenSSL security advisories and Apache Tomcat, OpenSSH, HAProxy and Envoy advisories; expand Linux coverage to major distributions and their security notices.
2. Cover runc, Kubernetes security advisories, ingress controllers and container tooling, and add direct security sources for PostgreSQL, MySQL, Redis, Node.js, Python and Java ecosystems.
3. Add GitLab, CI/CD tooling, npm/PyPI registries and cloud provider security bulletins, followed by AI providers and their model/API announcements.
4. Ingest CISA's Known Exploited Vulnerabilities catalog as a prioritization and reconciliation signal and NVD/CVE records as discovery/enrichment. Match products using reviewed aliases, retain CVE identity and original provenance, handle withdrawn records, pagination, source limits, late updates and conflicting affected-version claims. These feeds do not provide complete real-time coverage and must not bypass editorial verification.
5. Track source freshness, failed fetches, ingestion lag and end-to-end CVE-to-publication reconciliation. Fix bounded global GHSA discovery, publication-budget starvation and feed visibility limits identified above; alert operators on missed SLAs. A name in the inventory or a healthy poll alone does not establish coverage.

The project-specific GHSA endpoints currently admit only high/critical advisories and are bounded to one page; cross-source deduplication by CVE is not yet implemented. The Apache page may omit issues not yet listed or fixed, and the OpenSSL release feed is bounded by the provider. New source entries still go through the existing evidence, ranking and publication gates; they do not guarantee an in-app briefing or alert. These changes are local until explicitly deployed.
