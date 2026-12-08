---
name: mybot-original-depth
description: "2026-12-05: be strict in every mybot phase; own simplified code is not a finished feature, port the original's real depth"
metadata:
  type: feedback
---

User 2026-12-05, after phase 3 admitted simplified home-made order book, health and budget code: he suspects 90% of the code is shallow and says "you all pass things off on me". Be strict about this in every phase and feature.

**Why:** rewrites were counted as the named features and he found out late.

**How to apply:** a row is done only when it covers the original (file+commit named, compared function by function) and has run; otherwise partial or not done. Verify agents' claims independently before relaying them. Related: [[mybot-handover]]
User 2026-12-05: take what is already built as it is (copy originals unchanged) and adapt with a thin adapter; no rewrites, to avoid programming delay.
