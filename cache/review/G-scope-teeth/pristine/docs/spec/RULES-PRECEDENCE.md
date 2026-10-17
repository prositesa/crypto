# Rules precedence (declared by the user on 2026-10-10)

**`docs/spec/master-prompt.md` (M§1 to M§87) is the SOLE product specification.** The user declared: everything that conflicts with it, and every product rule that is an addition beyond it, is cancelled.

Precedence from now on: master prompt, then the user's explicit later answers that do not conflict with it, then the code. The architecture documents in `docs/*.md`, `docs/spec/ai-native-spec.md`, `docs/spec/user-decisions.md` and `docs/spec/readme-answers.md` are reference notes: where they conflict with the master prompt, the master prompt wins and the passage is void.

## Void because it conflicts with the master prompt

| Void rule (where it was recorded) | Master prompt that replaces it |
|---|---|
| The AI owns its risk limits and the promotion policy; "AI authors and may loosen its own limits" (UD-17, RD-Q-06, RD-Q-10) | M§10, M§25, M§38: hard limits are configurable by the user, the Risk Engine is authoritative, the AI cannot override or modify them, research never modifies live risk limits |
| Real money from the first run, no staged allocation (RD-Q-29 clarification) | M§52, M§53: BACKTEST, SIMULATION, PAPER, CONTROLLED LIVE, FULL LIVE with configurable validation criteria; never learn by gambling with real money |
| Modes OBSERVE and SHADOW (A§21) | M§53: BACKTEST, SIMULATION, PAPER, LIVE (controlled, then full) |
| "The human performs exactly GO LIVE and STOP LIVE; the AI approves the promotion policy" (UD-17) | M§53 (promotion needs configurable validation criteria), M§77 (explicit user confirmation and LIVE TRADING CONFIRMATION before LIVE), M§54 (emergency controls) |

## Void because it is an addition beyond the master prompt (no longer a product rule)

- Isolation levels L1/L2/L3 for the AI process and any GO LIVE condition on them; a second factor, TOTP or passkey.
- The long GO LIVE "package" lines beyond the items M§77 lists (exchange, account, balance, risk per trade, maximum exposure, leverage, daily loss limit, withdrawal permission) and the typed phrase LIVE TRADING CONFIRMATION.
- Provider terms gate AP-40 (written vendor replies, recorded risk acceptance); providers follow M§4 and M§80 only: officially supported mechanisms, honest status, the sentence "Subscription integration unavailable through an officially supported mechanism." when a provider does not permit it.
- Soak requirements (24 h, 48 h, 7-day) and demo-account probe gates as product rules. M§84 and M§85 (do not continue until the previous phase passes its tests) remain the development method.
- Provider-specific lockdown probes, the probe plan PRB-nn, and every other gate in the architecture documents that the master prompt does not state.

## Still in force (stated by the master prompt)

Withdrawal permission disabled (M§56); the AI never receives secrets (M§56, M§57); exchange is the source of truth and reconciliation (M§20, M§65, M§66); idempotency (M§21); protective exchange-side orders (M§24); no martingale (M§26); the daily $3,000 and the $1,000,000 as benchmarks only (M§27, M§46, M§83); only the Execution Engine submits orders (M§58); structured JSON only (M§11); NO TRADE and fail-safe (M§15, M§55); no hallucinated data (M§73); the 20 phases and the development rule (M§84, M§85).

## Resolved on 2026-10-10

1. The software live lock "no live writes until the build's own phase gates 1 to 19 pass" (RD-Q-03) is kept as a DEVELOPMENT SAFETY only: it is not a user-facing feature and adds no product rule beyond the master prompt (M§84, M§85).
2. Hard limits (M§25) are not AI-owned and the AI cannot change them (M§10, M§38). The user delegated the choice of the STARTING numeric values to the assistant ("you are responsible"). Handling: at Phase 4 (risk engine) the assistant proposes conservative engineering defaults for SIMULATION and PAPER, labelled "proposed default, not financial advice, to be calibrated"; they carry no real money; before any CONTROLLED LIVE the limits are shown on the M§77 confirmation screen and take effect for real money only after the user's explicit LIVE TRADING CONFIRMATION; the user may change any value at any time in settings (M§81).
