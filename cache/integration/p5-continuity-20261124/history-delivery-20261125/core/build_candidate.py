"""WIP CACHE projection proposal; Root design/source ACK required before adoption."""
from __future__ import annotations

import ast
import difflib
import hashlib
import json
import subprocess
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
PIN = "76bcee2c7f081e849f8bc66247e1505c9fa92fee"
PAPER = "src/trader/store/repos/paper.py"
PROTECTION = "src/trader/store/repos/paper_protection.py"


def source(path: str) -> bytes:
    return subprocess.check_output(["git", "show", f"{PIN}:{path}"], cwd=ROOT)


def edit(text: str, old: str, new: str) -> str:
    assert text.count(old) == 1, old[:140]
    return text.replace(old, new)


protection = source(PROTECTION).decode()
projection = '''@dataclass(frozen=True, slots=True)
class _ProtectionHistory:
    """A fold of verified historical DATA, never current protection authority."""

    plan: str | None = None
    first: int | None = None
    order: str | None = None
    error: str | None = None


def _fold_protection_history(
    before: _ProtectionHistory, value: PaperRiskEvent
) -> _ProtectionHistory:
    state = before if value.order_json is None else replace(before, order=value.order_json)
    if state.error is not None or value.plan_origin_json is None:
        return state
    document = loads_strict(value.plan_origin_json.encode("ascii"))
    if type(document) is not dict:
        return replace(state, error="PAPER_PROTECTION_ORIGINAL_PLAN_REQUIRED")
    if document.get("format") == "trader.native-plan-origin.v1":
        if state.plan is not None and state.plan != value.plan_origin_json:
            return replace(state, error="PAPER_PROTECTION_ORIGINAL_PLAN_CHANGED")
        return replace(state, plan=value.plan_origin_json)
    if document.get("format") == "trader.native-paper-primary-observed.v1":
        origin = _native_primary_observed_origin(value, document)
        if state.first is None and loads_strict(origin["fill_ids_json"].encode("ascii")):
            evidence = TypeAdapter(OrderEvidence).validate_json(origin["evidence_json"], strict=True)
            return replace(state, first=evidence.observed_mono_ns)
    return state


'''
protection = edit(protection, "def _protection_origin_at( ", projection + "def _protection_origin_at( ") if "def _protection_origin_at( " in protection else edit(protection, "def _protection_origin_at(  #", projection + "def _protection_origin_at(  #")
start = protection.index("    rows = writer.query(\n", protection.index("def _protection_origin_at("))
end = protection.index("    if plan is None or first is None:\n", start)
old_scan = protection[start:end]
trusted = '''    else:
        plan, first = history.plan, history.first
        if history.order is not None:
            order = TypeAdapter(OrderRecord).validate_json(history.order, strict=True)
'''
protection = protection[:start] + "    history = paper._protection_history_at(writer, dispatch.key, limit)\n    if history is None:\n" + "".join("    " + line for line in old_scan.splitlines(keepends=True)) + trusted + protection[end:]

paper = source(PAPER).decode()
paper = edit(paper, "    _native_system_journal_value,\n", "    _dispatch_record_from_json,\n    _native_system_journal_value,\n")
paper = edit(paper, "        self._configuration_publication: PaperConfigurationPublication | None = None\n", "        self._configuration_publication: PaperConfigurationPublication | None = None\n        self._protection_history: dict[DispatchKey, list[tuple[int, paper_protection._ProtectionHistory]]] = {}\n        self._protection_history_head: str | None = None\n")
paper = edit(paper, "        self._configuration_publication = None\n", "        self._configuration_publication = None\n        self._protection_history = {}\n        self._protection_history_head = None\n")
methods = '''    def _index_protection_history(
        self, event: OutboxEvent, publication: PaperRiskPublication
    ) -> None:
        """Project only after the original physical Risk verifier accepted this row."""
        value = publication.value
        if value.dispatch_json is not None:
            record = _dispatch_record_from_json(value.dispatch_json.encode("ascii"))
            if record.key.purpose is DispatchPurpose.PRIMARY:
                rows = self._protection_history.setdefault(record.key, [])
                before = rows[-1][1] if rows else paper_protection._ProtectionHistory()
                state = paper_protection._fold_protection_history(before, value)
                if state != before:
                    rows.append((event.sequence, state))
        self._protection_history_head = event.event_id

    def _protection_history_at(
        self, writer: WriterConnection, key: DispatchKey, limit: int
    ) -> paper_protection._ProtectionHistory | None:
        current, journal = self._risk_publication, self._risk
        if (
            self._trust is None
            or current is None
            or journal is None
            or current is not journal._publication
            or current.event_id != self._protection_history_head
            or self._after < limit
        ):
            return None
        rows = self._protection_history.get(key, ())
        index = bisect_right(rows, limit, key=lambda row: row[0]) - 1
        state = rows[index][1] if index >= 0 else paper_protection._ProtectionHistory()
        if state.error is not None:
            return None
        # Autocommit/read_budget does not pin a snapshot. Recheck at the reuse read.
        if not self._trusted(writer, self._fingerprint(writer)):
            return None
        return state

'''
paper = edit(paper, "    def _configuration_event(", methods + "    def _configuration_event(")
start = paper.index("    def _consume(")
end = paper.index("    def _primary_query_saved(", start)
consume = paper[start:end]
consume = edit(consume, "                    writer.check_read_budget()\n                    with (\n", "                    writer.check_read_budget()\n                    risk_publication: PaperRiskPublication | None = None\n                    with (\n")
consume = edit(consume, "                            self._risk_publication = self._risk.verify(\n", "                            risk_publication = self._risk.verify(\n")
end_verify = consume.index("                        elif event.kind in {\n")
consume = consume[:end_verify] + "                            self._risk_publication = risk_publication\n" + consume[end_verify:]
consume = edit(consume, "                        self._after = event.sequence\n", "                        self._after = event.sequence\n                    if risk_publication is not None:\n                        self._index_protection_history(event, risk_publication)\n")
paper = paper[:start] + consume + paper[end:]

patches, inverses, hashes = [], [], {}
for path, text in ((PAPER, paper), (PROTECTION, protection)):
    original = source(path)
    candidate = text.encode()
    ast.parse(candidate)
    name = Path(path).stem
    (HERE/f"{name}.original.py").write_bytes(original)
    (HERE/f"{name}.candidate.py").write_bytes(candidate)
    patches.append("".join(difflib.unified_diff(original.decode().splitlines(keepends=True), text.splitlines(keepends=True), fromfile=f"a/{path}", tofile=f"b/{path}")))
    inverses.append("".join(difflib.unified_diff(text.splitlines(keepends=True), original.decode().splitlines(keepends=True), fromfile=f"a/{path}", tofile=f"b/{path}")))
    hashes[path] = hashlib.sha256(candidate).hexdigest()
(HERE/"history-fold.patch").write_text("".join(patches))
(HERE/"history-fold.inverse.patch").write_text("".join(inverses))
(HERE/"wip.json").write_text(json.dumps({"status":"WIP_CACHE_DESIGN_ACK_REQUIRED", "pin":PIN, "hashes":hashes},indent=2)+"\n")
print(json.dumps(hashes,indent=2))
