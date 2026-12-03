# KR6 public-read error fixtures

These five files are byte-exact copies of the existing
`.cache/kr-design/kraken-api/fixtures/` captures. The original capture README identifies them as
LIVE keyless captures from the Windows laptop on 2026-10-16, not router captures. Their original
source URL, capture time and trim labels remain in each file's header. No account, key, signature
or private feed was used.

| File | Original source label | Trimmed |
|---|---|---|
| `error_candles_bad_resolution.json` | charts trade candles, invalid resolution | no |
| `error_funding_hist_not_perp.json` | historical funding, non-perpetual symbol | no |
| `error_orderbook_unknown_symbol.json` | public orderbook, unknown symbol | no |
| `error_unknown_path.json` | unknown public API path | no |
| `ws_errors_and_book_sol.json` | public WS alerts and SOL book sequence | yes |

The complete retained WS file is copied, but these tests consume only its alert frames. Its book
rows are not replayed and receive no book-depth or full KR6 acceptance credit.

History text/plain 429 with `rate-limit-reset`, Cloudflare 1015/403/429 and malformed/unknown
switch cases are synthetic DOC/policy cases written explicitly in the tests. They are not LIVE
captures. The reset header is a duration in seconds. The constructor's `public_rps` default 2 is
the planned product policy, not a newly registered setting or a runtime adoption receipt.
