# External capability adaptations

No external trading runtime or signer is installed by these adaptations. Native
Store, Risk, OMS and SafeBox remain the execution and financial authorities.

| Source | Pinned source | Adaptation | License and verification |
|---|---|---|---|
| CCXT | [4.5.94 / b5c816c9e3e4aadb089584fc02080b96a52cf15a](https://github.com/ccxt/ccxt/tree/b5c816c9e3e4aadb089584fc02080b96a52cf15a) | Venue-native account ledger/history request selection, pagination and field interpretation. Bybit implementation: `src/trader/adapters/bybit/recon_income.py` and `recon_reads.py`. Existing Binance income/history readers are reused. | Copyright © 2024 Igor Kroitor; [MIT](licenses/CCXT-MIT.txt). Focused checks: `tests/unit/adapters/bybit/test_recon_income.py`, `tests/unit/adapters/binance/test_recon_capability_reuse.py`; Linux qualification pending. |
| Hummingbot | [3351adad0a09f6a57a202219d3e52fe794672421](https://github.com/hummingbot/hummingbot/tree/3351adad0a09f6a57a202219d3e52fe794672421) | Executor-level weighted fill, fee and child-order summary idea, rewritten against our committed native Store rows in `src/trader/execution/summary.py`. This version retains canceled/replaced PRIMARY children and exact native quantity/fee arithmetic. | Copyright 2023 Hummingbot Foundation; [Apache-2.0](licenses/Hummingbot-Apache-2.0.txt). Focused checks: `tests/unit/execution/test_execution_summary.py`, actual PAPER service submission; Linux qualification pending. |

The corresponding OKX/Kraken read adaptations are in
`src/trader/adapters/okx/recon_reads.py` and
`src/trader/adapters/kraken/{recon_reads,history_parse}.py`, with focused checks in
`tests/unit/adapters/{okx,kraken}/test_history_reads.py`. Source and official API
references are recorded in those modules. Their Linux qualification is pending.

Changes and current limits: no CCXT/Hummingbot network execution, credentials or
tracking ledger is imported. PAPER's unavailable original target stays unknown,
fees stay in their actual currencies, and incomplete history is explicit. Maker
TWAP is still under implementation; this table does not certify any feature or
authorize LIVE activation.

Execution-report fees use the explicit `COST_POSITIVE` convention (charge positive,
rebate negative). Only the display projection flips LIVE OKX's native cash-flow
sign; original Store rows and financial accounting remain unchanged. Local
PAPER/SIM fills already use costs. TOOL v2 exposes the report using numeric
strings; v1 response bytes remain unchanged.
