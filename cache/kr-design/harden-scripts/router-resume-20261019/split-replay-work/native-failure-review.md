# Native short selftest: actual failure and controlled diagnostic

The immutable `../native-selftest/attempt2/result.json` records the original `dd7c89...` harness failing on the actual arm64 router with installed WebSocket 17.2. All 720 original messages, semantic checks, original-index hashes, output ownership, 13 products, FX ownership, terminal samples and child exits were correct.

| Worker | Frames | CPU cores | p99 ms | Samples | Failed checks |
| --- | ---: | ---: | ---: | ---: | --- |
| BTC/ETH | 204 | 0.666667 | 58.026921 | 6 | p99 |
| Other 11 | 516 | 0.916667 | 72.941200 | 4 | CPU and p99 |

No native 120-second performance pass follows from these results. No limit or sample should be waived, and production code should not change to fit the 120-ms smoke.

Concrete startup-fidelity difference: production `main()` launches `run_venue` first. `NameCheck.accepted()` calls `_mids()`, which awaits `asyncio.to_thread(self.fetch, venue)` at source line 1215. The first call initializes the default executor synchronously before WebSocket data can start, and before the lag task starts sampling. Replay replaces that admission with immediate `OfflineNames.accepted()` and launches maintenance before `run_venue`. Consequently maintenance initializes that executor after the replay epoch and first sampler start. This difference was a partial hypothesis, and native timing refuted it as the sole cause of the observed spikes.

`profile_executor_setup.py` measures the first and second `to_thread(noop)` calls after importing the exact pinned production source, with a concurrent 10-ms sampler. It also measures synchronous time inside `run_in_executor`, and reports whether `concurrent.futures.thread` was already imported. This diagnostic consumes no frame and calls no network, live lock, production main or filesystem writer. Pipe the script over SSH stdin to the installed Python after existing root benchmarks finish:

```text
/data/recorder/venv/bin/python -I -B - --production /data/recorder/xv_tops.py
```

The isolated x86_64 Docker control is saved in `executor-cold-warm-local.json`. Its module was initially absent; first synchronous executor setup cost 1.749273 ms versus 0.041192 ms for the warm call. That establishes the structural difference on the local runtime, not the native 50–70-ms cause. Root owns native execution and receipt collection.

Root's native control in `../diagnostics/native-executor/stdout.json` measured only 5.747-ms synchronous cold executor setup versus 0.0748 ms warm, with 1.024-ms versus 0.534-ms sampler delays. That cannot explain the native 58–73-ms spikes. Executor prewarming was therefore rejected and is not in the harness.

A second concrete cold path is the synchronous `datetime.strptime` in the first `DayFile._open` at source line 630. The extended diagnostic profiles that exact conversion without opening a file. Local `executor-cold-warm-local-v2.json` measured cold 9.418587-ms CPU/wall versus 0.021342 ms warm. Native `../diagnostics/native-executor-strptime/stdout.json` measured cold 38.975-ms wall / 37.43-ms CPU and a 29.125-ms sampler delay, versus warm 0.0587-ms wall / 0.242-ms delay. This substantiates a significant cold first-file conversion delay. It belongs to the real first snapshot and remains inside measurement.

Root approved, and `router_tests` reviewed, a 10-second selftest matching the actual production p99 window. With only six/four 10-ms samples, nearest-rank p99 in the original 120-ms test equals the observed maximum; it was an artificially stronger window than the product's 10 seconds. The new selftest includes all cold initialization and first-snapshot work, all actual messages, samples, maxima and CPU, with no prewarming or threshold waiver. It additionally requires one real production lag row. All native 120-second guards remain unchanged. Thirteen focused Linux controls and an actual two-spawn 10-second/60,000-frame smoke passed, saved separately in `docker-*-10s` receipts. The original native 120-ms RED receipt remains unchanged.
