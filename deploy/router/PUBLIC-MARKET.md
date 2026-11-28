# Public market collector

Owner: Root Codex01a20925 / win-naji, CODEX-ORDER-DATA-THEN-P5-20261124.
It runs on trader-vps: its live Binance top-50 trade recording held 816 MB compressed for
2026-11-25 (measured read-only on 2026-11-26, ALL-TRADES-ALL-VENUES-20261126).

`scripts/public_market_recorder.py` is a keyless standalone collector beside the
existing tape recorder. Both are permanent: the product's hub never takes over
their recording (HOT-TAPE-KEPT-20261126). It has no account, order, credential
or paid endpoint. Like the tape recorder, its host timestamps describe receive
time and pacing, and supply no execution clock or trading authority.

- The pinned inventory `/data/recorder/market-symbols.json` holds exactly fifty
  Binance USDT perpetuals, ranked once by 24-hour quote volume (2026-11-24) and
  deployed from `.cache/integration/public-market-20261124/pinned-market-symbols.json`;
  no command rewrites it. Only `live` and `reconcile` read it (`--inventory PATH`);
  `ratios` and `history` take no inventory. The history downloaders no longer use it:
  trade history is the whole history of every listed and delisted crypto USDT- and
  USDC-margined perpetual on all four venues, kept on the USB history disk under
  `/history/archive` by the supervised modes `mirror`, `venues` and `archive`,
  compared with the live symbols by `reconcile` and rolled off a year at a time by
  the daily `roll` mode
  (HISTORY-FULL-ON-USB-20261127, HISTORY-ROLLING-YEARS-20261127; commands and
  config in PUBLIC-HISTORY.md). The live subscription still uses it
  today; live recording is to get its own list of every listed USDT- and
  USDC-margined perpetual contract per venue (ALL-TRADES-ALL-VENUES-20261126,
  still to build).
  The previous approximate396GB measurement is not a measurement of a newly
  selected list; list its actual archives before starting the large download.
- `ratios` captures current Bybit account ratios and OKX contract long/short and
  taker buy/sell volumes. OKX's five-minute data is requested first. The complete
  public Bybit linear-perpetual and OKX support-coin catalogues determine scope.
  After an outage longer than one page it walks back to its own durable frontier;
  a range the exchange no longer serves is kept as `gaps` in its progress file,
  and recording of newer rows continues.
- `history` walks all returned history, with durable per-series progress after
  data publication. Heavy work is restricted to21:00–03:00UTC (midnight–06:00
  Riyadh). Bybit periods:5min/15min/30min/1h/4h/1d; OKX:5m/1H/1D.
  Completed histories get later catchups, except the five-minute series (OKX 5m,
  Bybit 5min): after the backfill, one catchup that starts while `ratios` holds its
  own frontier bridges the two, then only `ratios` writes their newer rows, so no
  row is fetched and written twice. An empty response records only what the
  endpoint returned, not a promise of unavailable exchange history. OKX answers an
  end time older than its served window (measured 2026-11-28: 5m about 48 h, 1H
  about 30 days) with 50030 `Illegal time range`; only that exact answer, on a page
  with an end time, ends a walk like an empty response. A bridging catchup that can
  no longer reach its old frontier hands the series to `ratios` with the missing
  range kept as `gaps` (it stays incomplete).
- `live` starts the pinned Binance routed `/market/stream` aggTrade subscription
  and Bybit's public linear trades. Bybit taker base/quote amounts are computed
  from the documented taker side, with bounded trade-ID duplicate suppression.
  They are labelled **observed_live_stream**, accompanied by explicit gap rows;
  they are not advertised as complete exchange archives. Today Bybit keeps only
  these 5-minute taker buckets, not the raw trades, and only for USDT linear
  perpetuals. Full Binance daily verification/gap repair, Deribit/DVOL and
  archive downloading remain to wire.
- Live trades of every venue: the decision requires the live public trade stream
  of every listed USDT- and USDC-margined perpetual contract on Binance USD-M,
  Bybit, OKX and Kraken to be recorded 24/7 in compressed day files, with no
  coin-margined, dated or spot contracts (ALL-TRADES-ALL-VENUES-20261126,
  ALL-TRADES-SCOPE-PERPETUALS-20261126, COIN-M-REMOVED-20261127). Kraken is
  already recorded by the tape recorder (every PF_ trade feed). Still to build
  here: the separate live symbol list, the USDC-margined perpetuals (today the
  selection takes only USDT perpetuals, and Bybit only USDT linear ones), raw
  Bybit trades, the OKX trade stream, and a Binance subscription split over
  several connections within 1,024 streams each. The owner measures one day
  per venue first; the storage governor and the NVMe free-space floor apply, and
  the owner asks the user when the floor comes near. A live trade file is the
  only copy unless that symbol-day of that venue has its own verified archive
  file; only then may it be pruned.

UTC day folders contain verified immutable `.jsonl.gz` batches. Publication
fsyncs and reads back a unique temporary file before linking the final name;
existing bytes are retained. Progress follows durable data. A restart gap begins
at the last saved stream timestamp. The reserve is the existing10% filesystem
floor plus20GB; refusal deletes no history. Still open for the wider live
recording: the one-day-per-venue measurement (compressed size, batch count and
router load), AUTOSTART and the official deploy manifest and restart (below).

Linux only. `--selftest` is an offline temporary-directory publication check.
Meaningful unit checks include real compression/fsync/publication failure,
the physical process lock, cursor order and official response-shaped fixtures.
Required qualifying x86/native checks, independent review, official deploy
manifest/restart integration, AUTOSTART and early-monitor wiring remain OPEN.

Contracts checked2026-11-24:
[Bybit account ratio](https://bybit-exchange.github.io/docs/v5/market/long-short-ratio),
[Bybit public trades](https://bybit-exchange.github.io/docs/v5/websocket/public/trade),
[Bybit heartbeat](https://bybit-exchange.github.io/docs/v5/ws/connect),
[OKX trading statistics](https://www.okx.com/docs-v5/en/#trading-statistics-rest-api),
[Binance routed streams](https://developers.binance.com/en/docs/products/derivatives-trading-usds-futures/websocket-market-streams/Important-WebSocket-Change-Notice).
