# P12-P3 router benchmark kit (LE9 precondition)

`p12_bench.py` measures, on the router inside `trader-vps`, the facts that the Phase 12 and
learning plans still mark UNVERIFIED:

| Plan row | What the kit measures |
|---|---|
| `.cache/p12-design/PLAN.md` section 10: "Router per-core speed; nice and SCHED_IDLE honoured in the RouterOS container; memory" | all sections below |
| `.cache/p12-design/PLAN.md` section 8: "Router: Cortex-A72, estimated 4-8x slower per core" | `compare` of the laptop and router runs gives the measured factor per workload |
| `.cache/learning-design/PLAN.md` LE9 "Precondition": bar-steps per second per core, VenueCore fill-simulation cost, nice 19 and SCHED_IDLE inside the RouterOS container, memory | `summary` of the JSON |
| R-02 (docs/GLOSSARY.md: outcome labels are produced by deterministic code after the horizon closes). Reading of this task: the label job replays bars after each horizon, so its router cost is the bar-step and replay-merge rate | `bars` section |
| `.cache/si-design/PLAN.md` U18 (nice and SCHED_IDLE inside a container) and BR-O3 (kernel version, page size) | `scheduler` section, `environment.platform.kernel`, `environment.page_size` |

It is a scratch tool for one run, not product code.

## What it does and does not do

- Python standard library only. It imports no `socket`, `ssl`, `http`, `urllib` or `asyncio`
  module: no network at all, no key, no order, no account, no model.
- Every input is synthetic and deterministic (a fixed 64-bit generator, not `random`): 10 streams
  of 2,000 one-minute bars, and 256 order books per product shape. Every workload returns a
  checksum that is pinned in the kit (`GOLDEN_CHECKSUMS`); the run reports `determinism:
  MATCHES_GOLDEN` only when the router computed exactly what the laptop computed.
- It writes no file except `--out`. Without `--out` the result is ONE JSON document on stdout and
  progress lines go to stderr. The document holds no hostname, no path, no user name and no
  environment variable.
- Its runtime is bounded: every workload runs for a fixed number of seconds, every worker has a
  timeout, and `--max-seconds` (default 900 s for `full`) is a hard budget; a step that does not
  fit is recorded as `SKIPPED_BUDGET`.
- Load it puts on the router (profile `full`): one core for about 1 minute (the single-process
  workloads); 1, 2, 3, 4 and 6 busy worker processes for about 4 s each (scaling); then ONE CPU
  (the highest-numbered one this container may use, or `--cpu N`) for about 1.5 minutes with two
  or three pinned processes (scheduler). Nothing else is touched. Expected total: about 3-6
  minutes on the router.

## Sections

