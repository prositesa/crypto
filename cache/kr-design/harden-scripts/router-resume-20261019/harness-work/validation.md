# Separate recorder replay harness validation — 2026-10-19

## Current publication format: plain JSON (supersedes gzip below)

The synchronizer excludes `.gz`; therefore the final runtime artifact is **xv_replay_frames.json**, not the older gzip artifact. No sync filter was relaxed. Plain11,712,436 bytes is below25MiB and equals the exact decompressed bytes of the previously audited fresh all13 gzip bundle. Original capture payloads/provenance are unchanged. The builder now reproduces plain JSON; the loader checks its new hash and reads JSON directly.

Current frozen hashes: script **508c58794418961e39394e914835e3a056d2166cb012db4258b79065a0c366a2**; plain frame **00b256ff8626431c1b7fac00c90cef3513b10e6d16d3e31bac5cb7a3ce1e8c7f**; focused test **da8eddacc6336acc3ff20cbd27bc61b0c650ef82c3e7403808edc8fd4bceb8eb**; builder **05386fba3b0be25ddc5b37b8b72618bd101495d49bbc741a897c44d4633c8b3b**.

Format-only focused rerun: **7 PASS, 3.316 s, exit0**, same narrow-mounted offline Docker invocation below. Actual `--selftest` remains included. Only harness-work files were changed by this format fix. Root owns updating the dedicated wrapper's frame filename to `.json`, replacing staged runtime artifacts/manifest, and checking that exact final sources reached sync-state before deployment. The frame's router self-check uses stdlib SHA256+JSON (no gzip). The old gzip stays local historical evidence only.

## Previous gzip candidate evidence (historical)

The four reviewed production files remain byte-identical to their accepted source hashes. These are NEW local harness artifacts, built in this evidence folder while the original recorder group was deployed.

Frozen candidate hashes:

| Artifact | SHA256 |
|---|---|
| xv_replay.py | 310775b1684c21770a44ae13733a8d598ce6f03e31b5b111ad2c0d43073845bd |
| xv_replay_frames.json.gz | dfca72ce17749d046877624c2f3ea9bc73a4a61baacc8e6d1872b5d316ebe172 |
| test_xv_replay.py | c8892925ef046546e57a567fa80498e9d317619093896a0baa4309d3b21f7e68 |
| .cache/sync-router/docker_replay_unittest.py | 7af941d2185a877be660f0e42a8540afc16f193acfa1033276626993d6deda96 |

Final focused Linux result: **7 tests PASS, 3.621 s, exit 0**. The suite verifies source/frame identity and every original raw frame/index/receive timestamp, four production pipelines with all delivered frames counted, malformed-JSON and actual production Kraken sequence-gap negative controls, fail-closed rate/CPU/lag thresholds, explicit missing-window failure, forbidden network operations, production-source mutation refusal, and the actual `--selftest` command under the installed network audit hook. The existing offline websocket stub is explicitly used for these tests; these are behavior checks, not real websocket transport benchmarks.

Exact final validation invocation (only these two read-only mounts, no network or download):

```powershell
docker run --rm --network none --pull=never --tmpfs /tmp -v C:/Users/NSDAA/CRYPTO/.cache/recorder:/repo/.cache/recorder:ro -v C:/Users/NSDAA/CRYPTO/.cache/kr-design/harden-scripts/router-resume-20261019:/repo/.cache/kr-design/harden-scripts/router-resume-20261019:ro python:3.14-slim-trixie@sha256:a2b82f3c48559aa0a8446d9af49826b6e2b2016f4cd2afabfe6013ec53729170 python -I -B /repo/.cache/kr-design/harden-scripts/router-resume-20261019/harness-work/test_xv_replay.py
```

The test stays here, not in recorder/tests: the normal recorder wrapper copies only its folder and intentionally lacks original provenance files. The dedicated new laptop-only wrapper validates byte equality of staged script and gzip against these reviewed candidates BEFORE running the same narrow-mounted suite. Root stages only the two runtime artifacts into .cache/recorder after independent audit. Both manifest entries use `{python} -I ../sync-router/docker_replay_unittest.py`, cwd cache/recorder. The frame entry must precede the script and use a stdlib hash/gzip/JSON self-check (the harness is not deployed yet). The script entry uses `/data/recorder/venv/bin/python -I /data/recorder/xv_replay.py --selftest`; neither restarts a live recorder.

Default runtime command, after deployment and its self-check:

```sh
/data/recorder/venv/bin/python -I -B /data/recorder/xv_replay.py --venue all
```

It runs a fresh subprocess per venue, 120 seconds each, 6000 Kraken frames/s and 3000 for each other venue; stdout has one JSON result per process. Real duration must be <=120.05 s, CPU <=0.7 core and loop p99 <=20 ms. Lag judgment uses the worse of actual production lag rows and an independent identical 10ms-sleeper sampler spanning all delivery plus a terminal sample. Complete ten-second windows and the final partial window are kept. Unexpected reconnects, sequence resubscriptions, non-start gap rows, semantic/decode drops, missing actual published symbols and missing production lag windows all fail the pipeline result.

Fresh genuine public capture: all13 production NAME_TABLE symbols on all4 venues; Kraken13 initial full snapshots and15528 total captured frames, no detected sequence gaps. Captured BTC snapshot has1809 bid +1389 ask levels. Bundle2,388,467 bytes deterministic gzip (uncompressed11,712,436), below sync_state MAX_FILE_BYTES25MiB. Exact capture provenance remains in ../capture/capture-receipt.json and tests/capture-provenance-audit.json. Complete cycles repeat without changing raw text, sequences, exchange timestamps, symbol names or prices. No invented frames are included.

Scope remains explicit in EVERY runtime JSON result: in-memory receive transport omits real websocket/network work; temporary output does not establish production NVMe storage latency; repeating a genuine quiet-market capture at cascade frame rates does not reproduce every actual cascade's message-size/book-depth mix. Full RC-KR4 acceptance is INCOMPLETE until live first-day checks also pass. Root's first ten-minute proof has all4 venues nonzero but unflagged p99 exceptions Binance43.499ms and Kraken20.541ms, so no full-green claim is justified even if scoped replay passes. No source or product limit was relaxed.
