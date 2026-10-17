"""MV1 scratch: GLOSSARY 2.1 rows, the 2.12 multi-venue codes and the 2.13 intent id v2."""

from pathlib import Path

p = Path("docs/GLOSSARY.md")
raw = p.read_bytes()
crlf = b"\r\n" in raw
s = raw.decode("utf-8").replace("\r\n", "\n")
reps = [
    (
        """| `MarginModel`, `CredentialKind`, `VenueDescriptor` | The margin arithmetic of a segment""",
        """| Reference symbol | The dash-free symbol a coin is known by to the brains, plans, armings, authority scopes and the portal's coin rows: the Binance USD-M USDT perpetual when that segment lists the coin, else the Bybit one, else `<COIN>USDT`. A `TradeIntent` carries it (`reference_symbol`) beside its listing segment (`venue`) and that segment's own `symbol`; the brains' scope is checked on it (`TradeIntent.authority_covers`), never on the venue symbol (multi-venue task MV1) |
| `AccountModes`, `VenueOperatingFacts` | Per venue account (one `AccountState` per `VenueId` in `RiskInputs.accounts`, holding only that venue's segments): its modes `one_way`, `single_asset_ok` and `trading_locked`, each true, false or unknown (an unknown refuses entries); the operating facts of one venue (network, degradation, inconsistency, reconciliation, unknown positions, clock, withdrawal permission, live lock) beside the global `OperatingFacts` (AI, database, audit, malformed AI answer). `trader_domain.risk_inputs` (multi-venue task MV1) |
| `VenueAuthorization` (`vau_`) | The authorization of ONE venue to trade live, minted by SYSTEM after that venue's gates pass; it binds the global `lva_` id, the venue, the account and key fingerprints, the signing algorithm (one of the venue's credential kinds), the permission-verdict and limit-set hashes, the clean reconciliation and the drill evidence. A LIVE entry on a venue needs the `lva_` and that venue's `vau_` (multi-venue plan conflict C12) |
| Trade binding | A trade stays on the listing segment of its first reservation: an intent on an existing `trade_ref` that names another segment is `RISK.VENUE_MISMATCH` (`risk_inputs.venue_binding_code`, multi-venue task MV1) |
| `MarginModel`, `CredentialKind`, `VenueDescriptor` | The margin arithmetic of a segment""",
    ),
    (
        """| `NTC.SELF_PAUSE` | G | ToolGateway | the AI pause expires (`ai.pause.max_s`) |
""",
        """| `NTC.SELF_PAUSE` | G | ToolGateway | the AI pause expires (`ai.pause.max_s`) |
| `NTC.VENUE_STATE_UNKNOWN` | V | VenueSupervisor | the venue's reads answer again and its reconciliation is clean (multi-venue task MV1) |
""",
    ),
    (
        """No-trade conditions `NTC.*` (scope G = global, S = symbol; they feed the entry gate and are cleared by the stated rule):""",
        """No-trade conditions `NTC.*` (scope G = global, S = symbol, V = one venue; they feed the entry gate and are cleared by the stated rule):""",
    ),
    (
        """| `RISK.NO_BRAIN_AUTHORITY` | R | an AI-book entry or increase without a valid covering decision of the brains (plan amendment 3) |
""",
        """| `RISK.NO_BRAIN_AUTHORITY` | R | an AI-book entry or increase without a valid covering decision of the brains (plan amendment 3) |

Multi-venue codes (multi-venue plan `.cache/mv-design/PLAN.md`, task MV1, 2026-10-16), appended after `SYS.AUDIT_WRITE_FAILED` whatever their domain (the catalogue is never re-sorted): the seven `RISK` codes below and `NTC.VENUE_STATE_UNKNOWN` (kind R, the no-trade table above). `RISK.ACCOUNT_MODE_UNSUPPORTED`, which the plan lists too, existed already and keeps its meaning, now on the account of any venue.

| Code | Kind | Meaning |
|---|---|---|
| `RISK.UNDERLYING_HELD_ON_OTHER_VENUE` | R | a position, working entry or reservation in the same coin exists on another venue (one bet per coin, plan conflict C8; a declared two-leg intent excepted) |
| `RISK.VENUE_NOT_ACTIVE` | R | the venue is not ACTIVE for entries (its state, the user's switch, or no valid `lva_` and `vau_`) |
| `RISK.VENUE_HALTED` | R | the venue is HALTED and waits for the user |
| `RISK.VENUE_MISMATCH` | R | an intent names another listing segment than the one its trade is bound to (a trade binds to the segment of its first reservation) |
| `RISK.INSTRUMENT_UNMAPPED` | R | the instrument has no confirmed coin mapping (the coin map, task MV2) |
| `RISK.ROUTE_NO_ELIGIBLE_VENUE` | R | the routing found no eligible venue for the entry (task MV4) |
| `RISK.ROUTE_DISLOCATED` | R | the venue's mid lies too far from the signal venue's mid (`route.max_cross_venue_dev_bps`, task MV4) |
""",
    ),
    (
        """| `trade_intent_id` | `ti_` + first 26 characters of Crockford base32 of SHA-256 of canonical `{v:1, strategy_version_id, book, symbol, action, trade_ref, target_ref, trigger_ref, leg}` | yes | see below |""",
        """| `trade_intent_id` | `ti_` + first 26 characters of Crockford base32 of SHA-256 of canonical `{v:2, strategy_version_id, book, venue, symbol, action, trade_ref, target_ref, trigger_ref, leg}` (`venue` is the listing segment; version 1, without `venue`, is retired since the multi-venue task MV1 of 2026-10-16) | yes | see below |""",
    ),
    (
        """| `live_auth_id` | `lva_` + ULID | no | |""",
        """| `live_auth_id` | `lva_` + ULID | no | the one global consent of every venue |
| `venue_auth_id` | `vau_` + ULID | no | one per venue, minted by SYSTEM after that venue's gates (multi-venue task MV1) |""",
    ),
]
for old, new in reps:
    assert s.count(old) == 1, old[:80]
    s = s.replace(old, new)
out = s.replace("\n", "\r\n") if crlf else s
p.write_bytes(out.encode("utf-8"))
print("ok", "crlf" if crlf else "lf")
