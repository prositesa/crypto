# Separate split-worker replay: reviewed local readiness

Same existing router RC-KR4 claim, shadow implementation by `venues_review`; root owns canonical staging, manifest, deploy and receipts. No source, limit, or captured timestamp is rewritten by this harness.

Frozen SHA256 pins:

| File | SHA256 |
| --- | --- |
| `xv_split_replay.py` | `9bce66434ac39a5b0f9ee99a74bcded78fa210f676f8aa5bc854044f831b7d50` |
| `test_xv_split_replay.py` | `9e0695d895f520c0a4f2fc7704ba6d2d1c83250540d0b896191e192af1c36c3c` |
| `run_local_checks.py` | `0d42f3e042cdc2009c7020d3c24bf3d276f9e0b3dc1eb8fe5026e3b890538362` |
| Production `../split-work/xv_tops.py` | `99d986e02fecef0dcc49c4fed6473d4c6035b452059a637bbda32a2f0a290b2a` |
| Genuine capture `../harness-work/xv_replay_frames.json` | `00b256ff8626431c1b7fac00c90cef3513b10e6d16d3e31bac5cb7a3ce1e8c7f` |

`router_tests` independently closed the new `9bce664...` / `9e0695...` code and receipt review: no blocker for harness-only deploy/native aftercheck, then the full native 120-second group. Native 120-second and live acceptance remain pending. Preserve the existing baseline harness and its original receipts.

## Workload and evidence

Two spawned production workers acknowledge readiness before the parent chooses one common monotonic epoch and deadline. Aggregate 6,000 original source messages per second means exactly 720,000 at 120 seconds. Every original global index maps to one owner; its raw string is unchanged. SHA256 of ordered big-endian uint64 indices independently proves each worker's route and detects a same-count duplicate plus omission. The literal 13 original products are checked independently against production names, capture names and actual snapshots. BTC/ETH and the other 11 products are disjoint; PF_USDTUSD and non-product controls have only the BTC/ETH owner.

The harness executes actual reviewed `run_venue`, `KrakenFeed`, `WorkerSink`, `DayFile`, flusher, maintenance and production lag code against temporary output. It audits actual post-handler sequence state and FX writes, exact counts, outgoing subscriptions, worker metadata, output coverage, task failures and child exit status. Independent 10-ms sampling includes the final partial window; p99 is the maximum of these windows and actual production lag windows. Each worker must stay at or below 0.7 CPU cores and 20-ms p99. Parent reporting includes their combined CPU. CPU measurement starts after the epoch wait and includes post-interval pipeline cleanup conservatively.

Current `docker-local-checks-10s.json`, `docker-tests-10s.txt` and `docker-smoke-10s.txt` retain commands, pins and results. All 13 focused Linux tests passed in 3.109 seconds. The actual simultaneous two-spawn 10-second smoke passed with 60,000 required/received/processed messages: BTC/ETH 31,113 and other 11 products 28,887; CPU 0.141/0.143 cores, combined 0.284; p99 1.518/1.498 ms; both child exit codes zero. Both workers wrote one actual production lag row; the new check requires at least one. The 10-second duration matches the production lag window, with all cold initialization, first snapshots, interval/terminal samples, observed maxima and CPU included. Thresholds, exact rate/deadline and all full 120-second guards remain unchanged. No prewarming was introduced.

Historical `docker-local-checks.json`, `docker-tests.txt` and `docker-smoke.txt` preserve the original 11 Linux tests and 720-frame local smoke. The original native 120-ms smoke remains RED in `../native-selftest/attempt2/result.json`, as detailed in `native-failure-review.md`. None of these local API-stub behavior tests establish installed-runtime or native arm64 performance acceptance.

Run the same local isolated Linux checks from the canonical project:

```powershell
.venv/Scripts/python.exe -I -B .cache/kr-design/harden-scripts/router-resume-20261019/split-replay-work/run_local_checks.py
```

This runner uses the pinned Python 3.14 Docker image, no network, recorder/resume mounts read-only, `/tmp` tmpfs, a 25-second in-container diagnostic timeout and a 55-second host wall timeout per leg.

## Root staging and native verification

Root stages the newly reviewed script byte-identically as `.cache/recorder/xv_split_replay.py`. Focused tests stay at their existing shadow path; the root-owned `.cache/sync-router/docker_split_replay_unittest.py` wrapper checks canonical/shadow byte equality for the harness, production source and capture, then runs all 13 tests from the shadow path in pinned no-network Docker. The deploy entry uses `cache/recorder/xv_split_replay.py` to `/data/recorder/xv_split_replay.py`, mode `0644`, no recorder restart, and that wrapper. Router changes use only `scripts/sync_state.py deploy`; this worker does not copy remote files.

The required deploy aftercheck performs an actual native two-process 10-second smoke with the installed WebSocket 17.2 runtime:

```text
/data/recorder/venv/bin/python -I /data/recorder/xv_split_replay.py --selftest
```

After that succeeds, root runs the full native arm64 interval, preserving stdout locally and enforcing a host wall timeout:

```text
/data/recorder/venv/bin/python -I -B /data/recorder/xv_split_replay.py --production /data/recorder/xv_tops.py --frames /data/recorder/xv_replay_frames.json --seconds 120
```

The parent and both children independently enforce source/capture hashes. A full run additionally requires Linux arm64, at least 11 actual production lag windows, the terminal independent sample, exact aggregate 720,000 and both worker verdicts. An early child failure cannot become a valid result; nonzero exit after sending a result also fails the group.

## Explicit limits and preserved INFRA failure

In-memory receive transport excludes actual network and WebSocket framing. Temporary output excludes production NVMe throughput and durability. The genuine approximately 10-second quiet-market 13-product clip repeats unchanged; cascade mix, different depth and live rates remain unestablished. Offline admission excludes REST/startup locks. Production first-day/24-hour live checks remain required. Every result retains these limitations and marks overall RC-KR4 acceptance incomplete.

Windows was not labelled green. `windows-hang-diagnostic.json` retains the six-second INFRA stack: `socket.py:298 accept` -> `_fallback_socketpair` -> `asyncio/proactor_events.py:785 _make_self_pipe` -> Runner initialization, before replay. `tests-final.json`/`.txt` and the earlier smoke failure remain unchanged. Root directed target Linux testing; no broad Windows framework change was made.
