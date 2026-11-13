from pathlib import Path
import ast
import difflib
import hashlib
import json

E = Path(__file__).parent


def load(name):
    return (E / "original" / name).read_bytes().decode("utf-8").replace("\r\n", "\n")


def once(text, old, new):
    assert text.count(old) == 1, (old[:100], text.count(old))
    return text.replace(old, new, 1)


np_name = "src/trader/risk/native_paper.py"
native = load(np_name)
native = once(native, "from functools import update_wrapper\n", "from functools import update_wrapper\nfrom hashlib import sha256\n")
native = once(native, "from trader_domain.exec_ids import DispatchKey, DispatchPurpose\n", "from trader_domain.exec_ids import DispatchKey, DispatchPurpose, Ownership\n")
native = once(native, "from trader_domain.paper_financial import native_paper_projection\n", "from trader_domain.outage_model import classify_boot\nfrom trader_domain.paper_financial import native_paper_projection\nfrom trader_domain.paper_ports import PaperFillFacts, PaperSaved, encode_transition\n")
native = once(native, "from trader_domain.user_events import OrderEvent\n", "from trader_domain.user_events import OrderEvent\nfrom trader_domain.venue_models import VenueOrder, VenueResult\n")
addition = (E / "query_native_addition.py.txt").read_text(encoding="utf-8")
addition = addition.replace('validate_boot_id(value["observed_boot_id"])', 'classify_boot(value["observed_boot_id"], value["observed_boot_id"])')
native = once(native, "def _primary_reservation(\n", addition + "\n\ndef _primary_reservation(\n")
method = '''    def check_primary_query_step(
        self,
        record: DispatchRecord,
        previous: OrderRecord,
        evidence: OrderEvidence,
        origin_json: str,
        served: PaperSaved,
        data: bytes | None,
    ) -> None:
        origin = _primary_query_data(origin_json)
        _changed, effects, transition = _primary_query_lifecycle(
            self.ledger(), record, previous, evidence, served, origin
        )
        expected = canonical_bytes(
            loads_strict(TypeAdapter(tuple[OrderEffect, ...]).dump_json(effects))
        ).decode("ascii")
        if origin["effects_json"] != expected:
            raise InvalidCommit("PAPER_PRIMARY_QUERY_REPLAY_EFFECTS_CHANGED")
        if transition is None:
            if data is not None:
                raise InvalidCommit("PAPER_PRIMARY_QUERY_PROGRESS_CANNOT_INVENT_STEP")
            return
        if data is None:
            raise InvalidCommit("PAPER_PRIMARY_QUERY_ORIGINAL_LIFECYCLE_STEP_REQUIRED")
        prepared = self.prepare(data)
        if (
            not prepared.ledger_only
            or prepared.contexts
            or prepared.cash_holds
            or prepared.head != self.audit_head
            or prepared.revision != self.revision + 1
            or prepared.ledger != transition.ledger
        ):
            raise InvalidCommit("PAPER_PRIMARY_QUERY_ORIGINAL_LIFECYCLE_REPLAY_CHANGED")

'''
native = once(native, "    def commit(self, prepared: PreparedStep, data: bytes) -> None:\n", method + "    def commit(self, prepared: PreparedStep, data: bytes) -> None:\n")

