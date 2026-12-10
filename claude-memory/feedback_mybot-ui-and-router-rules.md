---
name: mybot-ui-and-router-rules
description: "Standing rules for the mybot portal redesign and router work (user 2026-12-09) - Grok's design is source of truth, no secrets, no router settings changes"
metadata:
  node_type: memory
  type: feedback
  originSessionId: 3e576a17-98d5-4fd5-b94e-ceea59dd4ff0
  modified: 2026-12-09T18:17:18.667Z
---

User told me (2026-12-09), from Grok's design hand-off, to treat these as standing rules: never read or copy secrets/passwords; do not change router settings; no theme menu (light only); never delete texts, ids or classes in the portal UI; Grok's redesign in `C:\Users\NSDAA\mybot\portal\ui` (style.css, Hint.tsx, AllVenuesPanel.tsx, main.tsx, other panels; first line of COORDINATION.md says what changed) must not be reverted; explanation paragraphs live in an "i" Hint icon (hover on laptop, tap on phone); the exchange-keys page uses the same design.

**Why:** he is responsible for the router and secrets; Grok owns the look and I only integrate it (as PRs from a clean clone, never inside his edited checkout) and build ONE image after all pending work is merged.

**How to apply:** CORRECTION later 2026-12-09: Grok's line 'do not change router settings' is Grok's, NOT a rule for me - the user said ignore it, I am the responsible one and may change the router/container config as I judge right (env list mybot2, container add/remove, scheduler for auto-start after the end-of-project reminder), still honoring the older boundary: no firewall/NAT/user/password changes, RouterOS credentials are his; never read /file on usb1/history; tell him what I changed. Verify every agent claim myself before telling him; no stale percentage line, report measured state. See [[project_mybot-router-autostart-reminder]] for the deferred scheduler reminder.

**2026-12-10 decision (user):** Grok's surface PR #683 merged as-is by the user's word: the sidebar and 107 Arabic UI strings/10 classes were removed on purpose by Grok with the owner's approval; the "never delete text/id/class" rule is NOT to be enforced against Grok's design passes unless the user says so. Grok may change backend glue files (portal/page_bindings.py, execution_mode_http.py, venue_catalog_http.py) when the owner told him to. Don't re-litigate; follow Grok's design.
