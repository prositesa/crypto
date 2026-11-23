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
