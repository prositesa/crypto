import ast
import hashlib
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
evidence = ROOT / ".cache/static-closure-store"
edits = []


def change(path, old, new):
    target = ROOT / path
    source = target.read_text(encoding="utf-8")
    assert source.count(old) == 1, (path, old[:100], source.count(old))
    target.write_text(source.replace(old, new), encoding="utf-8", newline="\n")
    edits.append({"path": path, "before": old, "after": new})


paper = "src/trader/store/repos/paper.py"
target = ROOT / paper
source = target.read_text(encoding="utf-8")
kind = next(n for n in ast.parse(source).body if isinstance(n, ast.ClassDef) and n.name == "PaperRepository")
nodes = [n for n in kind.body if isinstance(n, ast.FunctionDef) and n.name == "_publish_native_primary_query"]
assert len(nodes) == 2
first, last = nodes
last_dump = ast.dump(last, include_attributes=False)
lines = source.splitlines(keepends=True)
removed = "".join(lines[first.lineno - 1:first.end_lineno])
lines[first.lineno - 1:first.end_lineno] = []
source = "".join(lines)
live = next(n for n in ast.walk(ast.parse(source)) if isinstance(n, ast.FunctionDef) and n.name == "_publish_native_primary_query")
assert ast.dump(live, include_attributes=False) == last_dump
target.write_text(source, encoding="utf-8", newline="\n")
(evidence / "shadowed-query-handler.json").write_text(json.dumps({"path": paper, "removed_line": first.lineno, "removed_ast_sha256": hashlib.sha256(ast.dump(first, include_attributes=False).encode()).hexdigest(), "removed_source_sha256": hashlib.sha256(removed.encode()).hexdigest(), "live_ast_sha256": hashlib.sha256(last_dump.encode()).hexdigest(), "preserved_live_handler": True, "difference": "Live last definition adds same-FULL debt planning, one-use delivery, completion and finally retirement; removed first definition was overwritten by Python."}, indent=2) + "\n", encoding="utf-8")
change(paper, "                or calculated.after is not None\n                or calculated.step is not None\n", "")
change(paper, "            origin = (\n                loads_strict(calculated.origin_json.encode(\"ascii\"))\n                if calculated.origin_json is not None\n                else None\n            )", "            origin_json = calculated.origin_json\n            if origin_json is None:\n                raise RepositoryConflictError(\"PAPER_SYSTEM_ORIGINAL_CALCULATION_ORIGIN_CHANGED\")\n            origin = loads_strict(origin_json.encode(\"ascii\"))")
change(paper, "paper_protection.check_system_origin(self, writer, calculated.origin_json)", "paper_protection.check_system_origin(self, writer, origin_json)")
change(paper, "            result = self._publish_native_system(work)\n            if type(result) is not PaperSystemCalculation:\n                raise RepositoryError(\"PAPER_SYSTEM_ORIGINAL_RESULT_REQUIRED\")\n            return result", "            system_result = self._publish_native_system(work)\n            if type(system_result) is not PaperSystemCalculation:\n                raise RepositoryError(\"PAPER_SYSTEM_ORIGINAL_RESULT_REQUIRED\")\n            return system_result")
change(paper, "            result = self._publish_native_journal(work)\n            if type(result) not in (PaperJournalCalculation, PaperObservedCalculation):\n                raise RepositoryError(\"PAPER_JOURNAL_ORIGINAL_RESULT_REQUIRED\")\n            return cast(\"PaperJournalCalculation | PaperObservedCalculation\", result)", "            journal_result = self._publish_native_journal(work)\n            if type(journal_result) not in (PaperJournalCalculation, PaperObservedCalculation):\n                raise RepositoryError(\"PAPER_JOURNAL_ORIGINAL_RESULT_REQUIRED\")\n            return journal_result")
change(paper, "            return paper_protection.latest_checkpoint(self, writer, origin)", "            if not isinstance(origin, paper_protection.PaperProtectionOrigin):\n                raise RepositoryConflictError(\"PAPER_PROTECTION_ORIGIN_REQUIRED\")\n            return paper_protection.latest_checkpoint(self, writer, origin)")
change(paper, "        return cast(\"str\", paper_protection.publish_checkpoint(self, writer, captured))", "        return paper_protection.publish_checkpoint(self, writer, captured)")
change(paper, "        return cast(\"type[object]\", paper_protection.protection_cover_kind(self))", "        return paper_protection.protection_cover_kind(self)")
change(paper, "        parent = self._risk._event(writer, origin[\"economic_publication_id\"])\n        value = PaperRiskEvent.from_bytes(canonical_bytes(parent.payload))\n        financial = self._risk._event(writer, value.economic_event_id)", "        journal = self._risk\n        if journal is None:\n            raise AuditIntegrityError(\"PAPER_PRIMARY_NATIVE_HISTORY_REQUIRED\")\n        parent = journal._event(writer, origin[\"economic_publication_id\"])\n        value = PaperRiskEvent.from_bytes(canonical_bytes(parent.payload))\n        financial = journal._event(writer, value.economic_event_id)")
change(paper, "            if ports is not None:\n                source.require_policy(self.financial.policy)\n                source.before_full(self, proposed, writer)", "            if ports is not None:\n                financial = self.financial\n                if financial is None:\n                    raise RepositoryConflictError(\"PAPER_NATIVE_FINANCIAL_OWNER_REQUIRED\")\n                source.require_policy(financial.policy)\n                source.before_full(self, proposed, writer)")

