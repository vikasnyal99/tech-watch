# Native and mobile web UI parity handoff

> **Current-state note (30 November 2026):** The top sections are now Trending · Feed · AI, with Trending as default. Latest preview: `dist/techwatch-preview-1.0.12.apk` (`1.0.12+13`), not installed or visually verified on an Android device/emulator. See [CURRENT_HANDOFF.md](CURRENT_HANDOFF.md); historical navigation and build references below are superseded.

## Goal

Make the Flutter Android app visually and behaviorally match the approved TechWatch mobile web interface. The user selected the **second** screenshot in the November 15, 2026 comparison as the final direction. It shows the compact TechWatch header, Feed / Your Stack / Trending / AI tabs, evenly spaced filter / swipe counter / Cards and List controls, illustrated briefing card, white source button at the image's top left, save and share buttons at the top right, and compact bottom navigation. Browser address and toolbar are not part of the app design.

Read `AGENTS.md` and `.codex/skills/techwatch-ui-parity/SKILL.md` before visual changes. Treat `web/` as the approved visual source. Keep Flutter native widgets; do not replace the app with a WebView without a separate product decision.

## Current state

- Baseline commit: `dd04ade` (`Align Flutter mobile UI with approved web design`), pushed to `main`.
- Web UI: `web/app.js`, `web/style.css`, `web/index.html`, `web/images/`.
- Flutter UI: `mobile/lib/main.dart`, `mobile/lib/brief_card.dart`, `mobile/assets/images/`.
- Latest work aligned the feed card, artwork selection, source and action placement, feed controls, bottom navigation, onboarding, Explore, Health, and list artwork. The mobile web files were left unchanged.
- Preview build: `dist/techwatch-preview-1.0.4.apk`; production bundle: `dist/techwatch-production-1.0.4.aab`. These are ignored by Git and may need rebuilding in a new environment. The preview package ID is `com.zivantaai.techwatch.preview`, version `1.0.4+5`.
- `flutter analyze`, `flutter test`, preview APK build, and production AAB build passed. The APK signature and bundled art assets were checked.
- A physical Android device or emulator visual comparison was unavailable in the previous session. Pixel-level parity is therefore **not verified**. Review an installed build side by side with the mobile web view using the same viewport, story, and preferences. Differences in news count or ordering can come from separate local preferences or data refresh timing.

## Next session workflow

1. Inspect the current Git status and project instructions. Do not assume the prior screenshots reflect the latest installed APK.
2. Compare each screen on a phone-sized viewport using the same API data and preferences. Start with the feed screenshot and then inspect onboarding, list, Explore/search, Health, Saved, and settings.
3. Fix visible differences in Flutter while preserving the approved web behavior. Match typography, spacing, button treatment, illustration selection and crop, one-card-per-screen paging, and summary fit.
4. Run `cd mobile && /home/vikas/.local/opt/flutter/bin/flutter analyze` and `flutter test`.
5. Build a fresh preview APK with `flutter build apk --release --flavor preview --dart-define=API_BASE_URL=https://techwatch.zivantaai.com`. Install and inspect it on Android. A web deployment alone does not change the native interface.
6. When changes are ready, increment `mobile/pubspec.yaml` version and create a new preview artifact. State which screens were visually checked and any remaining differences.

## Important constraints

- Keep the current Trending / Feed / AI navigation and the separate Health bottom tab.
- Keep permanent onboarding preferences distinct from temporary feed filters.
- Preserve vertical one-briefing-per-screen swipes with the full summary visible without an inner card scroll.
- Use the shared API for live briefings and health. Keep bundled illustrations as category art; story text changes independently of them.
- Never claim exact visual parity based only on a passing Flutter build. Inspect an installed native screen against the approved mobile web screen.
