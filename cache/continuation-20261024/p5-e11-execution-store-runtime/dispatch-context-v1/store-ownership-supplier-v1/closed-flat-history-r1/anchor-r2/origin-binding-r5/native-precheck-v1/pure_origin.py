"""Pure source/typed-model cause controls; never native Store acceptance."""
from pathlib import Path
from decimal import Decimal
from types import MappingProxyType, SimpleNamespace
from typing import Any, Final
import ast
import hashlib
import json
import sys
ROOT = Path("C:/Users/NSDAA/CRYPTO/.cache/continuation-20261024/linux-archives/P5-E11-TX1-ORIGIN-R5-SOURCE-20261029/source")
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT / "src"))
from trader.config.keys import PHASE_4_KEYS
from trader_domain.clock import NS_PER_S
from trader_domain.contract_family import ContractFamily, decimal_text
from trader_domain.guard_wire import GateOrigin
from trader_domain.risk_intent import IntentOrigin, RiskBook, TradeIntent
from trader_domain.risk_records import content_hash, plain_object


def sha(p): return hashlib.sha256(p.read_bytes()).hexdigest()
def dump(n): return ast.dump(n, include_attributes=False)
def find(t, name): return next(n for n in ast.walk(t) if isinstance(n, ast.FunctionDef) and n.name == name)
def binding(fn):
    nodes = [n for n in ast.walk(fn) if isinstance(n, ast.If) and len(n.body) == 1 and isinstance(n.body[0], ast.Raise) and isinstance(n.body[0].exc, ast.Call) and n.body[0].exc.args and isinstance(n.body[0].exc.args[0], ast.Constant) and n.body[0].exc.args[0].value == "dispatch approval binding refused"]
    assert len(nodes) == 1
    return nodes[0]


