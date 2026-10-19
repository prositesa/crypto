# Independent Kraken split source review — 2026-10-19

Decision: SOURCE REVIEW CLOSED. The frozen three-file candidate below has no outstanding code-review blocker. Controlled local staging is cleared; ordinary manifest tests and router after-checks remain mandatory. This is not a runtime/live acceptance claim. This reviewer changed no split-work source, canonical recorder source or manifest and made no router call during the benchmarks.

## Frozen source and required staging

| Source | SHA256 |
|---|---|
| xv_tops.py | 99d986e02fecef0dcc49c4fed6473d4c6035b452059a637bbda32a2f0a290b2a |
| start-recorder.sh | 10c11650d449c2c45570f05c20aa7766dd6ada3d33fbd0ab317e98024e4cf12a |
| restart-recorder.sh | 22ac23259f3775fbe209c556aeeee58bd922402068c717f2009f3ecdbce267ee |

In addition to these three sources, stage the five changed local test files: tests/test_xv_tops_rev.py, test_start_recorder.py, test_restart_recorder.py, test_split_workers.py, test_ready_queue.py; and test-inputs/ready-burst-frames.json. Their exact pins are in split-work/validation.json and the prepared stage_split.py checks all nine payloads, preserves old bytes, verifies old source hashes and leaves tape_recorder.py unchanged. Existing unchanged test files need not be replaced.

## Ownership and history correctness

The two Kraken sets are disjoint and exactly cover the original13: majors owns PF_XBTUSD/PF_ETHUSD, other owns the remaining11. Only majors subscribes/writes PF_USDTUSD. Own EX locks, raw/day gzip folders, summary folders and logs are distinct. Worker rows retain venue/gap=kraken and add worker; other venues retain their row/path contracts. WorkerSink rejects cross-partition book/index/gap writes. Every global gap source is scoped to owned products, plus the majors index: start, reconnect, disk reserve, silence and clean-stop flushing. The direct reserve and silent paths were reviewed; this is not merely an open_gap wrapper.

The initially found migration gap omission is fixed: start_record_ms uses the latest valid own-worker OR preserved legacy tail, and only absent history falls back to now. This covers initial empty worker folders and rollback-to-legacy followed by a later split. Legacy files are read, not moved or rewritten for migration. Majors alone maintains legacy finished-day gzip and summaries, preventing an abandoned final legacy day; other never maintains those outputs. Active worker maintenance remains separate, so there is no shared active day-file/rotation/summary writer.

The explicit offline --layout and split-work/DESIGN.md document the raw union [legacy kraken, kraken-btc-eth, kraken-other], matching1s-summary union, per-worker lag provenance and single index. Existing product/Lab consumers are described as unbuilt; automatic integration is not claimed. Root must retain this contract in the existing HANDOFF/spec notes so later readers do not silently keep a legacy-only glob.

## Lock, stop and rollback safety

New Kraken workers acquire own EX then shared legacy gate before opening/rotating their log or day files. The initially found logger-before-lock race is fixed, with duplicate/legacy-refusal controls. Shared gating never rewrites the old pid line and excludes the legacy EX writer. A refused worker releases its own lock.

The helper checks every tape/other venue/legacy/new-worker lock before sending any SIGTERM. For a new shared-gate holder, the recognized worker command must separately own the corresponding own pid lock naming that same pid. Stale legacy PID text is ignored only after validating all new holders. Unknown/mixed or recognized-but-unowned holders refuse before stopping any healthy process. Any valid subset of new workers is supported, so a single-worker failure remains recoverable. Partial-start rollback stops that valid subset and restores legacy starter/source behavior.

Generic rollback still covers all four original files (helper, starter, tape source, xv source) with the1800s age bound; tape was not permanently removed from rollback. Root's final pre-split evidence records the unrelated tape backup3471s old, safely beyond that bound. No unrelated tape rewrite is needed to refresh a backup.

Cancellation of an asyncio.to_thread wrapper is not sufficient to finish its worker thread. The final finish() now awaits shutdown_default_executor BEFORE closing own EX; main closes the legacy SH only after finish. The focused real-flock/thread proof verifies rollback cannot acquire either gate beside cancelled-but-still-running legacy maintenance.

## Confirmed scheduling mechanism and fix placement

The independent zero-I/O genuine-frame diagnostic reproduced a ready-recv event-loop starvation mechanism:30000 immediate frames gave production lag192.227ms and no progress sentinel ticks; transport-yield64 restored progress with production p99<=1.347ms and the same exact frame count/CPU. This demonstrates a mechanism, not actual live queue depth or the sole cause of the retained live failures.

Final production placement was read directly: received_since_yield resets per connection; loop head awaits sleep(0) after64 received frames, then rechecks stop before another receive. Count increments immediately after successful recv, before decode. Thus None/control/malformed and caught-handler-error continue paths cannot bypass fairness. Deterministic ready-only transport tests use a call_soon heartbeat, require exact count and progress gaps<=64, and disable ONLY production sleep(0) as the negative control. Book, genuine control, malformed/pong and handler-error paths all have positive/bypass cases; no timing-threshold relaxation is used.

The ready fixture's64 book payloads and one historical genuine subscribe control were independently matched by source index to their declared original files, with both source hashes checked (tests/split-ready-fixture-audit.json). The control comes from the older declared capture, not the current all13 bundle; it is not fabricated.

