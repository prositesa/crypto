"""Writes .cache/p4-impl/R2/mutations.json (the six mutations of plan task R2, then our own)."""
import json
from pathlib import Path

CODES = "src/trader_domain/risk_codes.py"
INTENT = "src/trader_domain/risk_intent.py"
LIMITS = "src/trader_domain/risk_limits.py"
RECORDS = "src/trader_domain/risk_records.py"
VERDICT = "src/trader_domain/risk_verdict.py"
T_CODES = "tests/unit/risk/test_reason_codes.py"
T_INTENT = "tests/unit/risk/test_intent_schema.py"
T_LIMITS = "tests/unit/risk/test_limit_set.py"
T_RECORDS = "tests/unit/risk/test_records.py"

M = [
    ("R2-M1", "a code removed: LIMIT_CVAR becomes an alias and leaves the catalogue (plan R2)", CODES,
     '    LIMIT_CVAR = "RISK.LIMIT_CVAR"\n', '    LIMIT_CVAR = "RISK.LIMIT_CORRELATION"\n', [T_CODES]),
    ("R2-M2", "an NTC value re-spelled: NTC.EXCHANGE_DEGRADED -> NTC.EXCHANGE_DEGRADE (plan R2)", CODES,
     '    EXCHANGE_DEGRADED = "NTC.EXCHANGE_DEGRADED"\n', '    EXCHANGE_DEGRADED = "NTC.EXCHANGE_DEGRADE"\n', [T_CODES]),
    ("R2-M2b", "a market-data NTC value re-spelled and no longer taken from NoTradeCode (plan R2)", CODES,
     '    STALE_MARKET_DATA = NoTradeCode.STALE_MARKET_DATA.value\n', '    STALE_MARKET_DATA = "NTC.STALE_DATA"\n', [T_CODES]),
    ("R2-M3", "one direction flipped: min_liq_buffer_ratio LOWER_IS_TIGHTER (plan R2)", LIMITS,
     '        "min_liq_buffer_ratio": _HIGHER,\n', '        "min_liq_buffer_ratio": _LOWER,\n', [T_LIMITS]),
    ("R2-M4", "the hash computed over unsorted keys: canonical_json sort_keys=False (plan R2)", RECORDS,
     '        plain(value), sort_keys=True, separators=(",", ":"), ensure_ascii=True, allow_nan=False\n',
     '        plain(value), sort_keys=False, separators=(",", ":"), ensure_ascii=True, allow_nan=False\n',
     [T_RECORDS, T_LIMITS]),
    ("R2-M4b", "the intent id over unsorted keys: trade_intent_id sort_keys=False (plan R2)", INTENT,
     '    text = json.dumps(fields, sort_keys=True, separators=(",", ":"), ensure_ascii=True)\n',
     '    text = json.dumps(fields, sort_keys=False, separators=(",", ":"), ensure_ascii=True)\n', [T_INTENT]),
    ("R2-M5", "a balance field added to AiRiskView (plan R2)", VERDICT,
     '    headroom: tuple[LimitHeadroom, ...]\n',
     '    headroom: tuple[LimitHeadroom, ...]\n    wallet_balance: ExactDecimal | None = None\n', [T_RECORDS]),
    ("R2-M6", "parse_float omitted from parse_intent_json (plan R2)", INTENT,
     '            parse_float=Decimal,\n', '', [T_INTENT]),
    ("R2-M7", "KELLY_NO_EDGE kind by book inverted (own)", CODES,
     '        return _R if live else _I\n', '        return _I if live else _R\n', [T_CODES, T_RECORDS]),
    ("R2-M8", "ApprovedOrderIntent.verify skips the hash comparison (own)", VERDICT,
     '        if self.approval_hash == UNSEALED or self.approval_hash != self.computed_hash():\n',
     '        if self.approval_hash == UNSEALED:\n', [T_RECORDS]),
    ("R2-M9", "verify_chain no longer checks the link to the record before (own)", RECORDS,
     '        if record.prev_hash != expected:\n', '        if record.prev_hash != expected and not record:\n', [T_RECORDS]),
    ("R2-M10", "a rejection accepted with any code, also an information code (own)", VERDICT,
     '            if not any(CodeKind.R in kind for kind in kinds):\n', '            if not kinds:\n', [T_RECORDS]),
    ("R2-M11", "the status hashed with the limit numbers (own)", LIMITS,
     '        return content_hash({"v": LIMIT_SET_VERSION, "limits": self.to_values()})\n',
     '        return content_hash({"v": LIMIT_SET_VERSION, "status": self.status, "limits": self.to_values()})\n',
     [T_LIMITS]),
    ("R2-M12", "authority_ref_valid ignores the authority kind (own)", INTENT,
     '    return ref.startswith(AUTHORITY_PREFIX[kind]) and _DECISION_RE.fullmatch(ref) is not None\n',
     '    return _DECISION_RE.fullmatch(ref) is not None\n', [T_INTENT]),
    ("R2-M13", "an unknown hard-limit key is ignored by from_values (own)", LIMITS,
     '            key for key in values if key.startswith(LIMIT_PREFIX) and key not in _KNOWN_KEYS\n',
     '            key for key in values if key.startswith(LIMIT_PREFIX) and key in ()\n', [T_LIMITS]),
    ("R2-M14", "a money field accepts a JSON number turned into a Decimal (own)", INTENT,
     '    if not isinstance(value, str) or _PLAIN_DECIMAL.fullmatch(value) is None:\n',
     '    if isinstance(value, Decimal):\n        return value\n    if not isinstance(value, str) or _PLAIN_DECIMAL.fullmatch(value) is None:\n',
     [T_INTENT]),
]
root = Path(__file__).resolve().parents[3]
table = []
for ident, edit, path, old, new, tests in M:
    text = (root / path).read_text(encoding="utf-8")
    assert text.count(old) == 1, (ident, text.count(old))
    table.append({"id": ident, "edit": edit, "path": path, "old": old, "new": new, "tests": tests})
(root / ".cache/p4-impl/R2/mutations.json").write_text(json.dumps(table, indent=1), encoding="utf-8")
print(len(table), "mutations")
