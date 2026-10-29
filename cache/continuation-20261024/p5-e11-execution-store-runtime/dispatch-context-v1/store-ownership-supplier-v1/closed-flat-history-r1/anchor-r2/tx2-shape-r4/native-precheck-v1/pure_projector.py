"""Pure replay of all seven actual order producer shapes; no Store runtime."""
from pathlib import Path
import ast
import copy
from decimal import Decimal
import hashlib
import importlib.util
import json
import sys

ROOT = Path("C:/Users/NSDAA/CRYPTO/.cache/continuation-20261024/linux-archives/P5-E11-OWNERSHIP-TX2-R4-SOURCE-20261029/source")
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT / "src"))
from trader_domain.contract_family import ContractFamily, ContractVenue
from trader_domain.risk_intent import RiskBook
from trader_domain.risk_records import canonical_json, plain_object
from trader_domain.venues import VenueId


def sha(path): return hashlib.sha256(Path(path).read_bytes()).hexdigest()
def pin(node): return hashlib.sha256(ast.dump(node, include_attributes=False).encode()).hexdigest()
def find(tree, kind, name): return next(n for n in tree.body if isinstance(n, kind) and n.name == name)
def assignment(node, name):
    found = [n.value for n in ast.walk(node) if isinstance(n, ast.Assign) and any(isinstance(t, ast.Name) and t.id == name for t in n.targets)]
    assert len(found) == 1, (name, len(found))
    return found[0]


