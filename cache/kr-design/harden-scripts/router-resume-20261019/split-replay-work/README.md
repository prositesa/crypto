# Separate split-worker replay: reviewed local readiness

Same existing router RC-KR4 claim, shadow implementation by `venues_review`; root owns canonical staging, manifest, deploy and receipts. No source, limit, or captured timestamp is rewritten by this harness.

Frozen SHA256 pins:

| File | SHA256 |
| --- | --- |
| `xv_split_replay.py` | `dd7c89c9535dfe9a5497c9887379f1328e5988bb0984584608fc0d6fb7823357` |
| `test_xv_split_replay.py` | `221fdefe80bb59a7be5c439e29f9f2a2c0932d3322536974016278e1ed3e7305` |
| `run_local_checks.py` | `d1b2b68f3c367b702ad2d01b284399867eb4cddab8a655f530f8885bf7942875` |
| Production `../split-work/xv_tops.py` | `99d986e02fecef0dcc49c4fed6473d4c6035b452059a637bbda32a2f0a290b2a` |
| Genuine capture `../harness-work/xv_replay_frames.json` | `00b256ff8626431c1b7fac00c90cef3513b10e6d16d3e31bac5cb7a3ce1e8c7f` |

`router_tests` independently closed review against these pins: no remaining code blocker; native 120-second and live acceptance remain pending. Root's staged Docker wrapper was also reviewed. Preserve the existing baseline harness and its original receipts.

## Workload and evidence

Two spawned production workers acknowledge readiness before the parent chooses one common monotonic epoch and deadline. Aggregate 6,000 original source messages per second means exactly 720,000 at 120 seconds. Every original global index maps to one owner; its raw string is unchanged. SHA256 of ordered big-endian uint64 indices independently proves each worker's route and detects a same-count duplicate plus omission. The literal 13 original products are checked independently against production names, capture names and actual snapshots. BTC/ETH and the other 11 products are disjoint; PF_USDTUSD and non-product controls have only the BTC/ETH owner.

The harness executes actual reviewed `run_venue`, `KrakenFeed`, `WorkerSink`, `DayFile`, flusher, maintenance and production lag code against temporary output. It audits actual post-handler sequence state and FX writes, exact counts, outgoing subscriptions, worker metadata, output coverage, task failures and child exit status. Independent 10-ms sampling includes the final partial window; p99 is the maximum of these windows and actual production lag windows. Each worker must stay at or below 0.7 CPU cores and 20-ms p99. Parent reporting includes their combined CPU. CPU measurement starts after the epoch wait and includes post-interval pipeline cleanup conservatively.

`docker-local-checks.json`, `docker-tests.txt` and `docker-smoke.txt` retain commands, versions, pins and results. The focused 11 Linux tests passed in 2.781 seconds. A real simultaneous two-spawn short smoke passed with 720 required/received/processed messages: BTC/ETH 204, other 11 products 516; both child exit codes zero, all 13 actual output symbols and one FX owner. This is behavior evidence with the existing explicit WebSocket API stub versioned 17.2. It does not establish installed-runtime or native arm64 performance acceptance.

Run the same local isolated Linux checks from the canonical project:

```powershell
.venv/Scripts/python.exe -I -B .cache/kr-design/harden-scripts/router-resume-20261019/split-replay-work/run_local_checks.py
```

This runner uses the pinned Python 3.14 Docker image, no network, recorder/resume mounts read-only, `/tmp` tmpfs, a 25-second in-container diagnostic timeout and a 55-second host wall timeout per leg.

## Root staging and native verification

Root has staged the reviewed script byte-identically as `.cache/recorder/xv_split_replay.py`. Focused tests stay at their existing shadow path; the root-owned `.cache/sync-router/docker_split_replay_unittest.py` wrapper checks canonical/shadow byte equality for the harness, production source and capture, then runs all 11 tests from the shadow path in pinned no-network Docker. The deploy entry uses `cache/recorder/xv_split_replay.py` to `/data/recorder/xv_split_replay.py`, mode `0644`, no recorder restart, and that wrapper. Router changes use only `scripts/sync_state.py deploy`; this worker does not copy remote files.

The required deploy aftercheck performs the first actual native two-process short smoke with the installed WebSocket 17.2 runtime:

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