| Section | Workloads and checks |
|---|---|
| `bars` | `parse_decimal` and `parse_fixed_int` (text bar to numbers, 5 fields); `merge_rule_decimal` (heap merge of 10 streams with a Decimal hour-open rule, the architect's `bench.py` shape); `bar_step_decimal` and `bar_step_fixed_int` (adverse-order liquidation, stop, take-profit on low and high, mark to market, funding every 8 h) |
| `venuecore` | A stand-in for the VenueCore fill simulation (P5 HO13-01 is not built yet): quantize, walk 5 or 20 ask levels, VWAP, taker fee, margin, liquidation price; three synthetic product shapes: `linear_qty` (quantity in base), `linear_contracts` (contract multiplier), `inverse_contracts` (fixed USD contracts, settled in coin). The shapes are synthetic, not any venue's real fees or filters |
| `hashing` | canonical JSON plus sha256 (journal and bundle hashing), MB/s |
| `scaling` | `bar_step_decimal` and `fill_linear_qty_5` in 1, 2, 3, 4, 6 parallel worker processes (unpinned, inherited priority): per-process and aggregate rate, efficiency = aggregate / (N x one process), `peak_rss_kib` = each worker's OWN resident peak (VmHWM) |
| `scheduler` | Linux only. (1) Two busy processes pinned to one CPU, one at the inherited priority and one at nice 19: the low one's CPU share against the share the kernel's weight table predicts (1.4% at nice 0 against 19). (2) The same with SCHED_IDLE (0.3%). (3) Both again with the low process in a session of its own (`setsid`, which also gives it its own autogroup where the kernel has autogroups): rows `nice19_share_new_session` and `sched_idle_share_new_session`. (4) A normal-priority probe that sleeps 10 ms in a loop on that CPU and records how late it wakes (p50, p90, p99, p99.9, max), with no burner, with 2 burners at normal priority, at nice 19 and at SCHED_IDLE. This is the timer wake-up an idle asyncio loop makes; LE9 pauses lab work when core's loop-lag p99 exceeds 50 ms |
| `memory` | Bytes per bar object (tracemalloc): a Decimal tuple, a fixed-point int tuple and a slotted dataclass with the fields of `trader_domain.candles.Candle`; `/proc/self/status`; the RLIMIT_AS check: a worker sets RLIMIT_AS 1 GiB (the P12 lab worker limit), runs the bar step and a fill, then maps 256 MiB (must work) and 1.25 GiB (must be refused). The maps are never touched, so they cost no resident memory |
| `environment` | Python version, machine, kernel, glibc, CPU count and the allowed CPU ids (`2-15` on the CCR2116 so far), `/proc/cpuinfo` part numbers (0xd08 is the Cortex-A72), nice and policy at start, load average, `autogroup_enabled` (`/proc/sys/kernel/sched_autogroup_enabled`) and `autogroup` (`/proc/self/autogroup`; null when the kernel has no autogroups), rlimits, page size, overcommit mode, the cgroup v2 files (`cpu.max`, `cpu.weight`, `cpuset.cpus.effective`, `memory.max`, `memory.high`, `memory.current`, `memory.peak`, `memory.events`, `memory.pressure`, and whether `memory.stat` exists), `/proc/meminfo` totals |

## How the user runs it on the router

The router changes only through `sync_state.py deploy` (AGENTS.md section 3).

1. The lead copies this folder to `C:/Users/NSDAA/CRYPTO/.cache/p12-design-work/bench/` (the
   shared cache that `sync-state` mirrors) and adds the entry in `manifest-entry.json` to
   `.cache/sync-router/manifest.json` (without its `_comment` key). Then, on the laptop:

       C:/Python314/python.exe -I scripts/sync_state.py deploy

   The deploy runs this folder's offline tests in Docker with no network, copies the kit to
   `/home/trader/p12_bench.py` and runs its `--selftest` on the router; it must end with
   `SELFTEST: PASS (5 of 5 checks passed; no network was used)`. The deploy does NOT run the
   benchmark.

2. Pick a quiet time: no lab job, no workshop test run, no archive import. The recorder may run
   (its load is recorded in `environment.scheduler.loadavg`). Do not prefix the command with
   `nice`: the nice test compares against the priority the kit starts with.

3. From the laptop (PowerShell or Git Bash, in `C:/Users/NSDAA/CRYPTO`), one command; the JSON
   comes back on stdout, progress shows on the screen. The key is the router key of the
   deploy manifest (`~/.ssh/trader_vps_ed25519` is not a default key name and there is no
   `~/.ssh/config`, so `-i` is needed):

       ssh -T -i C:/Users/NSDAA/.ssh/trader_vps_ed25519 -o BatchMode=yes trader@172.31.0.2 "/data/recorder/venv/bin/python -I -B /home/trader/p12_bench.py run --profile full" > .cache/p12-design-work/bench/results/router-full.json

   `-T` keeps a terminal away (one would mix progress lines into the JSON); never add `-t`. To
   stop it early:
   `ssh -T -i C:/Users/NSDAA/.ssh/trader_vps_ed25519 -o BatchMode=yes trader@172.31.0.2 "pkill -f p12_bench.py"`;
   it stops by itself after `--max-seconds`. In Windows PowerShell 5.1, `>` writes the file as
   UTF-16, or as UTF-8 with a byte-order mark when the profile sets utf8 (this laptop's does);
   `compare` reads all of these (kit 1.1.0 and later), and Git Bash writes plain UTF-8.

4. The laptop baseline, on the SAME day, with no Linux gate or other Docker job running (check
   with `docker ps`), from PowerShell in `C:/Users/NSDAA/CRYPTO`:

       docker run --rm --network none --pull=never -v C:/Users/NSDAA/CRYPTO/.cache/p12-design-work/bench:/kit:ro python:3.14-slim-trixie python -I -B /kit/p12_bench.py run --profile full > .cache/p12-design-work/bench/results/laptop-full-quiet.json

   (In Git Bash put `MSYS_NO_PATHCONV=1 ` in front, or Git Bash rewrites `/kit`.) The baseline
   shipped in `results/` (`laptop-linux-full-20261023.json`) is NOISY: it ran while three
   parallel gate containers kept the Docker VM's load average at 4.5 (its
   `environment.scheduler.loadavg`). Its Decimal rates are 25-39% below those of a run of the
   same workloads an hour earlier (kit 1.0.0, load 3.9), and two scaling efficiencies are above
   1.0. Use it only when a quiet run is impossible, and then read the router's absolute rates
   as the primary result and the factors as rough.

5. Compare:

       C:/Users/NSDAA/CRYPTO/.venv/Scripts/python.exe -I -B .cache/p12-design-work/bench/p12_bench.py compare .cache/p12-design-work/bench/results/laptop-full-quiet.json .cache/p12-design-work/bench/results/router-full.json

   Each row is `factor_base_over_other` = laptop rate / router rate (how many times slower the
   router is), valid only where both runs computed the same checksums with the same kit
   version.

Options: `--procs 1,2,3,4,6` (scaling worker counts), `--cpu N` (the CPU the scheduler tests pin
to; it must be in `environment.scheduler.allowed_cpus`), `--skip SECTION` (repeatable),
`--max-seconds S`, `--out FILE` (write the JSON to a file instead of stdout), `--profile quick`
(about 10-30 s on the laptop, 1-2 min on the router, for a first look).

## Reading the result

Top-level `status`: `COMPLETE`, `COMPLETE_WITH_SKIPS` (something did not fit the budget),
`INCOMPLETE` (a section `FAILED`; see `errors`) or `INTERRUPTED`. Exit code 0 only for a complete
run whose `determinism` is `MATCHES_GOLDEN`; 3 otherwise; 130 when interrupted.

`summary`:

| Field | Meaning | Feeds |
|---|---|---|
| `bar_steps_per_s_per_core` | the Decimal bar step, one process | LE9 shadow budget, BT tables of section 8 |
| `replay_events_per_s_per_core` | merge of 10 streams plus a Decimal rule | SL-C1 and Stage 1 estimates (laptop 1.41 M/s in the architect's bench) |
| `decimal_bars_parsed_per_s_per_core` | text to Decimal, 5 fields | normalisation estimates (laptop 0.60 M/s for 3 fields) |
| `venuecore_fills_per_s_per_core` | the fill stand-in, linear, 5 levels | LE9 VenueCore cost; per-fill cost = 1 / this rate |
| `canonical_json_mb_per_s` | canonical JSON plus sha256 | bundle and journal hashing |
| `scaling_efficiency` | per worker count, aggregate / (N x one process) | how many lab workers are worth running (LP 14: 3, 4 after measurement) |
| `nice19_honoured`, `sched_idle_honoured` | `HONOURED`, `PARTIAL`, `NOT_HONOURED`, `REFUSED` (the kernel refused the call), `INCONCLUSIVE` (see `inconclusive_reason`); the low process in the kit's session | lab at nice 19 / SCHED_IDLE (section 8) |
| `nice19_honoured_across_sessions`, `sched_idle_honoured_across_sessions` | the same verdicts with the low process in a session (and autogroup) of its own. `HONOURED` here and above: the priority holds however the supervisor starts lab work. `HONOURED` above but `NOT_HONOURED` here: autogroups are in effect, so lab work must start in core's session (or the supervisor must set the autogroup's own nice in `/proc/<pid>/autogroup`) | how the supervisor must start lab workers |
| `wakeup_lag_p99_ms` | per burner condition `none`, `normal`, `nice19`, `sched_idle` | whether low-priority lab work keeps core's loop lag far below the 50 ms pause |
| `rlimit_as_1gib` | `ENFORCED`, `NOT_ENFORCED`, `REFUSED`, `INCONCLUSIVE` (the 1.25 GiB map failed even without the limit: overcommit) | RLIMIT_AS 1 GiB per lab worker |
| `bytes_per_decimal_bar`, `bytes_per_candle_like` | tracemalloc bytes per object (list slot included) | the "about 1,200 B per Candle" memory rule |

`inconclusive_reason` for a share test: `PAIR_DID_NOT_GET_THE_CPU` (coverage below 0.6: other
work held that CPU; rerun at a quieter time or with another `--cpu`), `PAIR_DID_NOT_SHARE_ONE_CPU`
(coverage above 1.10: the pin did not hold, so the two burners ran on two CPUs; the container
may ignore `sched_setaffinity`), `NO_PRIORITY_GAP` (the kit was started at nice 19 or SCHED_IDLE
already). Coverage is the pair's CPU time over the normal burner's wall time, about 1.0 when the
measurement is valid. The lag rows carry the same check as `burners_shared_one_cpu`.

`memory.rlimit_as.status_lines.VmPeak` includes the untouched 1.25 GiB probe map made before the
limit was set; `VmHWM` and `peak_rss_kib` are that process's own resident peak. Every
`peak_rss_kib` (the kit, each scaling worker, the RLIMIT_AS worker) is VmHWM of
`/proc/self/status`, which starts fresh at exec. The kit does not report `ru_maxrss`: Linux
carries it over fork and exec, so a worker would show its parent's peak (kit 1.0.0 did that: all
its scaling workers showed the kit's 53,892 KiB).

## What it cannot tell

- Ordering ACROSS containers: nice and SCHED_IDLE weights act inside one cgroup; between
  `trader-vps`, `trader-brain` and the workshop the RouterOS cgroup settings decide (SI U18,
  measured by SI10 with two containers). This kit measures inside `trader-vps` only.
- Inside the container, why a new-session row differs: autogroups (sched(7)) act only on tasks
  in the root cpu group, and `/proc/self/cgroup` reads `0::/` inside a cgroup namespace, so the
  kit cannot see which group the container is in. It records `autogroup_enabled` and
  `autogroup` and measures the effect (the new-session rows); it does not test the autogroup
  nice setting itself. On the laptop's Docker the container has its own cpu group, so
  autogroups do not act there and both kinds of row read the same.
- The RouterOS cpu-list numbering against host ids: the kit records the ids the container sees.
- memory-high and memory-max behaviour: the kit only reads the cgroup files.
- The real VenueCore and the real lab kernels: the fill and bar workloads are stand-ins of the
  same arithmetic (Decimal, quantize, book walk), sized to estimate, not the product code.
- Anything measured under QEMU emulation (the arm64 image on the laptop): timings are 30-40x
  slower than native, the pinned pairs do not share one CPU (qemu-user threads), and RLIMIT_AS
  acts on the emulator, not the guest (NOT_ENFORCED there, ENFORCED natively). That run checks
  only that the kit works on aarch64 with the router's Python and computes the pinned checksums.

## Files

| File | |
|---|---|
| `p12_bench.py` | the kit (`run`, `compare`, `--selftest`) |
| `tests/test_p12_bench.py` | offline tests: `python -I -B -m unittest discover -s tests -t .` (also runs under pytest) |
| `manifest-entry.json` | the proposed router manifest entry |
| `results/` | laptop runs of 2026-10-23 with kit 1.1.0: Windows quick, Linux (Docker) quick and full (a fallback baseline only, see step 4), aarch64 QEMU smoke (functional only) |
