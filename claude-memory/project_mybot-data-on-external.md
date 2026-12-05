---
name: mybot-data-on-external
description: "2026-12-05 decided: mybot state and trade records stay on internal NVMe, everything else (history, large copies) on external usb1"
metadata:
  node_type: memory
  type: project
  originSessionId: 3e576a17-98d5-4fd5-b94e-ceea59dd4ff0
  modified: 2026-12-05T04:58:13.746Z
---

On 2026-12-05, after the user deleted `nvme1/containers/mybot/data` and the risk of a USB-only layout was explained, he chose: bot state internal, the rest external. This is the existing design (`mybot` PLAN.md line 45), so no code change.

**Why:** he dislikes data piling up on the internal disk; the internal copy should stay limited to the small state and financial records.

**How to apply:** put large files (history, big backups, archives, image tars) on usb1; do not leave leftover tars or data on nvme1 beyond what the bot needs. Related: [[mybot-coordination]]
