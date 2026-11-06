# Captured 1h klines for the brain's scoring replay (task B3)

These three files are CAPTURED public Binance USD-M Futures data, not SYNTHETIC: trimmed copies of
`.cache/p4-design/techniques/raw/kl_{BTCUSDT,ETHUSDT,XAUUSDT}_1h.json` (git-ignored; tests never
read that path), which the Phase 4 design's techniques investigator fetched on 2026-10-15 with
public keyless `GET /fapi/v1/klines?interval=1h&limit=499` reads (its scratch `fetch_public.py`).

| file | symbol | rows | first open (UTC) | last open (UTC) | sha256 of the raw capture (first 16 hex) |
|---|---|---|---|---|---|
| `klines_btcusdt_1h.json` | BTCUSDT | 499 | 2026-09-24 11:00 | 2026-10-15 05:00 | `052bed15cd3c0306` |
| `klines_ethusdt_1h.json` | ETHUSDT | 499 | 2026-09-24 11:00 | 2026-10-15 05:00 | `a3a93f1f58236576` |
| `klines_xauusdt_1h.json` | XAUUSDT | 499 | 2026-09-24 11:00 | 2026-10-15 05:00 | `8c997f3978d4c2f2` |

Trimming: every row is kept, in order, with its first six columns only (open time, open, high,
low, close, volume, exactly the exchange's text); the close time, quote volume, trade count,
taker volumes and the ignored field are dropped. No row has a gap. The capture files are dated
08:04 local time (05:04 UTC), so the last row (open 05:00 UTC) was a FORMING bar when it was
fetched: the replay drops it and uses the 498 closed bars only.
