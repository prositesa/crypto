# ALL-TRADES deploy notes (collected 2026-11-29 from the PR reviews and agents)

Merge order and hold: nothing merges before PR216 (hold announced to Root P5 in HANDOFF 2026-11-29).

Branches so far (all pushed, x86 GREEN unless noted):
- claude/kraken-live-crypto-20261129 (PR232): tape_recorder Kraken crypto-only + 300 s refresh. Head adfd5e3289.
- claude/recorders-l0-20261129: liquidation/deribit own copies (L0). Head 6982ed9b2e.
- claude/live-workers-20261129: live.json + check-config + per-venue workers (PR3). Head a12ab48e82.
- claude/live-start-modes-20261129: start script modes + parallel reload (PR4), stacked on PR3. Head 3caf914559.
- claude/live-bybit-pool-20261129: Bybit connection pool (PR5), stacked on PR3 (in progress).

Release and manifest (.cache/sync-router):
1. public_release_receipts.py names ONE release (CONFIG, PAYLOAD). Each deploy needs a release file whose PAYLOAD lists exactly the deployed files and four GREEN qualifications on the qualified head (keep the previous version in retired/).
2. tape_recorder row: PAYLOAD gets deploy/router/tape_recorder.py; check its after-command for a sha pin (the venues row pinned the old sha and rolled back until updated).
3. Deploy start_public_market BEFORE public_market_recorder (PR4 agent): the recorder row's restart uses multi-mode reload, which the old script lacks.
4. The first reload after the switch must list the retired 'live' together with live-binance live-bybit live-okx (live is stopped, never started; venue workers refuse to start while live holds its lock).
5. After L0 deploys, the public_market_recorder restart chain no longer needs to reload deribit and liquidations (they no longer load the recorder); their own rows restart them (restart liquidations, reload deribit).
6. New row live_config: repo/deploy/router/live.json -> /data/recorder/live.json, after = check-config on the router, restart null (workers re-read every 60 s).
7. Router container memory: trader-vps memory-high = memory-max = 14 GiB since 2026-11-29 (a deploy check failed at 12 GiB under throttling).
