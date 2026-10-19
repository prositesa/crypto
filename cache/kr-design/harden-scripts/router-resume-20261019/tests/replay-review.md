# Independent replay harness audit — 2026-10-19

Publication update: the gzip candidate below is historical because the existing sync suffix filter excludes .gz. Root requested a plain JSON bundle within the existing 25 MiB limit. Plain-format candidate review and actual sync-state byte verification are pending; the historical hashes below are not the current deployment receipt.

Decision: CLEARED for the scoped offline router capacity measurement. No outstanding code-review blocker or failed focused check remains in the frozen candidate below. This clearance is not RC-KR4 acceptance. No original recorder/venues source was changed or existing broad suite rerun by this audit.

## Frozen artifacts reviewed

| Artifact | SHA256 |
|---|---|
| harness-work/xv_replay.py | 310775b1684c21770a44ae13733a8d598ce6f03e31b5b111ad2c0d43073845bd |
| harness-work/xv_replay_frames.json.gz | dfca72ce17749d046877624c2f3ea9bc73a4a61baacc8e6d1872b5d316ebe172 |
| harness-work/test_xv_replay.py | c8892925ef046546e57a567fa80498e9d317619093896a0baa4309d3b21f7e68 |
| .cache/sync-router/docker_replay_unittest.py | 7af941d2185a877be660f0e42a8540afc16f193acfa1033276626993d6deda96 |
| production .cache/recorder/xv_tops.py | 46b6253f9fb9d96ce8c0cb5a1af0280675322e27ec53c104973e24ba2f3a3859 |

I independently read the final implementation and tests, computed these hashes from disk, and compared the complete bundle with its original capture files and receipt. Helper validation receipt `../harness-work/validation.md` records the final seven focused Linux tests PASS in 3.621 s, exit 0. Those behavior tests use the explicitly identified offline websocket stub; they do not establish websocket performance. Their new actual main/--selftest regression test runs with the network audit hook installed. Existing suites from the earlier task remain 153 venues + 199 recorder PASS, with START_SCRIPT_TEST=1 and all 135 inputs unchanged; they were not repeated for this audit.

## Production path and measurement

The harness verifies the exact production source hash and the installed websockets version 17.2. It calls real production run_venue, decode, FEEDS handlers, KrakenBook, Sink, DayFile, flusher, maintenance, lag_reporter and cpu_seconds. Audit proxies call the original decoder/feed and inherited sink methods; they count semantic outcomes rather than replacing the production work. Their added CPU cost is included in the result.

Each default venue run uses a fresh subprocess. ReplaySocket schedules each complete original frame against a real perf_counter deadline at 6000 Kraken frames/s and 3000 frames/s elsewhere. A 120 s run requires exactly 720000 Kraken frames or 360000 frames for each other venue. It waits until the production receive loop requests the next frame after handling the last one. The final decision requires the complete frame count and elapsed <= duration + 0.05 s; the earlier 1% extension was removed. Raw elapsed, count and measured rate are printed. No virtual time or timestamp rewriting is used.

The <=0.7 core and <=20 ms loop p99 bounds are unchanged. Loop judgment is the worse of actual production lag rows and independently sampled 10 ms sleeper windows, including the final partial interval and a sample after delivery completion. Full 120 s runs require actual production lag rows, and actual read-back top rows for all 13 expected symbols. A successful recv counter alone cannot pass: decode/handler/semantic failures, reconnects, unexpected outgoing subscription messages, non-start gap rows, missing symbols, missing lag windows and failed tasks all reject the pipeline.

## Isolation and provenance

No production main, setup_logging or take_lock is called. The harness redirects ROOT to a private TemporaryDirectory before constructing DayFile/Sink/maintenance, while the reserve guard reads the original tape filesystem through statvfs. The network connector is replaced by the in-memory ReplaySocket, production URL reads are refused, and the installed audit hook rejects socket connect/bind/sendto/getaddrinfo. Subscription and expected keepalive text ends in memory. The live recorder is not stopped or restarted.

The dedicated manifest test wrapper checks that staged script/frame bytes equal the reviewed harness-work bytes before using the existing pinned Docker image with --pull=never, --network none, /tmp tmpfs and only recorder/resume evidence mounted read-only. It avoids the earlier proposed recorder-only mount problem: original provenance files remain visible, and the unrelated 199-test recorder suite need not be repeated.

Independent evidence: `capture-provenance-audit.json` verifies the original SSH stdout stream, capture script and per-venue file hashes against the receipt, contiguous source indices, monotonic receives, and exact raw payload/receive timestamp projection from the original stream. `final-bundle-provenance-audit.json` verifies receipt identity, every source file/frame hash, full original capture retention and all 13 expected symbols per venue. Counts: Binance 13781, Bybit 1144, OKX 1515, Kraken 15528. Kraken has 13 initial snapshots and 15489 deltas with no sequence gaps; the captured BTC snapshot has 1809 bid and 1389 ask levels. The builder preserves raw strings, symbols, prices, sequences and exchange timestamps, including control frames. Repeated complete cycles begin with the original per-product snapshots; no synthetic frames are claimed as captured data.

## Controls and deployment readiness

Positive controls exercise all four real production pipelines, frame counting, nonzero top writes and cleanup. Negative controls deliver malformed JSON through the actual production decoder and a changed Kraken sequence through the actual production book handler, and require failure. Other controls reject a changed production source, changed bundle bytes, threshold failures, missing lag windows and forbidden network operations. The newly found selftest threshold-count regression was fixed and actual --selftest invocation is now tested.

For first deployment, frame BEFORE script is sound: the frame has an independent stdlib hash/gzip/JSON after-check that needs no not-yet-installed script; the script then runs its own production+bundle+pipeline --selftest. Both entries keep restart=null. Runtime --frames-selftest and --selftest plus remote hash verification remain useful checks after staging. No unused/null after-check is needed.

## Limits and next step

The runtime JSON explicitly reports incomplete RC-KR4 acceptance. The transport is in-memory and excludes actual websocket framing/network work. Temporary output does not establish production NVMe storage latency. Repeating a real quiet-market capture at cascade message rates does not reproduce every cascade's size/depth mix. The startup cross-venue REST price check is bypassed deliberately for offline historical replay.

Next: root deploys only the cleared script and gzip through sync_state.py deploy, then runs the unchanged 120 s default command on native router arm64 and retains every result. No full-duration router result is asserted by this pre-run audit. The first-day live requirement remains open; root's first ten-minute proof already retains unflagged Binance 43.499 ms and Kraken 20.541 ms p99 exceptions. Those observations must not be erased or relabeled GREEN even if this scoped replay passes.
