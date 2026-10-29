"""Pure replay of actual typed models, producer payload and projector AST; no Store runtime."""
from pathlib import Path
import ast
import copy
from decimal import Decimal
import hashlib
import importlib.util
import json
import sys

ROOT = Path("C:/Users/NSDAA/CRYPTO/.claude/worktrees/codex-p5-e2-order-state")
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT / "src"))
from trader_domain.contract_family import ContractFamily, ContractVenue
from trader_domain.risk_intent import RiskBook
from trader_domain.risk_records import canonical_json, plain_object
from trader_domain.venues import VenueId

def sha(path): return hashlib.sha256(Path(path).read_bytes()).hexdigest()
def function(tree, name): return next(n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name == name)

def main():
    models_path = ROOT / "src/trader/store/repos/models.py"
    spec = importlib.util.spec_from_file_location("pure_actual_store_models", models_path)
    models = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = models
    spec.loader.exec_module(models)
    base_path = ROOT / "src/trader/store/repos/base.py"
    base = ast.parse(base_path.read_text(encoding="utf-8"))
    errors = [n for n in base.body if isinstance(n, ast.ClassDef) and n.name in {"RepositoryError", "RepositoryConflictError"}]
    assert len(errors) == 2
    native = function(base, "native")
    effect = function(base, "effect_hash")
    path = ROOT / "src/trader/store/repos/execution.py"
    tree = ast.parse(path.read_text(encoding="utf-8"))
    projector = function(tree, "_ownership_order_projection")
    scope = {"__name__": "pure_actual_projector", "hashlib": hashlib, "canonical_json": canonical_json, "plain_object": plain_object, "OrderRow": models.OrderRow, "Record": models.Record, "ROW_TABLES": models.ROW_TABLES, "RiskBook": RiskBook}
    exec(compile(ast.fix_missing_locations(ast.Module(body=[ast.ImportFrom(module="__future__", names=[ast.alias(name="annotations")], level=0), *errors, native, effect, projector], type_ignores=[])), "actual_projector_AST", "exec"), scope)
    row = models.OrderRow(client_id="entL00" + "0" * 26, intent_id="ti_pure_initial", kind="ORDER", side="BUY", qty=Decimal(1), reduce_only=False, state="CREATED", pending_op="NONE", cum_qty=Decimal(0), origin="AI", purpose="PRIMARY", attempt=0, book=RiskBook.LIVE, venue_id=VenueId.BINANCE, venue=ContractVenue.USD_M, symbol="BTCUSDT", family=ContractFamily.CRYPTO_PERPETUAL, journal_source="DB", revision=1, ts_utc_ns=1)
    producer_path = ROOT / "src/trader/store/journal_db.py"
    producer_tree = ast.parse(producer_path.read_text(encoding="utf-8"))
    cls = next(n for n in producer_tree.body if isinstance(n, ast.ClassDef) and n.name == "DbJournal")
    method = next(n for n in cls.body if isinstance(n, ast.FunctionDef) and n.name == "reserve_pending")
    payload_node = next(n.value for n in ast.walk(method) if isinstance(n, ast.Assign) and any(isinstance(x, ast.Name) and x.id == "order_payload" for x in n.targets))
    payload = eval(compile(ast.Expression(payload_node), "actual_producer_payload_AST", "eval"), {"order": row, "effect_hash": scope["effect_hash"], "plain_object": plain_object})
    assert set(payload) == {"table", "after", "effect_hash"}
    previous = {}
    scope["_ownership_order_projection"](payload, "ORDER_CREATED", RiskBook.LIVE, 1, previous)
    assert previous[row.client_id] == (row, 1, 1)
    results = [{"case": "actual_native_keyless_ORDER_CREATED_shape", "accepted": True}]
    before_tree = ast.parse((HERE / "preimage/execution.py").read_text(encoding="utf-8"))
    before_fn = function(before_tree, "_ownership_order_projection")
    before_scope = dict(scope)
    exec(compile(ast.Module(body=[before_fn], type_ignores=[]), "actual_before_projector_AST", "exec"), before_scope)
    try:
        before_scope["_ownership_order_projection"](payload, RiskBook.LIVE, 1, {})
    except scope["RepositoryConflictError"] as exc:
        assert str(exc) == "OWNERSHIP_ORDER_HISTORY_EFFECT_CHANGED"
        results.append({"case": "actual_before_projector_reproduces_missing_key_refusal", "accepted": False, "reason": str(exc)})
    else:
        raise AssertionError("original projector did not refuse actual keyless producer shape")
    def recalc(data):
        value = models.OrderRow.model_validate_json(canonical_json(data["after"]), strict=True)
        data["effect_hash"] = scope["effect_hash"](value)
    cases = ["present_wrong_key", "present_correct_key_wrong_creation_shape", "book", "effect", "unknown_action_keyless", "unknown_action_keyed", "keyless_noncreation", "wrong_key_keyed", "extra_shape", "revision", "empty_client"]
    for case in cases:
        data = copy.deepcopy(payload); action = "ORDER_CREATED"
        if case == "present_wrong_key": data["key"] = ["foreign"]
        elif case == "present_correct_key_wrong_creation_shape": data["key"] = [row.client_id]
        elif case == "book": data["after"]["book"] = "PAPER"; recalc(data)
        elif case == "effect": data["effect_hash"] = "0" * 64
        elif case == "unknown_action_keyless": action = "UNKNOWN_ACTION"
        elif case == "unknown_action_keyed": action = "UNKNOWN_ACTION"; data["key"] = [row.client_id]
        elif case == "keyless_noncreation": action = "ROW_INSERT"
        elif case == "wrong_key_keyed": action = "ROW_INSERT"; data["key"] = ["foreign"]
        elif case == "extra_shape": data["unowned"] = None
        elif case == "revision": data["after"]["revision"] = 2; recalc(data)
        elif case == "empty_client": data["after"]["client_id"] = ""; recalc(data)
        try: scope["_ownership_order_projection"](data, action, RiskBook.LIVE, 1, {})
        except scope["RepositoryConflictError"] as exc: results.append({"case": case, "accepted": False, "reason": str(exc)})
        else: raise AssertionError("tampered projection accepted: " + case)
    def step(changes, sequence, *, before_hash=None):
        old, _, _ = previous[row.client_id]
        value = models.OrderRow.model_validate({**vars(old), **changes, "revision": old.revision + 1, "ts_utc_ns": sequence}, strict=True)
        data = {"table": "order", "key": [row.client_id], "after": plain_object(value), "effect_hash": scope["effect_hash"](value), "before_hash": scope["effect_hash"](old) if before_hash is None else before_hash}
        scope["_ownership_order_projection"](data, "ROW_REPLACE", RiskBook.LIVE, sequence, previous)
        return previous[row.client_id][2]
    assert step({"state": "CANCELED"}, 2) == 2
    assert step({}, 3) == 2
    assert step({"cum_qty": Decimal(1)}, 4) == 4
    assert step({"reservation_id": "different"}, 5) == 5
    assert step({}, 6, before_hash="0" * 64) == 6
    results.append({"case": "exact_metadata_carry_economic_and_ambiguous_change_reset", "accepted": True})
    report = {"status": "PURE_ACTUAL_TYPED_PROJECTOR_PRODUCER_REPLAY_PASS", "source_pins": {str(p.relative_to(ROOT)): sha(p) for p in [models_path, base_path, producer_path, path]}, "actual_projector_AST_sha256": hashlib.sha256(ast.dump(projector, include_attributes=False).encode()).hexdigest(), "actual_producer_payload_AST_sha256": hashlib.sha256(ast.dump(payload_node, include_attributes=False).encode()).hexdigest(), "cases": results, "native_runs": 0, "Store_runtime_imported": "trader.store" in sys.modules, "Store_databases_opened": 0, "pytest_Docker_Risk_calls": 0, "platform_shim_or_source_modification": False, "typed_model_loading": "Actual unmodified models.py loaded by file; its actual ROW_TABLES/native/effect_hash code used. Store package/Linux writer runtime never imported."}
    assert report["Store_runtime_imported"] is False
    (HERE / "pure-projector-result.json").write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8", newline="\n")
    print(json.dumps({"status": report["status"], "report_sha256": sha(HERE / "pure-projector-result.json"), "controls": len(results)}))
    return 0
if __name__ == "__main__": raise SystemExit(main())