risk = "src/trader/store/repos/paper_risk.py"
change(risk, "    if check_setting_change(\n        inputs, limits, key=request.key, leverage=request.leverage, margin_type=MarginType.ISOLATED\n    ):", "    leverage = request.leverage\n    if leverage is None or check_setting_change(\n        inputs, limits, key=request.key, leverage=leverage, margin_type=MarginType.ISOLATED\n    ):")
change(risk, "        original_cut = decode_financial(original_financial.payload[\"cut_json\"].encode(\"ascii\"))", "        cut_json = original_financial.payload.get(\"cut_json\")\n        if type(cut_json) is not str:\n            raise AuditIntegrityError(\"PAPER_PRIMARY_ORIGINAL_ECONOMIC_CUT_REQUIRED\")\n        original_cut = decode_financial(cut_json.encode(\"ascii\"))")
change(risk, "                    outcome = loads_strict(data.outcome_json.encode(\"ascii\"))\n                    economic.add(outcome[\"publication_id\"])", "                    outcome = loads_strict(data.outcome_json.encode(\"ascii\"))\n                    if not isinstance(outcome, dict) or type(outcome.get(\"publication_id\")) is not str:\n                        raise AuditIntegrityError(\"PAPER_PRIMARY_OBSERVATION_PREFIX_CHANGED\")\n                    economic.add(outcome[\"publication_id\"])")
change(risk, "                    data is None\n                    or data.current is not self._publication", "                    data.current is not self._publication")

