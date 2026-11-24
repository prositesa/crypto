# Public market collector preparation

Owner: Root Codex01a20925 / win-naji, CODEX-ORDER-DATA-THEN-P5-20261124.
This branch is preparation; deployment and the actual endpoint/stream trial are pending.

`scripts/public_market_recorder.py` is a keyless standalone interim collector beside
the existing tape recorder. It has no account, order, credential or paid endpoint.
Like that interim recorder, its host timestamps describe receive time and pacing,
and supply no execution clock or trading authority.

- `select --inventory PATH` pins exactly fifty currently trading Binance USDT
  perpetuals by measured 24-hour quote volume. Existing inventories cannot be
  replaced. Both the live subscription and the later archive job use that file.
  The previous approximate396GB measurement is not a measurement of a newly
  selected list; list its actual archives before starting the large download.
- `ratios` captures current Bybit account ratios and OKX contract long/short and
  taker buy/sell volumes. OKX's five-minute data is requested first. The complete
  public Bybit linear-perpetual and OKX support-coin catalogues determine scope.
- `history` walks all returned history, with durable per-series progress after
  data publication. Heavy work is restricted to21:00–03:00UTC (midnight–06:00
  Riyadh). Bybit periods:5min/15min/30min/1h/4h/1d; OKX:5m/1H/1D.
  Completed histories get later catchups. An empty response records only what the
  endpoint returned, not a promise of unavailable exchange history.
- `live` starts the pinned Binance routed `/market/stream` aggTrade subscription
  and Bybit's public linear trades. Bybit taker base/quote amounts are computed
  from the documented taker side, with bounded trade-ID duplicate suppression.
  They are labelled **observed_live_stream**, accompanied by explicit gap rows;
  they are not advertised as complete exchange archives. Full Binance daily
  verification/gap repair, Deribit/DVOL and archive downloading remain to wire.

UTC day folders contain verified immutable `.jsonl.gz` batches. Publication
fsyncs and reads back a unique temporary file before linking the final name;
existing bytes are retained. Progress follows durable data. A restart gap begins
at the last saved stream timestamp. The reserve is the existing10% filesystem
floor plus20GB; refusal deletes no history. Batch count/compaction and actual
router throughput still require measurement before24/7 deployment.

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
