---
name: project_router-memory-limits-reminder
description: Remind the user (asked 2026-11-27) to raise trader-vps memory limits before the full bot runs; measured cgroup facts
metadata:
  node_type: memory
  type: project
  originSessionId: 85437152-55c0-479b-ac80-6607b16cd72c
  modified: 2026-11-27T02:33:42.133Z
---

The user asked on 2026-11-27: «احفظها عشان تذكرني فيها لما نخلص كل شي» — remind him, when the build is complete (before the
full bot with the three local models runs), to adjust the router container memory limits. The change itself is his RouterOS act.

Measured 2026-11-27 inside trader-vps: memory-high 12 GiB, memory-max 14 GiB; real process memory about 1.1 GB, the rest of the
12 GiB is reclaimable file cache; the cgroup logs about 131 memory.high events a minute with nothing extra running (336 a minute
during a cached copy). Router RAM is 16 GiB shared with trader-test (6 GiB max), trader-test2/3 (4 GiB max each).

**Why:** with the full bot (core, AI CLIs, portal) plus the three local models kept loaded (7-9 GB, LOCAL-MODEL-CANDIDATE-DSQWEN4B-20261127)
the real programs will sit near memory-high and every process in the container gets throttled, the recorders included.

**How to apply:** at the Phase 8 local-model measurement, and again when everything is built, measure the resident total, then give
him the exact verified RouterOS commands (raise trader-vps memory-high, e.g. toward 14 GiB, and balance it against the test
containers' limits; check whether a container restart is needed — do not guess). Mention it unprompted at that point.
Related: [[project_ai-trader-desktop]].
