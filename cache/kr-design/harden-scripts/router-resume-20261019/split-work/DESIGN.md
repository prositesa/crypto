# Kraken recorder split — shadow candidate, not deployed

Trigger: retained unflagged LIVE loop-p99 observations exceeded20ms (Kraken20.541ms; Binance43.499ms). PLAN LA-KR7 requires the Kraken BTC/ETH versus other-eleven split before the60-day evidence clock starts. The original Kraken replay's scoped pipeline pass does not erase live failures. No live-acceptance or clock-start claim is made here.

## Exact ownership and row contract

`xv_tops.py --layout` returns the offline machine-readable layout (schema1), without a network request, lock, or data write.

| Process command | Book symbols | Index | Lock | Raw + daily gzip | 1s summaries | Log |
|---|---|---|---|---|---|---|
| `--venue binance` | existing13 | none | `.xv-binance.lock` | `xv/binance/` | `xv-1s/binance/` | `xv/binance.log` |
| `--venue bybit` | existing13 | none | `.xv-bybit.lock` | `xv/bybit/` | `xv-1s/bybit/` | `xv/bybit.log` |
| `--venue okx` | existing13 | none | `.xv-okx.lock` | `xv/okx/` | `xv-1s/okx/` | `xv/okx.log` |
| `--worker kraken-btc-eth` | PF_XBTUSD, PF_ETHUSD | PF_USDTUSD | `.xv-kraken-btc-eth.lock` | `xv/kraken-btc-eth/` | `xv-1s/kraken-btc-eth/` | `xv/kraken-btc-eth.log` |
| `--worker kraken-other` | PF_ZECUSD, PF_SOLUSD, PF_XRPUSD, PF_NEARUSD, PF_HYPEUSD, PF_DOGEUSD, PF_STRKUSD, PF_LINKUSD, PF_BNBUSD, PF_TAOUSD, PF_ADAUSD | none | `.xv-kraken-other.lock` | `xv/kraken-other/` | `xv-1s/kraken-other/` | `xv/kraken-other.log` |

Paths in the table are relative to the existing tape root (normally /data/tape). Kraken sets are disjoint and their union is exactly the original13. There are five XV workers plus the separate unchanged tape recorder. All new Kraken raw top/index/lag/gap rows add `worker` with the explicit partition name; their existing `venue` or `gap` remains `kraken` and old field meanings/units remain unchanged. Other venues' row schemas and paths are unchanged. Kraken 1s top summaries preserve the worker field; raw gap rows remain in summaries.

Only the majors process subscribes the PF_USDTUSD ticker. Every worker-wide gap is expanded into one ordinary symbol-scoped gap per owned book, plus PF_USDTUSD for the majors owner. This includes start, reconnect, disk reserve, silence and open gaps at clean stop. A majors failure does not invalidate the other11, and an other-worker failure does not invalidate the index. The next owned symbol top is still forced after its gap.

## Required downstream handoff