## Verification evidence

Helper's split-work/validation.json binds the final source/test pins and records:89 XV checks PASS2.547s on final source including yield; deterministic fairness1 test/8 subcases PASS0.044s;12 functional split checks PASS0.055s; affected starter9 PASS57.897s, restart11 PASS126.034s, and migration4 behavior cases within the recorded15-case run PASS59.985s. Earlier cleanup/expectation mistakes remain identified in that receipt and are not labeled successful evidence. No unrelated217-test catalogue was repeated by this reviewer.

Independent final-source verification additionally ran the ten focused baseline replay checks against the frozen split source in pinned offline Linux Docker, then actual production --selftest:10 PASS5.304s and17/17 source selfchecks PASS, exit0. Exact command/hashes/output are tests/final-source-baseline-harness.json/.log. Only the baseline harness SOURCE_SHA was updated after preserving the exact prior EE83 version and test in harness-history/before-split-source-pin. New harness SHA819951b2c7624429bc442e66abaf6b14547e07b5d73213369aa4a61fae22d842; frame and focused test hashes are unchanged. This harness must be deployed after the production source99d986, so its guard can validate the installed code.

## Controlled deployment and remaining acceptance

The prepared stage_split.py and dedicated docker_split_replay_unittest.py were read-reviewed. The wrapper compares staged script/source/frame with reviewed shadow bytes before pinned --pull=never/--network none Docker, narrow read-only mounts and /tmp scratch; mismatch/error/timeout fails. The final staged split-harness wrapper checks now pass as recorded in the addendum below; the Windows infrastructure hang remains separate INFRA evidence.

Keep auto_deploy=false for migration. Install helper first (restart=null), then starter with its TEMPORARY restart=null, then xv source as the final changed live source/restart hook. Otherwise the new starter would call the old CLI, or the new helper would expect five workers from the old starter. Once successful, restore the usual per-entry restart metadata for future partial updates. Never refresh unrelated tape bytes/backups as part of this migration.

Required next evidence: normal staged-file deploy tests and router offline selfchecks, exact remote hashes and empty dry-run; new-source paced Binance/Bybit/OKX measurements, and simultaneous two-worker Kraken group at aggregate6000frames/s for120s with independent exact routing/counts, all13 plus one index, each worker CPU<=0.7 and p99<=20ms, aggregate CPU visible. Then required live/first-day verification remains open. The final old-source live baseline (Binance75 unflagged and9 flagged, max118.473ms; Kraken3 unflagged, max28.646ms) and original RED replay receipt remain preserved. No source limit was loosened and the accepted60-day evidence clock has not started.

## Final split-replay harness closure

SPLIT HARNESS REVIEW CLOSED with no outstanding code blocker. Independently read final script and tests and computed exact hashes:

| Artifact | SHA256 |
|---|---|
| split-replay-work/xv_split_replay.py | dd7c89c9535dfe9a5497c9887379f1328e5988bb0984584608fc0d6fb7823357 |
| split-replay-work/test_xv_split_replay.py | 221fdefe80bb59a7be5c439e29f9f2a2c0932d3322536974016278e1ed3e7305 |
| current docker_split_replay_unittest.py (staged receipt) | fea36edf679719680c36706feb5b12cc3aa6ba7315f8721cb2f7278a3b5ac6fa |

The harness pins reviewed source99d986 and original bundle00b256, validates a literal13-product set and literal PF_USDTUSD, and runs two fresh spawned processes after BOTH are ready. Each genuine original global frame index has one owner and one due time from the shared epoch at aggregate6000/s; parent independently checks count and index hashes, including same-count omission/duplication negatives. It uses actual global KrakenFeed subclass/super.handle (not the bypassed FEEDS path), WorkerSink, worker DayFile/maintenance, lag and CPU functions. Parent rechecks actual worker thresholds instead of trusting a claimed pass. Full120s requires>=11 actual production lag windows plus complete independent terminal sampling; child readiness failures and post-result nonzero exits fail closed. FX/data-drop/malformed/seq-gap/unknown-control negatives and missing literal products cannot pass.

Agent's pinned Linux Docker result is11/11 tests PASS2.781s. I independently read the actual simultaneous short smoke:720/720 frames =204 majors +516 other, exact received/decoded/handled/production counts; equal shared epoch/deadline; both child exit codes0; majors two books+one index, other11 books+zero index; no errors/problems. This is behavior proof, not native120s performance acceptance.

The dedicated wrapper initially lacked the versioned offline dependency bootstrap; root corrected it BEFORE its staged run. I reread the current wrapper and tests/staged-split.json: its temporary versioned receive-API stub is explicit, source/runtime guards remain unchanged, no download occurs, and exit0 binds source/script/frame bytes. The staged wrapper's11 tests pass. Actual router after-checks and performance run use installed real websockets17.2. The separate native Windows wakeup/socketpair hang is retained as INFRA, not called GREEN; target Linux Docker evidence is green.

All source/harness code-review blockers are closed. Root may publish the staged bytes and deploy in the controlled order, then record native120s group performance and new live behavior. No full RC-KR4 acceptance, production storage claim or60-day-clock start follows from these short tests.
