# TechWatch release and security audit — 29 November 2026

## Release decision

Not ready for App Store submission. The paid Apple Developer enrollment is incomplete, the iOS AppIcon is still the Flutter template, and no signed iOS build has been installed or checked on an iPhone/iPad. Source and brand permissions, App Store privacy disclosures and the support contact still need review. Apple controls App Review and approval.

## Important open issues

1. **Third-party rights and App Review:** TechWatch reproduces source headlines and excerpts, creates summaries, uses third-party marks, and links to external publishers. Inventory and verify the applicable permissions and source terms for each use. RSS availability and attribution are not proof of a redistribution license. Apple guidelines 4.2.2, 5.2.1 and 5.2.2 also create a real review risk for content aggregators and third-party material; personalized native reading and source-backed summaries are useful but do not guarantee acceptance. Source: https://developer.apple.com/app-store/review/guidelines/.
2. **Account and actual iOS build:** Complete Apple Developer Program enrollment, verify seller identity and bundle ID ownership, replace the placeholder app icon, build with the required Xcode/SDK on the Mac, sign, and test on an iPhone and all supported device families. Screenshots, age rating, export compliance, TestFlight and App Store Connect metadata cannot be completed from the current Linux environment. The current project supports iPad. The launch image is a blank template.
3. **Guest data access:** An installation ID is a bearer credential. The Flutter app generates a cryptographically random 24-byte ID and web generates a cryptographically random UUID, and the server uses the ID to read and mutate that installation's preferences, bookmarks and reading state. Separation of two fresh test identities worked, but anyone who obtains an ID can act as that installation. No login, credential rotation, account recovery or stronger authentication exists. Assess the acceptable risk and avoid logging or exposing this ID. Do not present this as account-grade security.
4. **Abuse and availability:** No application-layer or independently verified edge rate limit was identified. Request size and preference fields are now bounded, but an attacker can still send many requests or create many guest IDs. Implement and verify suitable edge rate limits and monitoring, taking care to use trustworthy client IPs behind the reverse proxy. Do not use a single in-memory proxy-IP limit that groups all users.
5. **Storage and recovery:** Root disk was 87% used (14 GiB free as reported by `df -h`) at the check. Monitor capacity and define safe retention/cleanup without deleting application data. The existing backup timer is enabled and the latest service result reports success; no backup was taken for this audit and no restore was performed. Verify actual object retention and perform a controlled restore before relying on recovery.
6. **Privacy and support:** https://techwatch.zivantaai.com/privacy is reachable and lists `admin@zivantaai.com`, but mailbox delivery and monitoring are unverified. Complete App Store privacy answers based on actual storage, identifiers, service logs, backups and third-party SDK behavior; review the Xcode privacy report from the signed archive. Confirm the privacy policy and retention statements match the deployed service and vendors.
7. **Push and AI availability:** The onboarding labels push alerts as unavailable and stores a preference only; there is no APNs push delivery. Do not advertise push as active. The regular source pipeline has an eligible source-only fallback if AI is unavailable; review AI budget alerts and renewal monitoring because the internal budget can pause AI independently of provider credits.

## Fixes made and deployed in this audit

- Public `/v1/` POST/PUT/PATCH request bodies are bounded to 65,536 bytes, including streamed requests. Oversized preferences lists and individual values are rejected without changing how existing preferences records are read.
- `/v1/` responses carry `Cache-Control: no-store`; responses also include `X-Content-Type-Options: nosniff`, `X-Frame-Options: DENY` and a strict-origin referrer policy.
- Docker build context excludes local environment files and common private-key/provisioning formats. These exclusions do not establish that other files contain no secrets.
- Two dynamic SQL constructions were replaced with fixed, bound statements. Earlier scanner reports were low-confidence because their interpolated values came from fixed code or validated enums; no exploit was demonstrated.

## Verification

- Production health, homepage and privacy GET endpoints returned 200. `/admin/review-queue` and `/openapi.json` returned 404 via the public proxy.
- Two newly generated audit installation IDs were used to verify preference isolation, a valid update, input validation and deletion of those two test identities. No other user data was removed. Production returned 413 for a 65,537-byte request, 422 for an over-limit preference list, and `Cache-Control: no-store` for preferences.
- The deployed worker image's 36 PyPI package versions and 75 hosted packages from the Flutter lockfile returned zero matches in an OSV batch query at audit time. This is an advisory lookup, not proof of safety or supply-chain integrity. Android/iOS platform packages and the final iOS archive were not fully assessed by this lookup.
- Bandit found no issues in the backend after the SQL changes. A basic text-pattern scan of 170 tracked/unignored files found no matching private-key, OpenAI project-key or AWS access-key patterns; ignored files, all secret formats, history and external assets were not exhaustively scanned.
- Flutter analysis passed and 24 Flutter widget tests passed on Linux. The final backend suite includes request-boundary and cache tests. None of these checks verifies iOS signing, native plugin integration, real-device behavior, all vulnerabilities or compliance.
- Production source health reported 51 healthy sources, zero stale/error sources and one disabled source. The worker reported no waiting drafts; historical failed jobs remain visible for diagnosis and were not deleted.

Reference handoff: `docs/IOS_MAC_HANDOFF.md`. Apple SDK requirements: https://developer.apple.com/news/upcoming-requirements/. Apple privacy manifests: https://developer.apple.com/support/third-party-SDK-requirements/.
