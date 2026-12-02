# Captured Bybit and OKX order book frames (multi-venue task MV6)

These files are CAPTURED public data, not SYNTHETIC: the LA-MV1 captures of the multi-venue plan
(`.cache/mv-design/fixtures/bybit` and `.cache/mv-design/fixtures/okx`, git-ignored), copied here
BYTE FOR BYTE under new names. They were recorded on 2026-10-15 between 23:07 and 23:09 UTC from the
user's PC (not from the router) over one keyless public WebSocket per venue, 58 s each: Bybit
`wss://stream.bybit.com/v5/public/linear`, OKX `wss://ws.okx.com:443/ws/v5/public`. No key, no
login, nothing signed. Tests never read the `.cache` path, only these copies.

Each file is one JSON object: `header` (`source_url`, `params` = the subscribe message that was
sent, `captured_utc`, `trimmed`, `note`, and `stats` computed over EVERY frame of the window before
the trim) and `frames`, one per line, as `{"t": local receive ms, "msg": frame}`. A trimmed file
keeps a contiguous PREFIX of the frames of its topic; no frame is edited. `t` is the PC clock, about
1.1 s ahead of the venues.

| file | LA-MV1 source | what it holds | what it proves |
|---|---|---|---|
| `bybit_orderbook50_btcusdt.json` | `bybit/ws_orderbook50_btcusdt.json` | `orderbook.50.BTCUSDT`: the snapshot and the first 40 deltas (of 2102) | snapshot then deltas; `u` rose by exactly 1 on all 2102 deltas (U-11 evidence, one sample); quantity "0" deletes; 50 levels per side throughout |
| `bybit_orderbook1_btcusdt.json` | `bybit/ws_orderbook1_btcusdt.json` | `orderbook.1.BTCUSDT`: the first 12 frames (of 1371) | level 1 pushes snapshots only, `u` +1 per frame |
| `okx_books_btc.json` | `okx/ws_books_btc.json` | `books` `BTC-USDT-SWAP`: the 400-level snapshot (`prevSeqId` -1) and the first 12 updates (of 521) | every update has `prevSeqId` equal to the previous `seqId`; `seqId` jumps by more than 1; `checksum` 0 on every frame; no empty heartbeat in 58 s |
| `okx_books5_btc.json` | `okx/ws_books5_btc.json` | `books5` `BTC-USDT-SWAP`: the first 8 frames (of 430) | 5 levels per side, no `action`, no `prevSeqId`: every push is a snapshot |
| `okx_bbo_tbt_btc.json` | `okx/ws_bbo_tbt_btc.json` | `bbo-tbt` `BTC-USDT-SWAP`: the first 15 frames (of 977) | 1 level per side, no `action`, no `prevSeqId` |

Facts over the WHOLE window (checked again on 2026-10-23 from the untrimmed captures
`.cache/mv-design/fixtures/raw/raw/{bybit/ws_public_linear.json, okx/ws_public.json}` by replaying
every frame into a plain dictionary book): the Bybit 50-level book held exactly 50 levels per side
after each of its 2103 frames and the OKX 400-level book exactly 400 after each of its 522 frames;
no delete named a price the book did not hold; no book was ever crossed. This is the evidence for
the window rules of `src/trader_domain/ws_book.py` (OVER_DEPTH, UNKNOWN_LEVEL, CROSSED).

Not captured (the tests build these from the documents instead): a Bybit `u` = 1 restart snapshot
or delta, a Bybit level-1 snapshot pushed again with the same `u`, an OKX sequence reset (`seqId`
below `prevSeqId`) and an OKX empty heartbeat update.


KR5 (2026-10-24): kraken/sol_sample.json is the existing public PF_SOLUSD book
sample selected from .cache/kr-design/kraken-api/live/ws_errors_and_book_sol.json
(2026-10-16). Its source SHA256 is in the fixture. Decimal JSON numbers were read
directly as Decimal and written as strings, never through binary floats. This is a
small recorded sample: its original collector ALREADY trimmed the snapshot to25
levels per side and retained that fact in _trimmed_to_25_levels_from. The test
uses those prices/ids on an explicitly SYNTHETIC subset book; it earns no full
exchange-book replay credit. The original terminal sequence gap remains visible.
It is not the BTC/ETH 46,960-delta replay requested by KR5.
The original ws-probe.py kept only first samples and replay statistics for those
46,960 messages (14,025 ETH + 32,935 BTC); the raw sequence is not available.
Generated dict-oracle properties prove their own synthetic sequences and receive
no captured-replay credit. Full captured replay, full Linux gate and ARM stay open.
