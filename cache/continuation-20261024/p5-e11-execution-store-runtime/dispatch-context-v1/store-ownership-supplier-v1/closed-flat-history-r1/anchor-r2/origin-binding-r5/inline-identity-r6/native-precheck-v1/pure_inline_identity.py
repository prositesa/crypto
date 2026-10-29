"""Pure exact actual inline constructor validation; no Store/pytest/Risk execution."""
from pathlib import Path
from decimal import Decimal
from types import MappingProxyType
from typing import Any, Final
import ast
import hashlib
import json
import sys
ROOT = Path("C:/Users/NSDAA/CRYPTO/.cache/continuation-20261024/linux-archives/P5-E11-OWNERSHIP-IDENTITY-R6-SOURCE-20261029/source")
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT / "src"))
from trader.config.keys import PHASE_4_KEYS
from trader_domain.clock import NS_PER_S
from trader_domain.contract_family import decimal_text
from trader_domain.risk_intent import IntentOrigin, RiskBook, TradeIntent
from trader_domain.risk_records import content_hash, plain_object


def sha(p): return hashlib.sha256(p.read_bytes()).hexdigest()
def main():
    path = ROOT / "tests/unit/risk/support.py"
    tree = ast.parse(path.read_text(encoding="utf-8"))
    nodes = [n for n in tree.body if isinstance(n, ast.AnnAssign) or isinstance(n, ast.FunctionDef) and n.name in {"intent_document", "make_intent", "_per_trade"}]
    scope = {"__name__": "pure_actual_native_fixture", "Any": Any, "Final": Final, "MappingProxyType": MappingProxyType, "PHASE_4_KEYS": PHASE_4_KEYS, "NS_PER_S": NS_PER_S, "content_hash": content_hash, "decimal_text": decimal_text, "Decimal": Decimal, "TradeIntent": TradeIntent}
    module = ast.Module(body=[ast.ImportFrom(module="__future__", names=[ast.alias(name="annotations")], level=0), *nodes], type_ignores=[])
    exec(compile(ast.fix_missing_locations(module), "actual_unchanged_native_fixture_AST", "exec"), scope)
    manual = scope["make_intent"](book=RiskBook.LIVE, origin=IntentOrigin.MANUAL)
    target = ROOT / "tests/unit/execution/test_ownership_supplier.py"
    before = ast.parse((HERE / "preimage/test_ownership_supplier.py").read_text(encoding="utf-8"))
    current = ast.parse(target.read_text(encoding="utf-8"))
    names = ["test_actual_terminal_filled_reservation_and_order_stop_locking_only_after_audited_close_flat", "test_actual_fresh_terminal_metadata_does_not_relock_closed_history_but_economic_changes_do"]
    cases = []
    for name in names:
        values = []
        for tree in (before, current):
            fn = next(n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name == name)
            calls = [n for n in ast.walk(fn) if isinstance(n, ast.Call) and isinstance(n.func, ast.Name) and n.func.id == "make_intent"]
            assert len(calls) == 1
            value = eval(compile(ast.Expression(calls[0]), "actual_inline_make_intent_AST", "eval"), {**scope, "RiskBook": RiskBook, "IntentOrigin": IntentOrigin, "ULID_B": scope["ULID_B"], "intent": manual})
            assert type(value) is TradeIntent and value.leg == 0
            values.append(value)
        old, new = values
        assert old.intent_id == manual.intent_id
        assert new.intent_id != manual.intent_id
        assert new.opportunity_id == new.trigger_ref == "opp_" + scope["ULID_B"]
        old_payload, new_payload = plain_object(old), plain_object(new)
        assert {k for k in old_payload if old_payload[k] != new_payload[k]} == {"opportunity_id", "trigger_ref"}
        cases.append({"function": name, "strict_native_model": True, "old_collision_reproduced": True, "new_distinct_native_id": True, "leg0": True, "only_two_identity_fields_changed": True, "existing_time_and_all_other_fields_held": True})
    report = {"status": "PURE_TWO_ACTUAL_INLINE_NATIVE_INTENT_IDENTITIES_PASS", "source_pins": {"tests/unit/execution/test_ownership_supplier.py": sha(target), "tests/unit/risk/support.py": sha(path)}, "cases": cases, "actual_Store_Risk_pytest_Docker_calls": 0, "Store_runtime_imported": "trader.store" in sys.modules, "test_modules_imported": any(n.startswith("tests.") for n in sys.modules), "native_runs": 0}
    assert not report["Store_runtime_imported"] and not report["test_modules_imported"]
    out = HERE / "pure-inline-identity-result.json"
    out.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8", newline="\n")
    print(json.dumps({"status": report["status"], "report_sha256": sha(out)}))


if __name__ == "__main__": main()