risk_name = "src/trader/store/repos/paper_risk.py"
risk = load(risk_name)
risk = once(risk, "    _primary_observed_data,\n", "    _primary_observed_data,\n    _primary_query_data,\n")
risk = once(risk, "    Evidence,\n", "    Evidence,\n    EvidenceSource,\n")
risk = once(risk, "from trader_domain.outcomes import OutcomeClass\n", "from trader_domain.outcomes import ClassifiedOutcome, OutcomeClass\n")
risk = once(risk, "    VenueConfig,\n", "    VenueConfig,\n    VenueOrder,\n")
arm = '''            if (
                isinstance(origin, dict)
                and origin.get("format") == "trader.native-paper-primary-query.v1"
            ):
                _native_primary_query_origin(self, origin)
                return self
'''
risk = once(risk, '            expected = {\n                "format",\n                "approval_json",', arm + '            expected = {\n                "format",\n                "approval_json",')
risk = once(risk, "def _primary_event_data(event: UserEvent) -> bytes:\n", (E / "query_risk_addition.py.txt").read_text(encoding="utf-8") + "def _primary_event_data(event: UserEvent) -> bytes:\n")
risk = once(risk, '        self._consuming_sequence: int | None = None\n', '        self._consuming_sequence: int | None = None\n        self._verified_queries: dict[str, VerifiedPrimaryQuery] = {}\n')
risk = once(risk, '        self._effect_index_after = 0\n        self._consuming_sequence = None\n', '        self._effect_index_after = 0\n        self._consuming_sequence = None\n        self._verified_queries = {}\n')
risk = once(risk, '        self._effect_index_state = "UNTRUSTED"\n        self._consuming_sequence = None\n', '        self._effect_index_state = "UNTRUSTED"\n        self._consuming_sequence = None\n        self._verified_queries = {}\n')
risk = once(risk, '        observed_saved: PaperSaved | None = None,\n    ) -> PaperRiskPublication:', '        observed_saved: PaperSaved | None = None,\n        query_served: PaperSaved | None = None,\n    ) -> PaperRiskPublication:')
risk = once(risk, '        observed_saved: PaperSaved | None = None,\n    ) -> str:', '        observed_saved: PaperSaved | None = None,\n        query_served: PaperSaved | None = None,\n    ) -> str:')
risk = once(risk, '        self._check_primary_observed_economic(writer, value, cut, economic_saved, observed_saved)\n', '        self._check_primary_observed_economic(writer, value, cut, economic_saved, observed_saved)\n        self._check_primary_query(writer, value, query_served)\n')
risk = once(risk, '        self._check_primary_observed_economic(writer, checked, cut, economic_saved, observed_saved)\n', '        self._check_primary_observed_economic(writer, checked, cut, economic_saved, observed_saved)\n        self._check_primary_query(writer, checked, query_served)\n')
risk = once(risk, '        self._advance_risk(value)\n', '        self._advance_risk(value, query_served=query_served)\n')
risk = once(risk, '        self._check_risk(checked)\n', '        self._check_risk(checked, query_served=query_served)\n')
risk = once(risk, '    def _check_journal_binding(self, value: PaperRiskEvent) -> None:\n', '    def _check_journal_binding(self, value: PaperRiskEvent, *, query_served: PaperSaved | None = None) -> None:\n')
query_arm = '''        if (
            type(evidence) is OrderEvidence
            and dispatch.key.purpose is DispatchPurpose.PRIMARY
            and dispatch.scope.book is RiskBook.PAPER
            and evidence.source is EvidenceSource.QUERY
        ):
            if value.plan_origin_json is None or not _is_primary_query(value.plan_origin_json):
                raise AuditIntegrityError("PAPER_PRIMARY_QUERY_ORIGINAL_ORIGIN_REQUIRED")
            _native_primary_query_origin(value, loads_strict(value.plan_origin_json.encode("ascii")))
            publication, graph = self._publication, self._risk_graph
            old = None if publication is None else dict(publication.machine.orders).get(dispatch.key)
            if graph is None or old is None or query_served is None or value.plan_origin_json is None:
                raise AuditIntegrityError("PAPER_PRIMARY_QUERY_ORIGINAL_ORDER_GRAPH_REQUIRED")
            graph.check_primary_query_step(
                dispatch, _ORDER.validate_json(old, strict=True), evidence,
                value.plan_origin_json, query_served,
                None if value.risk_json is None else value.risk_json.encode("ascii"),
            )
            return
'''
risk = once(risk, '        if (\n            dispatch.key.purpose is not DispatchPurpose.PRIMARY\n            or type(evidence) is not LocalEvidence', query_arm + '        if (\n            dispatch.key.purpose is not DispatchPurpose.PRIMARY\n            or type(evidence) is not LocalEvidence')
risk = once(risk, '    def _check_risk(self, value: PaperRiskEvent) -> None:\n', '    def _check_risk(self, value: PaperRiskEvent, *, query_served: PaperSaved | None = None) -> None:\n')
risk = once(risk, '            self._check_journal_binding(value)\n', '            self._check_journal_binding(value, query_served=query_served)\n')
risk = once(risk, '    def _advance_risk(self, value: PaperRiskEvent) -> None:\n        self._check_risk(value)\n', '    def _advance_risk(self, value: PaperRiskEvent, *, query_served: PaperSaved | None = None) -> None:\n        self._check_risk(value, query_served=query_served)\n')
risk = once(risk, '        self, writer: WriterConnection, value: PaperRiskEvent\n    ) -> tuple[int, ...]:', '        self, writer: WriterConnection, value: PaperRiskEvent, *, query_served: PaperSaved | None = None\n    ) -> tuple[int, ...]:')
risk = once(risk, '        self._check_risk(value)\n        sequences = []', '        self._check_risk(value, query_served=query_served)\n        sequences = []')
risk = once(risk, '    def _check_journal_binding(', (E / "query_journal_methods.py.txt").read_text(encoding="utf-8") + '\n    def _check_journal_binding(')
query_debt = '''    if text is not None and _is_primary_query(text):
        origin = _native_primary_query_origin(value, loads_strict(text.encode("ascii")))
        effects = _EFFECTS.validate_json(origin["effects_json"], strict=True)
        if not effects:
            return None
        record = DispatchRecord.from_body(loads_strict(origin["dispatch_json"].encode("ascii")))
        return PaperPrimaryEffectDebt(event_id, record.key, origin["served_sequence"], 0, effects)
'''
risk = once(risk, '    text = value.plan_origin_json\n    if text is None or not _is_primary_observed(text):\n        return None\n', '    text = value.plan_origin_json\n' + query_debt + '    if text is None or not _is_primary_observed(text):\n        return None\n')
query_index = '''    def _effect_query_entry(self, event: OutboxEvent) -> VerifiedPrimaryQuery | None:
        current = self._publication
        if (
            current is None
            or current.event_id != event.event_id
            or current.audit_sequence != event.audit_sequence
            or current.value.to_bytes() != canonical_bytes(event.payload)
        ):
            raise AuditIntegrityError("PAPER_PRIMARY_QUERY_INDEX_PUBLICATION_CHANGED")
        text = current.value.plan_origin_json
        if not _is_primary_query(text):
            return None
        if text is None:
            raise AuditIntegrityError("PAPER_PRIMARY_QUERY_INDEX_PUBLICATION_CHANGED")
        origin = _native_primary_query_origin(current.value, loads_strict(text.encode("ascii")))
        record = DispatchRecord.from_body(loads_strict(origin["dispatch_json"].encode("ascii")))
        if event.event_id in self._verified_queries:
            raise AuditIntegrityError("PAPER_PRIMARY_QUERY_INDEX_PUBLICATION_DUPLICATED")
        return VerifiedPrimaryQuery(event, canonical_bytes(event.payload), record.key)

'''
risk = once(risk, '    def _finish_effect_event(self, writer: WriterConnection, event: OutboxEvent) -> None:\n', query_index + '    def _finish_effect_event(self, writer: WriterConnection, event: OutboxEvent) -> None:\n')
risk = once(risk, '        entry = None\n        if event.kind == PAPER_RISK_EVENT_KIND:\n            entry = self._effect_publication_entry(event)\n', '        entry = None\n        query_entry = None\n        if event.kind == PAPER_RISK_EVENT_KIND:\n            entry = self._effect_publication_entry(event)\n            query_entry = self._effect_query_entry(event)\n')
risk = once(risk, '        if entry is not None:\n            self._effect_index[entry[0]] = entry[1]\n        self._effect_index_after = event.sequence\n', '        if entry is not None:\n            self._effect_index[entry[0]] = entry[1]\n        if query_entry is not None:\n            self._verified_queries[event.event_id] = query_entry\n        self._effect_index_after = event.sequence\n')
pending_query = '''            if text is not None and _is_primary_query(text):
                debt = primary_effect_debt(event.event_id, value)
                if debt is not None:
                    debts.append(debt)
                continue
'''
risk = once(risk, '            text = value.plan_origin_json\n            if text is None or not _is_primary_observed(text):\n                continue\n', '            text = value.plan_origin_json\n' + pending_query + '            if text is None or not _is_primary_observed(text):\n                continue\n')
debt_format = '''    def primary_debt_format(self, writer: WriterConnection, publication_id: str) -> str:
        self._home(writer)
        event = self._event(writer, publication_id)
        if event.kind != PAPER_RISK_EVENT_KIND:
            raise RepositoryConflictError("PAPER_PRIMARY_EFFECT_DEBT_PUBLICATION_REQUIRED")
        value = PaperRiskEvent.from_bytes(canonical_bytes(event.payload))
        if primary_effect_debt(publication_id, value) is None or value.plan_origin_json is None:
            raise RepositoryConflictError("PAPER_PRIMARY_EFFECT_DEBT_PUBLICATION_REQUIRED")
        if _is_primary_query(value.plan_origin_json):
            return "trader.native-paper-primary-query.v1"
        return "trader.native-paper-primary-observed.v1"

'''
risk = once(risk, '    def primary_effects_pending(', debt_format + '    def primary_effects_pending(')

