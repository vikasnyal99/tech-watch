---
name: techwatch-ui-parity
description: Keep TechWatch's Flutter Android and mobile web interfaces visually aligned when changing screens, cards, artwork, navigation, or interactions.
---

# TechWatch UI parity

The approved mobile web interface in `web/` is the visual source of truth. The user confirmed the second screenshot in the November 15, 2026 comparison as the intended design. Browser chrome in screenshots is outside the app and should not be reproduced.

- Before changing a screen, inspect its web implementation and Flutter counterpart in `mobile/lib/main.dart`.
- Carry changes to both clients when they affect a shared screen. Match layout, typography, spacing, colors, artwork, control labels, and interaction behavior at phone widths. Keep the Flutter interface built with Flutter widgets; a WebView replacement requires a separate product decision.
- Use the same briefing illustration rules and source artwork in both clients. News content and provider status come from the shared API, so compare with the same story and preferences when checking visual parity.
- Preserve the one-briefing-per-screen vertical paging behavior, readable full summary, temporary feed filters, source attribution, and the Feed · Your Stack · Trending · AI tabs.
- For a visible UI change, inspect the result at a narrow phone width and a taller phone viewport. Fix clipping or overflow before delivering a new Android build. A web deployment alone does not update the installed Flutter UI.
