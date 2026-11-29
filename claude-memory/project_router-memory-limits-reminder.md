---
name: project_router-memory-limits-reminder
description: trader-vps memory-high (12 GiB) throttles the whole container; pinned at the limit 2026-11-29 by download cache, blocking deploys; the change is the user's RouterOS act
metadata:
  node_type: memory
  type: project
  originSessionId: 85437152-55c0-479b-ac80-6607b16cd72c
  modified: 2026-11-29T02:21:25.411Z
---

The user asked on 2026-11-27: «احفظها عشان تذكرني فيها لما نخلص كل شي» — remind him, when the build is complete (before the
full bot with the three local models runs), to adjust the router container memory limits. The change itself is his RouterOS act.

Measured 2026-11-27 inside trader-vps: memory-high 12 GiB, memory-max 14 GiB; real process memory about 1.1 GB, the rest of the
12 GiB is reclaimable file cache; the cgroup logs about 131 memory.high events a minute with nothing extra running (336 a minute
during a cached copy). Router RAM is 16 GiB shared with trader-test (6 GiB max), trader-test2/3 (4 GiB max each).

Measured 2026-11-29 01:5x UTC (history downloads to the USB disk running): memory.current pinned at memory.high
(12,884,709,376 of 12,884,901,888), memory.events high 360,157 rising ~23/s; 10.4 GB file cache, 2.2 GB anon. Effect:
`venues.py check` took 3 min 6 s wall for 1.5 s CPU (imports stall in ~2.07 s steps: the cgroup high-throttle delay), so
`sync_state.py deploy` of PR231 rolled back on its 120 s after-check; scp/ssh to the container also dropped twice.
MikroTik docs (Container page): memory-high is a soft limit; above it "processes of the cgroup are throttled and put under
heavy reclaim pressure"; the docs do not say whether a /container/set applies to a running container (measure
/sys/fs/cgroup/memory.high inside after the change). Verified syntax from the test-container kit: memory-high=3584M memory-max=4G.

**Why:** with the full bot (core, AI CLIs, portal) plus the three local models kept loaded (7-9 GB, LOCAL-MODEL-CANDIDATE-DSQWEN4B-20261127)
the real programs will sit near memory-high and every process in the container gets throttled, the recorders included.

**How to apply:** at the Phase 8 local-model measurement, and again when everything is built, measure the resident total, then give
him the exact verified RouterOS commands (raise trader-vps memory-high, e.g. toward 14 GiB, and balance it against the test
containers' limits; check whether a container restart is needed — do not guess). Mention it unprompted at that point.
Related: [[project_ai-trader-desktop]].