store_name = "src/trader/store/repos/paper.py"
store = load(store_name)
store = once(store, '    _primary_observed_data,\n', '    _primary_observed_data,\n    _primary_query_data,\n')
store = once(store, '                                observed_saved=self._primary_observed_saved(writer, event.payload),\n', '                                observed_saved=self._primary_observed_saved(writer, event.payload),\n                                query_served=self._primary_query_saved(writer, event.payload),\n')
store_method = '''    def _primary_query_saved(
        self, writer: WriterConnection, payload: Mapping[str, JsonValue]
    ) -> PaperSaved | None:
        text = payload.get("plan_origin_json")
        if type(text) is not str:
            return None
        origin = loads_strict(text.encode("ascii"))
        if type(origin) is not dict or origin.get("format") != "trader.native-paper-primary-query.v1":
            return None
        writer.check_read_budget()
        origin = _primary_query_data(text)
        record = DispatchRecord.from_body(loads_strict(origin["dispatch_json"].encode("ascii")))
        chain = self._chains.get(_scope(record.scope))
        if chain is None:
            raise AuditIntegrityError("PAPER_PRIMARY_QUERY_SCOPE_HISTORY_REQUIRED")
        saved = chain.latest
        if (
            saved.event_id != origin["served_event_id"]
            or saved.sequence != origin["served_sequence"]
            or saved.revision != origin["served_revision"]
            or saved.audit_sequence != origin["served_audit_sequence"]
            or sha256(encode_transition(saved.transition)).hexdigest() != origin["served_transition_sha256"]
        ):
            raise AuditIntegrityError("PAPER_PRIMARY_QUERY_CURRENT_SAVED_REQUIRED")
        writer.check_read_budget()
        return saved

'''
store = once(store, '    def _primary_observed_saved(\n', store_method + '    def _primary_observed_saved(\n')