protection = "src/trader/store/repos/paper_protection.py"
change(protection, "        raise AuditIntegrityError(\"PAPER_PROTECTION_CLOSED_CHECKPOINT_REQUIRED\")\n    current = paper._risk_publication\n    if current is None:\n        raise AuditIntegrityError(\"PAPER_PROTECTION_NATIVE_HISTORY_REQUIRED\")\n    origin = _protection_origin_at(", "        raise AuditIntegrityError(\"PAPER_PROTECTION_CLOSED_CHECKPOINT_REQUIRED\")\n    journal, current = paper._risk, paper._risk_publication\n    if journal is None or current is None:\n        raise AuditIntegrityError(\"PAPER_PROTECTION_NATIVE_HISTORY_REQUIRED\")\n    origin = _protection_origin_at(")
change(protection, "        at_sequence=paper._risk._event(writer, payload[\"source_publication_id\"]).sequence,", "        at_sequence=journal._event(writer, payload[\"source_publication_id\"]).sequence,")
change(protection, "        image = _checkpoint_image(paper, writer, payload[\"cover_json\"].encode(\"ascii\"))\n        current = paper._risk_publication\n        if current is None:", "        cover_json = payload.get(\"cover_json\")\n        if type(cover_json) is not str:\n            raise AuditIntegrityError(\"PAPER_PROTECTION_CHECKPOINT_FIELDS_CHANGED\")\n        image = _checkpoint_image(paper, writer, cover_json.encode(\"ascii\"))\n        journal, current = paper._risk, paper._risk_publication\n        if journal is None or current is None:")
change(protection, "            checkpoint = paper._risk._event(writer, checkpoint_id)", "            checkpoint = journal._event(writer, checkpoint_id)")
change(protection, "                debt = paper._risk._event(writer, closure.origin.publication_id)", "                debt = journal._event(writer, closure.origin.publication_id)")
change(protection, "            effect_context = paper._risk.context", "            effect_context = journal.context")
change(protection, "    discharges = loads_strict(value.discharges_json.encode(\"ascii\"))\n    refs =", "    discharges = loads_strict(value.discharges_json.encode(\"ascii\"))\n    if not isinstance(discharges, list):\n        raise AuditIntegrityError(\"PAPER_PROTECTION_EFFECT_DISCHARGES_REQUIRED\")\n    refs =")
change(protection, "    checkpoint = paper._risk._event(writer, data[\"checkpoint_event_id\"])", "    journal = paper._risk\n    if journal is None:\n        raise AuditIntegrityError(\"PAPER_PROTECTION_NATIVE_HISTORY_REQUIRED\")\n    checkpoint = journal._event(writer, data[\"checkpoint_event_id\"])")
change(protection, "    checkpoint = paper._risk._event(writer, payload[\"checkpoint_event_id\"])", "    journal = paper._risk\n    if journal is None:\n        raise AuditIntegrityError(\"PAPER_PROTECTION_NATIVE_HISTORY_REQUIRED\")\n    checkpoint = journal._event(writer, payload[\"checkpoint_event_id\"])")
change(protection, "    received = TypeAdapter(AlgoEvent | OrderEvent).validate_json(\n        payload[\"received_event_json\"], strict=True\n    )", "    adapter: TypeAdapter[AlgoEvent | OrderEvent] = TypeAdapter(AlgoEvent | OrderEvent)\n    received = adapter.validate_json(payload[\"received_event_json\"], strict=True)")
change(protection, "    original_body = loads_strict(TypeAdapter(AlgoEvent | OrderEvent).dump_json(event))\n    received_body = loads_strict(TypeAdapter(AlgoEvent | OrderEvent).dump_json(received))\n    original_stamp, received_stamp", "    original_body = loads_strict(adapter.dump_json(event))\n    received_body = loads_strict(adapter.dump_json(received))\n    if not isinstance(original_body, dict) or not isinstance(received_body, dict):\n        raise AuditIntegrityError(\"PAPER_PROTECTION_DELIVERY_RECEIVED_BODY_CHANGED\")\n    original_stamp, received_stamp")
change(protection, "    payload = row.payload\n    from trader.store.repos.paper import _scope", "    payload = row.payload\n    current = paper._risk_publication\n    if current is None:\n        raise AuditIntegrityError(\"PAPER_PROTECTION_NATIVE_HISTORY_REQUIRED\")\n    from trader.store.repos.paper import _scope")
change(protection, "        cursor = AuditLog(writer, paper.owner.clock).payload(cursors[0][0])\n        if cursor.get(\"consumer\") != consumer or type(cursor.get(\"through\")) is not int:\n            raise AuditIntegrityError(\"PAPER_PROTECTION_DELIVERY_CURSOR_AUDIT_CHANGED\")\n        through = cursor[\"through\"]", "        audit_sequence = cursors[0][0]\n        if type(audit_sequence) is not int:\n            raise AuditIntegrityError(\"PAPER_PROTECTION_DELIVERY_CURSOR_AUDIT_CHANGED\")\n        cursor = AuditLog(writer, paper.owner.clock).payload(audit_sequence)\n        cursor_through = cursor.get(\"through\")\n        if cursor.get(\"consumer\") != consumer or type(cursor_through) is not int:\n            raise AuditIntegrityError(\"PAPER_PROTECTION_DELIVERY_CURSOR_AUDIT_CHANGED\")\n        through = cursor_through")
change(protection, "                    for key, body in read_items(writer, paper._risk_publication.machine.dispatches)", "                    for key, body in read_items(writer, current.machine.dispatches)")
(evidence / "type-repairs.json").write_text(json.dumps(edits, indent=2) + "\n", encoding="utf-8")
print(json.dumps({"repairs": len(edits), "live_query_handler_preserved": True}))
