# Native short selftest: actual failure and controlled diagnostic

The immutable `../native-selftest/attempt2/result.json` records the original `dd7c89...` harness failing on the actual arm64 router with installed WebSocket 17.2. All 720 original messages, semantic checks, original-index hashes, output ownership, 13 products, FX ownership, terminal samples and child exits were correct.

| Worker | Frames | CPU cores | p99 ms | Samples | Failed checks |
| --- | ---: | ---: | ---: | ---: | --- |
| BTC/ETH | 204 | 0.666667 | 58.026921 | 6 | p99 |
| Other 11 | 516 | 0.916667 | 72.941200 | 4 | CPU and p99 |

No native 120-second performance pass follows from these results. No limit or sample should be waived, and production code should not change to fit the 120-ms smoke.

Concrete startup-fidelity difference: production `main()` launches `run_venue` first. `NameCheck.accepted()` calls `_mids()`, which awaits `asyncio.to_thread(self.fetch, venue)` at source line 1215. The first call initializes the default executor synchronously before WebSocket data can start, and before the lag task starts sampling. Replay replaces that admission with immediate `OfflineNames.accepted()` and launches maintenance before `run_venue`. Consequently maintenance initializes that executor after the replay epoch and first sampler start. This is excluded admission setup leaking into the captured-message interval.

`profile_executor_setup.py` measures the first and second `to_thread(noop)` calls after importing the exact pinned production source, with a concurrent 10-ms sampler. It also measures synchronous time inside `run_in_executor`, and reports whether `concurrent.futures.thread` was already imported. This diagnostic consumes no frame and calls no network, live lock, production main or filesystem writer. Pipe the script over SSH stdin to the installed Python after existing root benchmarks finish:

```text
/data/recorder/venv/bin/python -I -B - --production /data/recorder/xv_tops.py
```

The isolated x86_64 Docker control is saved in `executor-cold-warm-local.json`. Its module was initially absent; first synchronous executor setup cost 1.749273 ms versus 0.041192 ms for the warm call. That establishes the structural difference on the local runtime, not the native 50–70-ms cause. Root owns native execution and receipt collection.

Pending the native control and independent review, the narrow fidelity repair is an awaited `asyncio.to_thread(noop)` before each child reports ready. It consumes no source frame, changes no timestamp, and leaves the first snapshot, all counted frames, all interval and terminal samples, CPU denominator, 0.7-core/20-ms limits, exact deadline and full native 120-second requirements intact. A focused test must assert executor readiness before the ready message while the production feed handler count remains zero; all real positive/negative pipeline controls must be rerun. No harness edit has yet been made at this checkpoint.