outputs = {np_name:native, risk_name:risk, store_name:store}
exec(compile((E / "assemble_runtime_source.py").read_text(encoding="utf-8"), str(E / "assemble_runtime_source.py"), "exec"))
manifest = {}
patch = []
for name, text in outputs.items():
    ast.parse(text)
    before = (E / "original" / name).read_bytes()
    newline = "\r\n" if b"\r\n" in before else "\n"
    after = text.replace("\n", newline).encode("utf-8")
    p = E / "candidate" / name
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_bytes(after)
    manifest[name] = {"before": hashlib.sha256(before).hexdigest(), "after": hashlib.sha256(after).hexdigest()}
    patch.extend(difflib.unified_diff(before.decode("utf-8").splitlines(keepends=True), after.decode("utf-8").splitlines(keepends=True), fromfile="a/"+name, tofile="b/"+name))
(E / "candidate.patch").write_bytes("".join(patch).encode("utf-8"))
(E / "SOURCE_WIP.json").write_text(json.dumps({
    "status":"UNQUALIFIED_CACHE_ONLY_NOT_INTEGRATION_READY",
    "paths":manifest,
    "implemented":"Closed query origin/calculation/replay and matching current Saved selector source",
    "missing":"Authentic read-loan/lifecycle/capture/NativeWork+Store FULL; verified-query index atomic updater; V2 completion; runtime qualification",
    "no_physical_source_edit":True,
    "runtime":"UNRUN-PENDING-LINUX",
},indent=2)+"\n",encoding="utf-8")
print(json.dumps(manifest))
