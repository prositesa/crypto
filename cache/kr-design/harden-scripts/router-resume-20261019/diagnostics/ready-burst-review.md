# Ready-queue starvation diagnostic — 2026-10-19

Demonstrated mechanism: unchanged production run_venue can monopolize its event loop when recv completes synchronously for a backlog. This is not proof of the actual live queue depth or the sole cause of the retained live latency failures.

The isolated pinned Python 3.14.8 Docker run used the genuine captured Binance raw cycle, actual production run_venue/decode/BinanceFeed/Sink/flusher/lag_reporter, and in-memory day-file writes. No disk/fsync or live network/locks were involved. Source SHA46b6253f9fb9d96ce8c0cb5a1af0280675322e27ec53c104973e24ba2f3a3859 and frame SHA00b256ff8626431c1b7fac00c90cef3513b10e6d16d3e31bac5cb7a3ce1e8c7f were verified before execution.

| Transport control | Exact frames | Delivery s | CPU s | Sampler worst ms | Production lag p99 ms | Progress ticks during delivery |
|---|---:|---:|---:|---:|---|---:|
| Always ready; no forced yield | 30000 | 0.202150 | 0.20 | 193.234 | 192.227 | 0 |
| Yield every16 ready frames | 30000 | 0.197085 | 0.20 | 0.571 | <=0.382 | 156 |
| Yield every64 ready frames | 30000 | 0.197054 | 0.20 | 1.412 | <=1.347 | 94 |
| Yield every256 ready frames | 30000 | 0.193305 | 0.19 | 5.162 | <=5.145 | 39 |

All cases counted every frame, wrote real top rows and had no task error. The original production loop was never edited by this diagnostic. Only the fake receive transport's scheduling changed in mitigation controls; actual captured text and production processing stayed the same. The original paced benchmark normally awaits a future deadline and therefore does not expose this always-ready branch.

The laptop's actual Python3.14 asyncio.wait_for source confirms the timeout>0 branch is `async with timeouts.timeout(timeout): return await fut`; an already-complete coroutine need not suspend. Await syntax alone therefore does not guarantee fair scheduling. The Docker reproduction independently exercises that behavior with the pinned runtime.

Recommended implementation, authorized by root after seeing the result: cooperative asyncio.sleep(0) after at most64 received frames, at loop head before another receive, reset per connection, with a stop recheck. Increment after successful recv before decode/handler; malformed/control/handler-error continue paths must not bypass the yield. A deterministic call_soon progress sentinel can test fairness without machine-specific millisecond assertions, with a bypass-zero-sleep negative control proving the test detects removal. The split helper owns source edits and these focused controls.

This evidence does not establish live backlog size, remove websocket/storage limitations, or waive any recorded live window. It also does not blame or clear production fsync. Root retains before-split live baseline (60 unflagged Binance >20ms,7 flagged >50ms,max118.473ms; Kraken3 unflagged,max28.646ms), the earlier10-minute proof and original replay results. Actual paced capacity and new live verification remain required after the reviewed fix/split, with unchanged20ms/.7core limits.

Files: ready_burst_repro.py, ready-burst-command.json (exact argv/script hash/exit0), ready-burst.stdout.json, ready-burst.stderr.log. No new router calls or production edits were made by this reviewer.
