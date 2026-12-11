---
name: mybot-image-only-on-user-word
description: "Never build, upload or swap the mybot router image until all assigned work is done AND the user explicitly says build (user 2026-12-10, angry about repeats)"
metadata:
  node_type: memory
  type: feedback
  originSessionId: 3e576a17-98d5-4fd5-b94e-ceea59dd4ff0
  modified: 2026-12-09T21:33:12.942Z
---

Do not build the mybot image (arm64/x86), flatten it, upload it, or swap the router container until (a) every task he gave is finished and verified and (b) HE tells me to build. Finishing the work is not permission.

**Why:** he told me many times (2026-12-09/10) to hold the image until everything is done; each time I listed "build the image" as my next step he got angry, and builds/uploads cost hours and previous images crashed on the router.

**How to apply:** do not put "build the image" in my own plan or "next step" lists as something I will do; at most say "ready when you say build" once everything is done. Prep that is not a build (recipe audit, re-pin, restoring FreqUI source in `_work\frequi`) is fine. See [[feedback_mybot-ui-and-router-rules]].

**UPDATE 2026-12-10 ~04:30:** he gave the word while going to sleep: order = finish (1) #682 verification, (2) repin/broad run/FEATURES recount, (3) router prep, (5) merge Grok's PR #683, then (7) BUILD + smoke + deploy the image, then (4) cleanup, and (6) reminders/delete old CRYPTO LAST. Build is authorized only after 1,2,3,5 are done.

**2026-12-10 (user):** skip the 15-minute local arm64 smoke run; after the build go straight to the router ("we will know if it stops"). Seconds-long content checks of the built image are still fine. The full-test-run-before-image rule (mybot AGENTS.md, #687) stays.

**2026-12-10 ~09:05 (user), next image:** after my brain fix is done and BEFORE building, tell him and WAIT: Grok has a portal update to merge into the same image. Do not build until he confirms Grok's part is in.