def main():
    models_path = ROOT / "src/trader/store/repos/models.py"
    spec = importlib.util.spec_from_file_location("pure_actual_store_models", models_path)
    models = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = models
    spec.loader.exec_module(models)
    base_path = ROOT / "src/trader/store/repos/base.py"
    producer_path = ROOT / "src/trader/store/journal_db.py"
    oms_path = ROOT / "src/trader/execution/oms.py"
    portfolio_path = ROOT / "src/trader/store/repos/portfolio.py"
    path = ROOT / "src/trader/store/repos/execution.py"
    base, journal, tree, oms, portfolio = [ast.parse(p.read_text(encoding="utf-8")) for p in (base_path, producer_path, path, oms_path, portfolio_path)]
    errors = [n for n in base.body if isinstance(n, ast.ClassDef) and n.name in {"RepositoryError", "RepositoryConflictError"}]
    assert len(errors) == 2
    native = find(base, ast.FunctionDef, "native")
    effect = find(base, ast.FunctionDef, "effect_hash")
    projector = find(tree, ast.FunctionDef, "_ownership_order_projection")
    sent_projection = find(tree, ast.FunctionDef, "_ownership_sent_projection")
    scope = {"__name__": "pure_actual_projector", "hashlib": hashlib, "canonical_json": canonical_json, "plain_object": plain_object, "OrderRow": models.OrderRow, "Record": models.Record, "ROW_TABLES": models.ROW_TABLES, "RiskBook": RiskBook}
    module = ast.Module(body=[ast.ImportFrom(module="__future__", names=[ast.alias(name="annotations")], level=0), *errors, native, effect, sent_projection, projector], type_ignores=[])
    exec(compile(ast.fix_missing_locations(module), "actual_projector_AST", "exec"), scope)
    cls = find(journal, ast.ClassDef, "DbJournal")
    created = find(cls, ast.FunctionDef, "reserve_pending")
    sent = find(cls, ast.FunctionDef, "mark_sent_pending")
    repo = find(base, ast.ClassDef, "Repository")
    repo_insert = find(repo, ast.FunctionDef, "insert")
    repo_replace = find(repo, ast.FunctionDef, "replace")
    replace_pending = find(base, ast.FunctionDef, "replace_pending")
    payloads = {"ORDER_CREATED": assignment(created, "order_payload"), "ORDER_SENT_TO_GATE": assignment(sent, "payload"), "ROW_INSERT": assignment(repo_insert, "payload"), "ROW_REPLACE": assignment(repo_replace, "payload"), "OMS": assignment(replace_pending, "payload")}
    updated = assignment(sent, "updated")
    row = models.OrderRow(client_id="entL00" + "0" * 26, intent_id="ti_pure_initial", kind="ORDER", side="BUY", qty=Decimal(1), reduce_only=False, state="CREATED", pending_op="NONE", cum_qty=Decimal(0), origin="AI", purpose="PRIMARY", attempt=0, book=RiskBook.LIVE, venue_id=VenueId.BINANCE, venue=ContractVenue.USD_M, symbol="BTCUSDT", family=ContractFamily.CRYPTO_PERPETUAL, journal_source="DB", revision=1, ts_utc_ns=1)
    def evaluate(node, **values):
        return eval(compile(ast.Expression(node), "actual_producer_payload_AST", "eval"), {**scope, **values})
    def stored(data): return json.loads(canonical_json(data))
    def payload(action, value, prior=None):
        key = (value.client_id,)
        if action == "ORDER_CREATED": data = evaluate(payloads[action], order=value)
        elif action == "ORDER_SENT_TO_GATE": data = evaluate(payloads[action], updated=value)
        else:
            node = payloads[action if action.startswith("ROW_") else "OMS"]
            data = evaluate(node, table="order", key=key, record=value, prior=prior, previous=prior, expected_revision=None if prior is None else prior.revision)
        return stored(data)
    positive = []
    negatives = []
    project = scope["_ownership_order_projection"]
    def accepted(action, value, prior=None, *, sequence=2):
        history = {} if prior is None else {prior.client_id: (prior, 1, 1)}
        project(payload(action, value, prior), action, RiskBook.LIVE, sequence, history)
        assert history[value.client_id][0] == value
        positive.append({"action": action, "accepted": True, "payload_fields": sorted(payload(action, value, prior))})
        return history[value.client_id][2]
    assert accepted("ORDER_CREATED", row, sequence=1) == 1
    sent_row = evaluate(updated, order=row, self=type("PureClockOwner", (), {"clock": object()})(), now=lambda clock: 2)
    assert type(sent_row) is models.OrderRow
    assert accepted("ORDER_SENT_TO_GATE", sent_row, row) == 2
    # The native producer does not restrict the prior OrderRow state to CREATED.
    prior_canceled = models.OrderRow.model_validate({**vars(row), "state": "CANCELED"}, strict=True)
    sent_canceled = evaluate(updated, order=prior_canceled, self=type("PureClockOwner", (), {"clock": object()})(), now=lambda clock: 2)
    assert accepted("ORDER_SENT_TO_GATE", sent_canceled, prior_canceled) == 2
    assert accepted("ROW_INSERT", row, sequence=1) == 1
    metadata = models.OrderRow.model_validate({**vars(row), "revision": 2, "ts_utc_ns": 2}, strict=True)
    assert accepted("ROW_REPLACE", metadata, row) == 1
    expected_oms = {"OMS_ORDER_ACKNOWLEDGED", "OMS_ORDER_FILLED", "OMS_ORDER_OUTCOME_STATE"}
    actual_oms = set()
    for call in ast.walk(oms):
        if isinstance(call, ast.Call) and isinstance(call.func, ast.Name) and call.func.id == "replace_pending":
            action = call.args[-1]
            assert isinstance(action, ast.Constant) and type(action.value) is str
            actual_oms.add(action.value)
    assert actual_oms == expected_oms, actual_oms
    for action in sorted(expected_oms): assert accepted(action, metadata, row) == 1
    def refused(case, data, action="ORDER_SENT_TO_GATE", *, prior=row, sequence=2):
        history = {} if prior is None else {prior.client_id: (prior, 1, 1)}
        before = copy.deepcopy(history)
        try: project(data, action, RiskBook.LIVE, sequence, history)
        except scope["RepositoryConflictError"] as exc:
            assert history == before
            negatives.append({"case": case, "refused": True, "reason": str(exc)})
        else: raise AssertionError("tampered projection accepted: " + case)
    original = payload("ORDER_SENT_TO_GATE", sent_row, row)
    for case in ("present_wrong_key", "present_correct_key", "extra_before_hash", "extra_field", "effect", "table", "book", "state", "revision", "quantity", "identity", "linkage"):
        data = copy.deepcopy(original)
        if case == "present_wrong_key": data["key"] = ["foreign"]
        elif case == "present_correct_key": data["key"] = [row.client_id]
        elif case == "extra_before_hash": data["before_hash"] = scope["effect_hash"](row)
        elif case == "extra_field": data["extra"] = None
        elif case == "effect": data["effect_hash"] = "0" * 64
        elif case == "table": data["table"] = "position"
        else:
            changes = {"book": {"book": RiskBook.PAPER}, "state": {"state": "ACKED"}, "revision": {"revision": 3}, "quantity": {"qty": Decimal(2)}, "identity": {"client_id": "foreign"}, "linkage": {"reservation_id": "foreign"}}[case]
            changed = models.OrderRow.model_validate({**vars(sent_row), **changes}, strict=True)
            data["after"] = plain_object(changed); data["effect_hash"] = scope["effect_hash"](changed)
        refused(case, data)
    refused("missing_real_prior", original, prior=None)
    refused("nonincreasing_sequence", original, sequence=1)
    refused("unknown_action_keyless", original, action="UNKNOWN_ACTION")
    for action in ("ROW_INSERT", "ROW_REPLACE", *sorted(expected_oms)):
        data = payload(action, metadata, row)
        del data["key"]
        refused(action + "_missing_key", data, action)
        data = payload(action, metadata, row); data["key"] = ["foreign"]
        refused(action + "_foreign_key", data, action)
    creation = payload("ORDER_CREATED", row)
    for field, value in (("key", [row.client_id]), ("extra", None)):
        data = copy.deepcopy(creation); data[field] = value
        refused("creation_extra_" + field, data, "ORDER_CREATED", prior=None, sequence=1)
    refused("creation_existing_prior", creation, "ORDER_CREATED", sequence=2)
    # Preserve exact metadata carry only with the actual predecessor hash.
    for case, changes, before_hash in (("economic", {"cum_qty": Decimal(1)}, None), ("linkage", {"reservation_id": "new"}, None), ("unproven_predecessor", {}, "0" * 64)):
        value = models.OrderRow.model_validate({**vars(metadata), **changes}, strict=True)
        data = payload("ROW_REPLACE", value, row)
        if before_hash is not None: data["before_hash"] = before_hash
        history = {row.client_id: (row, 1, 1)}
        project(data, "ROW_REPLACE", RiskBook.LIVE, 2, history)
        assert history[row.client_id][2] == 2
        positive.append({"action": "ROW_REPLACE", "control": case + "_resets_anchor", "accepted": True})
    # R3 rejects the real seventh producer before this narrow correction.
    old = ast.parse((HERE / "preimage/execution.py").read_text(encoding="utf-8"))
    old_scope = dict(scope)
    exec(compile(ast.Module(body=[find(old, ast.FunctionDef, "_ownership_order_projection")], type_ignores=[]), "R3_before_projector_AST", "exec"), old_scope)
    try: old_scope["_ownership_order_projection"](original, "ORDER_SENT_TO_GATE", RiskBook.LIVE, 2, {row.client_id: (row, 1, 1)})
    except scope["RepositoryConflictError"] as exc: assert str(exc) == "OWNERSHIP_ORDER_HISTORY_ACTION_REFUSED"
    else: raise AssertionError("R3 unexpectedly accepts actual seventh action")
    position = find(find(portfolio, ast.ClassDef, "PortfolioRepository"), ast.FunctionDef, "position")
    calls = {n.func.attr for n in ast.walk(position) if isinstance(n, ast.Call) and isinstance(n.func, ast.Attribute) and n.func.attr in {"insert", "replace"}}
    assert calls == {"insert", "replace"}
    for method, action in ((repo_insert, "ROW_INSERT"), (repo_replace, "ROW_REPLACE")):
        assert any(isinstance(n, ast.Constant) and n.value == action for n in ast.walk(method))
    report = {"status": "PURE_ALL_SEVEN_NATIVE_ORDER_PRODUCERS_PROJECTOR_PASS", "source_pins": {str(p.relative_to(ROOT)): sha(p) for p in [models_path, base_path, producer_path, oms_path, portfolio_path, path]}, "projector_ast_sha256": pin(projector), "sent_projection_ast_sha256": pin(sent_projection), "producer_payload_ast_sha256": {k: pin(v) for k, v in payloads.items()}, "native_TX2_updated_row_ast_sha256": pin(updated), "actions": sorted({r["action"] for r in positive}), "positive_controls": positive, "negative_controls": negatives, "R3_actual_SENT_refusal_reproduced": True, "Portfolio_position_actual_actions": ["ROW_INSERT", "ROW_REPLACE"], "Portfolio_position_AST_sha256": pin(position), "native_runs": 0, "Store_runtime_imported": "trader.store" in sys.modules, "Store_databases_opened": 0, "pytest_Docker_Risk_calls": 0, "platform_shim_or_source_modification": False}
    assert len(report["actions"]) == 7
    assert report["Store_runtime_imported"] is False
    out = HERE / "pure-projector-result.json"
    out.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8", newline="\n")
    print(json.dumps({"status": report["status"], "report_sha256": sha(out), "positive": len(positive), "negative": len(negatives)}))
    return 0


if __name__ == "__main__": raise SystemExit(main())
