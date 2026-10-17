
Risk engine codes (Phase 4, task R2, 2026-10-15). The risk engine's closed set is `trader_domain.risk_codes.RiskCode`, in catalogue order: the no-trade conditions `NTC.STALE_MARKET_DATA`, `NTC.INVALID_PRICE`, `NTC.MISSING_ORDER_BOOK` and `NTC.ABNORMAL_LATENCY` (their values come from `NoTradeCode`, the market-data definition), `NTC.EXCHANGE_INCONSISTENT`, `NTC.EXCHANGE_DEGRADED`, `NTC.NETWORK_DOWN`, `NTC.RECONCILIATION_PENDING`, `NTC.RECONCILIATION_FAILED`, `NTC.UNKNOWN_POSITION_STATE`, `NTC.SYMBOL_REDUCE_ONLY`, `NTC.CLOCK_SKEW`, `NTC.DB_CORRUPTION`, `NTC.AUDIT_UNWRITABLE`, `NTC.WITHDRAWAL_PERMISSION_DETECTED`, `NTC.AI_UNAVAILABLE`, `NTC.MALFORMED_AI_RESPONSE` and `NTC.LIVE_NOT_AUTHORIZED` (all kind R), the `RISK` codes of the row above, the Phase 4 codes of the table below, then `MODE.STAGE_NOT_ELIGIBLE`, `MODE.BOOK_DISABLED`, `SYS.INTERNAL_FAULT`, `SYS.CONFIG_INVALID`, `SYS.CLASS_VIOLATION` and `SYS.AUDIT_WRITE_FAILED` (all kind R). Not given by the Phase 4 engine: `RISK.LIMIT_WEEKLY_LOSS` and `RISK.LIMIT_SYMBOL_CAP` (no weekly loss and no per-symbol cap in Phase 4, plan decision D-09), `RISK.LIMIT_AAL_MULTIPLIER` (the AAL factor has no producer yet, D-08) and `RISK.STOP_LOOSENING_REFUSED` (a widening stop runs the whole chain; the order manager of Phase 5 adds it). The verdicts are `APPROVED`, `APPROVED_CLIPPED` (smaller than requested: `RISK.SIZE_CLIPPED` plus the binding code of kind C) and `REJECTED` (plan decision D-03; REDUCED is not a verdict). Every code has one fixed sentence that carries no value. The set is append-only: a later phase adds its codes at the end.

| Code | Kind | Meaning |
|---|---|---|
| `RISK.LIMIT_CVAR` | R/C | the portfolio CVaR cap `risk.limits.max_portfolio_cvar_fraction` |
| `RISK.LIMIT_STRESS_LOSS` | R/C | the stress-loss caps, per position and in total (`risk.limits.max_position_stress_fraction`, `risk.limits.max_stress_loss_fraction`) |
| `RISK.LIMIT_FAMILY` | R/C | the risk cap of the contract family (`risk.limits.family.<family>.max_risk_fraction`) |
| `RISK.LIMIT_SECTOR` | R/C | the sector risk cap `risk.limits.max_sector_risk_fraction` |
| `RISK.LIMIT_UNDERLYING` | R/C | the notional cap of one underlying across the families `risk.limits.max_underlying_notional_fraction` |
| `RISK.LIMIT_MARGIN_BUDGET` | R/C | the margin budget `risk.limits.max_margin_fraction` |
| `RISK.LIMIT_LOSS_VELOCITY` | R | the loss-velocity trip `risk.limits.loss_velocity_fraction` |
| `RISK.LIMIT_CONSECUTIVE_LOSSES` | R | the consecutive-losses trip `risk.limits.max_consecutive_losses` |
| `RISK.STOP_TOO_TIGHT` | R | the stop is nearer than the ATR and round-trip cost floors |
| `RISK.STATS_UNAVAILABLE` | R | no usable volatility or correlation statistic for the candidate or a held symbol |
| `RISK.KELLY_NO_EDGE` | R in LIVE, I in the other books | no proven edge: a LIVE entry is rejected, BACKTEST, SIMULATION and PAPER size at the probe fraction |
| `RISK.KILL_SWITCH_ACTIVE` | R | a trip engaged the kill switch (the trip id in the detail, the trip's own code beside it, decision D-25) |
| `RISK.DELIVERY_TOO_CLOSE` | R | a delivery contract within `risk.limits.min_time_to_delivery_s` of delivery |
| `RISK.SESSION_CLOSED` | R | a TradFi underlying closed, unknown or within `risk.limits.tradfi_pre_close_cutoff_s` of its close |
| `RISK.FAMILY_NOT_ALLOWED` | R | a family outside `risk.limits.allowed_families` (an UNKNOWN family included) |
| `RISK.ACCOUNT_MODE_UNSUPPORTED` | R | multi-assets margin or hedge mode on the account (decision D-10) |
| `RISK.STATE_NOT_RESTORED` | R | a durable book whose risk state is not restored yet (decision D-01) |
| `RISK.PRICE_OUT_OF_BAND` | R | a LIMIT price outside the PERCENT_PRICE band of the mark |
| `RISK.TAKE_PROFIT_WRONG_SIDE` | R | a take-profit on the loss side |
| `RISK.LIQUIDITY_UNKNOWN` | R | a missing, stale or unknown liquidity input of an entry (plan amendment 1) |
| `RISK.VOLUME_TOO_LOW` | R/C | the 24 h quote volume is below `risk.limits.min_quote_volume_24h` (R), or the size is capped at `risk.limits.max_notional_share_of_volume_24h` of it (C) |
| `RISK.SPREAD_TOO_WIDE` | R | the spread is above `risk.limits.family.<family>.max_spread_bps` |
| `RISK.DEPTH_TOO_THIN` | R/C | the size is capped at `risk.limits.max_notional_share_of_depth` of the visible depth on its side |
| `RISK.LISTING_COOLDOWN` | R | listed less than `risk.limits.new_listing_cooldown_hours` ago |
| `RISK.NO_BRAIN_AUTHORITY` | R | an AI-book entry or increase without a valid covering decision of the brains (plan amendment 3) |