def main():
    support = ROOT / "tests/unit/risk/support.py"
    t = ast.parse(support.read_text(encoding="utf-8"))
    definitions = [n for n in t.body if isinstance(n, ast.AnnAssign) or isinstance(n, ast.FunctionDef) and n.name in {"intent_document", "make_intent", "_per_trade"}]
    scope = {"__name__": "pure_actual_intent_fixture", "Any": Any, "Final": Final, "MappingProxyType": MappingProxyType, "PHASE_4_KEYS": PHASE_4_KEYS, "NS_PER_S": NS_PER_S, "content_hash": content_hash, "decimal_text": decimal_text, "Decimal": Decimal, "TradeIntent": TradeIntent}
    module = ast.Module(body=[ast.ImportFrom(module="__future__", names=[ast.alias(name="annotations")], level=0), *definitions], type_ignores=[])
    exec(compile(ast.fix_missing_locations(module), "actual_fixture_literals_functions_AST", "exec"), scope)
    manual = scope["make_intent"](book=RiskBook.LIVE, origin=IntentOrigin.MANUAL)
    old_ai = scope["make_intent"](book=RiskBook.LIVE, origin=IntentOrigin.AI)
    new_ai = scope["make_intent"](book=RiskBook.LIVE, origin=IntentOrigin.AI, opportunity_id="opp_" + scope["ULID_B"], trigger_ref="opp_" + scope["ULID_B"])
    assert type(manual) is type(new_ai) is TradeIntent
    assert manual.intent_id == old_ai.intent_id and manual.intent_id != new_ai.intent_id
    old_values = plain_object(old_ai); new_values = plain_object(new_ai)
    assert {k for k in old_values if old_values[k] != new_values[k]} == {"opportunity_id", "trigger_ref"}
    assert manual.instrument_key == new_ai.instrument_key
    actual = ROOT / "src/trader/store/repos/execution.py"
    old = HERE / "preimage/src/trader/store/repos/execution.py"
    current = ast.parse(actual.read_text(encoding="utf-8")); before = ast.parse(old.read_text(encoding="utf-8"))
    controls = []
    for method in ("tx1", "tx1_pending"):
        current_if = binding(find(current, method)); old_if = binding(find(before, method))
        for intent_origin, record_origin, allowed in ((IntentOrigin.AI, GateOrigin.AI, True), (IntentOrigin.MANUAL, GateOrigin.MANUAL, True), (IntentOrigin.AI, GateOrigin.MANUAL, False), (IntentOrigin.MANUAL, GateOrigin.AI, False), (IntentOrigin.AI, GateOrigin.SYSTEM, False), (IntentOrigin.MANUAL, GateOrigin.SYSTEM, False)):
            intent = manual if intent_origin is IntentOrigin.MANUAL else old_ai
            record = SimpleNamespace(key=SimpleNamespace(intent_id=intent.intent_id), scope=SimpleNamespace(book=intent.book), instrument=intent.instrument_key, family=ContractFamily.CRYPTO_PERPETUAL, side="BUY", quantity=Decimal(1), client_id="synthetic_guard_cid", origin=record_origin)
            approval = SimpleNamespace(book=intent.book, key=intent.instrument_key, family=record.family, side=record.side, quantity=record.quantity)
            env = {"record": record, "intent": intent, "approval": approval, "copied_event": SimpleNamespace(binding=SimpleNamespace(client_order_id=record.client_id))}
            exec(compile(ast.Module(body=[old_if], type_ignores=[]), "old_actual_guard_AST", "exec"), env)
            try: exec(compile(ast.Module(body=[current_if], type_ignores=[]), "new_actual_guard_AST", "exec"), env)
            except ValueError as exc:
                assert not allowed and exc.args == ("dispatch approval binding refused",)
                controls.append({"method": method, "intent_origin": intent_origin.value, "dispatch_origin": record_origin.value, "accepted": False})
            else:
                assert allowed
                controls.append({"method": method, "intent_origin": intent_origin.value, "dispatch_origin": record_origin.value, "accepted": True})
    helper = ast.parse((ROOT / "tests/unit/execution/test_native_tx1.py").read_text(encoding="utf-8"))
    node = find(helper, "dispatch_data")
    origin_values = [n.value for n in ast.walk(node) if isinstance(n, ast.keyword) and n.arg == "origin"]
    assert len(origin_values) == 1
    for intent in (manual, old_ai):
        value = eval(compile(ast.Expression(origin_values[0]), "actual_origin_keyword_AST", "eval"), {"GateOrigin": GateOrigin, "prepared": SimpleNamespace(intent=intent)})
        assert type(value) is GateOrigin and value.value == intent.origin.value
    paths = ["src/trader/store/repos/execution.py", "tests/unit/execution/test_native_tx1.py", "tests/unit/execution/test_ownership_supplier.py", "src/trader/sys/service/trade_wiring.py", "tests/unit/risk/support.py"]
    report = {"status": "PURE_ACTUAL_GUARD_AND_NATIVE_INTENT_IDENTITY_PASS", "source_pins": {p: sha(ROOT / p) for p in paths}, "guard_controls": controls, "old_guards_accept_actual_origin_mismatch_condition": True, "native_intent_identity": {"old_manual_AI_collision_reproduced": True, "new_AI_native_trigger_differs": True, "only_new_opportunity_trigger_payload_changed": True, "entry_leg0_preserved": new_ai.leg == 0, "both_strict_native_TradeIntent": True, "same_instrument": True}, "actual_helper_origin_AST_matches_both_native_origins": True, "Store_runtime_imported": "trader.store" in sys.modules, "test_modules_imported": any(n.startswith("tests.") for n in sys.modules), "pytest_Docker_Store_Risk_calls": 0, "native_runs": 0, "qualification": "Guard data namespaces are pure synthetic condition controls, never native Store acceptance. Intent instances are real strict native models built from unchanged fixture AST and actual registry values. Native rollback witness remains unrun."}
    assert not report["Store_runtime_imported"] and not report["test_modules_imported"]
    out = HERE / "pure-origin-result.json"
    out.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8", newline="\n")
    print(json.dumps({"status": report["status"], "report_sha256": sha(out), "guard_controls": len(controls)}))


if __name__ == "__main__": main()
