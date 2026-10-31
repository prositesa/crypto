## Owner

Kimi Code session_bf64e024 (win-naji), within the user's 2026-10-31 independent logical-only assignment. Claude 85437152's earlier portal_view/guard_view fixes and all previous failure evidence are preserved.

## Scope

Pure Phase 17 display/notification contracts; no runtime integration, routes, I/O, deployment, LIVE or paid calls.

Original bounded files retained:
- `src/trader_domain/portal_view.py` and `tests/unit/domain/test_portal_view.py`: unit-aware PnL, freshness and formatting.
- `src/trader_domain/guard_view.py` and `tests/unit/domain/test_guard_view.py`: factual router-down protection evidence, further fixed by Claude.
- `tests/unit/ctl/test_stage_a_wiring.py`: the stale-history fixture repair contained from PR36.

Added by Kimi:
- `src/trader_domain/portal_codes.py` and `tests/unit/domain/test_portal_codes.py`: immutable Arabic/English text for every CURRENT `RiskCode` and `MissReason` member, exact native-enum set equality, missing-row refusal and validation.
- `src/trader_domain/notify_model.py` and `tests/unit/domain/test_notify_model.py`: 23 plan EventKinds, fixed Arabic template ids, urgency, urgent repeat boundaries, trade-summary coalescing, countdown/dedupe, amount-off redaction and a strict never-secret field allow-list.

## New checks

portal_codes on exact source `eea60c035a75a278130a6b51c883f44aa95106a7`:
- Host 16 passed; Ruff, format and strict mypy GREEN.
- x86 P17-PORTAL-CODES-A/B: 1393 passed each (new16 + architecture), zero other outcomes.
- Evidence `.cache/p17-full-closure/{portal-codes-host,portal-codes-native}.json`.

notify_model on exact source `8dfce5bf70933554bcebc15bd57c1697b15cd2d7`:
- Host 33 passed; Ruff, format and strict mypy GREEN.
- x86 P17-NOTIFY-MODEL-A/B: 1411 passed each (new33 + architecture), zero other outcomes.
- Evidence `.cache/p17-full-closure/{notify-model-host,notify-model-native}.json`.

Initial collection, fixture, match and formatting failures are retained in the evidence; no assertion was weakened.

## Explicitly still open

- No LEARN emitter or LEARN code vocabulary exists in the current source/effective learning plans. The portal_codes slice therefore covers only actual current emitters; full FN0 catalogue equality is NOT claimed and no LEARN values were invented.
- `admin_wire.py`, config-key integration and the rest of FN0 are not covered by this component.
- Prior portal_view/guard_view full-gate RED and the intermittent risk-scope failure remain historical evidence, not upgraded by these focused checks.
- Full authoritative gates, integrated independent review, verified merge and Phase 17 acceptance remain open. This PR stays DRAFT.
