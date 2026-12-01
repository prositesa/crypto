---
name: feedback_build-all-then-portal
description: The user wants every feature and provider built first; he enters all AI subscriptions and exchange keys himself through the portal at the end
metadata:
  node_type: memory
  type: feedback
  originSessionId: 85437152-55c0-479b-ac80-6607b16cd72c
  modified: 2026-11-26T18:45:51.958Z
---

The assistants build everything first, every AI provider adapter included, even one whose subscription has lapsed (Kimi). At the end the user enters every AI subscription and every exchange key himself, through the portal, in one session. Never propose closing a phase without a provider because its subscription is not renewed yet, and never make a build wait on a renewal.

**Why:** On 2026-11-26 he rejected "close Phases 8/9 without Kimi if not renewed" with «انا قلتلكم من اول انتو تبنون كل شي بعدين انا من البورتال ادخل اشتراكاتي ... وحتى مفاتيح المنصات» (decision BUILD-ALL-THEN-PORTAL-SIGNIN-20261126 in readme-answers).

**How to apply:** Build each adapter fail-closed until its real captures exist; plan the captures, sign-ins and key entry for the single portal session; acceptance that needs a real account waits for that session, not the build. Related: [[feedback_continue-without-asking]].

Before the first exchange key, Phase 6 must prove recovery of the actual filled position, including a partial fill, when the local record is lost. The decision and required stop coverage are in docs/spec/readme-answers.md under P5S06-ORPHAN-POSITION-AUTO-20261127 (main 5e60558ca9).
