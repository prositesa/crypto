---
name: mybot-restart
description: "New bot (prositesa/mybot) replaces the old CRYPTO project since 2026-12-04; check old project's storage and tool cache before proposing layouts or downloads"
metadata:
  node_type: memory
  type: project
  originSessionId: 3e576a17-98d5-4fd5-b94e-ceea59dd4ff0
  modified: 2026-12-03T22:47:22.101Z
---

The user cancelled the old CRYPTO bot and restarted on NautilusTrader in `C:\Users\NSDAA\mybot` (GitHub prositesa/mybot, private). Decisions and phases live in that repo's PLAN.md, PHASES.md, AGENTS.md; Codex works there too. The old repo's working rules do not apply to it.

User fact (2026-12-04): his Kimi subscription is the **global** one (kimi.ai), so sign in with `brain-login kimi login --region global`.

**Why:** two months without a launch.

**How to apply:** before proposing storage layout or a download, read the old repo: history archives live on the router's USB disk (`/history/archive`, deploy/router/PUBLIC-HISTORY.md), and the brain tools and local models are already cached in `CRYPTO/.cache` (ARM64). He was annoyed when this was not checked first.

Local models (user decision 2026-12-04): DeepSeek removed completely; `llama3.2:3b` stays installed on the router, not wired into the bot (usable only for short tasks; needs num_thread 8, the default thread count collapses under bot load).