The Kraken RAW history input is the union of **xv/kraken/** (legacy) + **xv/kraken-btc-eth/** + **xv/kraken-other/**. The matching summary history is **xv-1s/kraken/** + **xv-1s/kraken-btc-eth/** + **xv-1s/kraken-other/**. Readers retain original receive/exchange timestamps, use the worker field/file provenance for process-level lag, and apply each gap's symbol scope. They must never silently retain a legacy-only glob. Index history comes from legacy rows before cutover and majors rows afterwards; it is not independently duplicated in the other worker.

All SL-C7/SL-C10/SL-C12 reader rules remain: known state until the next row, UNKNOWN inside covering gaps and until the first following symbol top,250ms cross-venue timestamp pairing/freshness requirements, and flagged lag windows retained. Those product/Lab readers are not implemented by this router change. A read-only search of current src/, tests/ and docs/ found no existing hardcoded `/data/tape/xv`, `xv-1s` or `xv/kraken` consumer to update. KR10 and future Lab readers must adopt this explicit union contract; automatic integration is not assumed. Root records this handoff in existing HANDOFF/spec notes.

## Old/new exclusion, ownership and shutdown

A new Kraken process first acquires its own exclusive pid lock, then a shared flock on the old `.xv-kraken.lock`, without rewriting that old pid line. The original legacy recorder needs an exclusive flock on the same old lock, so old and new generations cannot overlap. Both new workers may hold the shared gate together. Refused or duplicate new workers release their own lock without opening or rotating their log or data files. Other venues retain their startup behavior.

Each worker exclusively writes/compresses/summarizes only its own active paths. **Majors alone** also maintains the preserved legacy Kraken folder's finished-day gzip and 1s summaries. The other worker never touches those legacy maintenance outputs. The shared gate excludes an old EX writer during legacy maintenance. Original read-back gzip/summary behavior, no age prune, reserve fraction0.10 and +20/+30/+60GB thresholds remain intact. Shutdown waits for the default executor (including cancelled-but-still-running legacy maintenance and nested summary work) before closing the own pid lock; the shared legacy gate closes only after that wait. Thus rollback cannot start the old EX writer beside in-flight legacy gzip/summary work.

First migration and later rollback-forward both anchor the new start gaps at the latest available own-worker or legacy history timestamp; only absent history uses now. Old tape rows are not moved, rewritten or discarded to create the split. Daily gzip preserves their original payload bytes under the existing verified compression rules.

## Restart/deployment boundary

The new helper preflights the tape lock, all three other-venue locks, the legacy Kraken lock and both new worker locks before any SIGTERM. A legacy lock may belong to the old exact `--venue kraken` command, or any valid subset of exact new `--worker` commands. Every new shared-gate holder must independently hold its corresponding own pid lock naming the same pid. Unknown/mixed holders or a recognized command without its own pid lock cause refusal before any healthy process is stopped. An old stale legacy pid is ignored only for fully validated new shared-gate holders.

Success requires recorder started plus five XV started lines. Generic four-file rollback remains: helper, starter, tape source and xv source, with the original1800s backup age bound. Root proved unrelated old tape backup age2640.85s before rollout; that source is unchanged and must not be rewritten merely to refresh a backup. Partial-start failure stops the valid new subset, restores the applicable previous files and starts the old generation, returning failure for operator attention.

Root owns controlled staging, manifest and synchronizer deployment. Bootstrap temporarily disables auto-deploy and places restart only on the final changed xv source while the dependent starter/helper/source are installed; afterwards the normal restart metadata is restored for future partial updates. No shadow file is a deployment authorization by itself.

## Acceptance still required

Linux tests cover retained XV behavior, all split gap causes/metadata, real flock exclusion, duplicate/legacy refusal before log ownership, migration history anchoring, single-owner legacy maintenance, shutdown join ordering, actual old-to-new restart, one-worker recovery, recognized-but-unowned gate refusal and partial rollback. The mandatory deploy wrapper still runs on final staged files; router selftest remains offline with no live lock or /data writes.

The independent reviewer reproduced a192ms event-loop starvation mechanism in the original ready-only receive loop using30000 genuine Binance frames and no disk IO. Production now cooperatively yields every64 received frames, at the loop head so control/malformed/handler-error continue paths cannot bypass it. A deterministic call_soon heartbeat control passes for genuine book/control, malformed/None and injected handler-error inputs; disabling only production sleep(0) makes the same control fail, with all1024 frames accounted for in every case. This proves the bounded scheduling mechanism, not that it was the only cause of every live lag observation.

Separate group replay must deliver the complete original captured Kraken stream at aggregate6000frames/s for120s simultaneously to both workers. All13 books and the single index must be routed exactly once, with per-worker loop-p99<=20ms and CPU<=0.7core, exact frame accounting, real120s pacing and aggregateCPU visible. The first24h LIVE checks and all four venues' nonzero traffic remain required. Recorded original failures stay RED evidence; limits are not relaxed and the60-day clock has not started.
