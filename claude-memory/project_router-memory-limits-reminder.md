---
name: project_router-memory-limits-reminder
description: trader-vps memory-high is 14G = memory-max since 2026-11-29 (12 GiB throttled the whole container); recheck when the full bot and local models run; RouterOS changes are the user's act
metadata:
  node_type: memory
  type: project
  originSessionId: 85437152-55c0-479b-ac80-6607b16cd72c
  modified: 2026-11-29T07:02:28.607Z
---

The user asked on 2026-11-27: «احفظها عشان تذكرني فيها لما نخلص كل شي» — remind him, when the build is complete (before the
full bot with the three local models runs), to check the router container memory limits. Changes are his RouterOS act.

2026-11-29: at memory-high 12 GiB the history download cache pinned trader-vps at the soft limit (memory.events high rising
~23/s, 10.4 GB file cache vs 2.2 GB anon); the kernel throttled every process in ~2.07 s steps, a 1.5 s-CPU `venues.py check`
took 3 min and the PR231 deploy rolled back. MikroTik docs (Container page): above memory-high "processes of the cgroup are
throttled and put under heavy reclaim pressure". The user ran `/container/set [find where name=trader-vps] memory-high=14G`;
measured inside: memory.high = memory.max = 15032385536, memory.events high 0. The set RESTARTED the container (PID 1 new at
06:38:37 UTC); the AUTOSTART entrypoint brought all 16 tools back within 13 s.

Router RAM is 16 GiB shared with trader-test (6 GiB max), trader-test2/3 (4 GiB max each); trader-vps file cache is
reclaimable by the host when test containers need memory.

**Why:** with the full bot (core, AI CLIs, portal) plus the three local models kept loaded (7-9 GB, LOCAL-MODEL-CANDIDATE-DSQWEN4B-20261127)
the real (anon) programs may approach memory-max, which cache cannot relieve.

**How to apply:** at the Phase 8 local-model measurement, and again when everything is built, measure the anon total in
/sys/fs/cgroup/memory.stat and memory.events (high/max/oom), then give him exact verified RouterOS commands if a change is
needed; warn him that /container/set restarts the container. Mention it unprompted at that point.
Related: [[project_ai-trader-desktop]].
