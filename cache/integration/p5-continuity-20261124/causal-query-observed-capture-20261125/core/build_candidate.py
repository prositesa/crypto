"""CACHE-only causal checkpoint/QUERY pair; Root owns source adoption/runtime."""
from __future__ import annotations

import ast
import difflib
import hashlib
import json
import subprocess
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
PIN = "ccbbcf527bf7faf95067929e08065534214b885a"
RISK = "src/trader/store/repos/paper_risk.py"
PROTECTION = "src/trader/store/repos/paper_protection.py"
TEST = "tests/unit/store/test_paper_protection_checkpoint.py"


def snapshot(path: str) -> bytes:
    return subprocess.check_output(["git", "show", f"{PIN}:{path}"], cwd=ROOT)


def sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def edit(text: str, old: str, new: str) -> str:
    assert text.count(old) == 1, old[:120]
    return text.replace(old, new)


risk = snapshot(RISK).decode()
risk = edit(risk, '''                        else:
                            expected = derive_primary_effect_completion_v2(
                                actual.event_id,
                                actual.audit_sequence,
                                value,
                                debt=actual,
                                queries=queries,
                                protection=None,
                            )
''', '''                        else:
                            protection = (
                                None
                                if self._protection_completion is None
                                or not any(
                                    effect.kind is EffectKind.PROTECT_FILL
                                    for effect in debt.effects
                                )
                                else self._protection_completion(writer, query.event, actual)
                            )
                            expected = derive_primary_effect_completion_v2(
                                actual.event_id,
                                actual.audit_sequence,
                                value,
                                debt=actual,
                                queries=queries,
                                protection=protection,
                            )
''')
# The V1 branch must not borrow an earlier loop iteration's protection DATA.
risk = edit(risk, '''                    try:
                        expected: _PrimaryEffectCompletionValue
''', '''                    protection = None
                    try:
                        expected: _PrimaryEffectCompletionValue
''')
risk = edit(risk, '''                        queries=queries,
                        head_sequence=query.event.sequence,
                    )
''', '''                        queries=queries,
                        head_sequence=query.event.sequence,
                        protection=protection,
                    )
''')

protection = snapshot(PROTECTION).decode()
protection = edit(protection, "    PaperPrimaryEffectCompletionV2,\n", "    PaperPrimaryEffectCompletionV2,\n    PaperPrimaryEffectRefusedError,\n")
protection = edit(protection, "    _native_primary_observed_origin,\n", "    _native_primary_observed_origin,\n    _protection_discharge,\n")
protection = edit(protection, '''                expected = derive_primary_effect_completion_v2(
                    debt.event_id,
                    debt.audit_sequence,
                    value,
                    debt=debt,
                    queries=(),
                    protection=proof,
                )
''', '''                try:
                    expected = derive_primary_effect_completion_v2(
                        debt.event_id,
                        debt.audit_sequence,
                        value,
                        debt=debt,
                        queries=journal.verified_queries(writer, closure.origin.dispatch.key),
                        protection=proof,
                    )
                except PaperPrimaryEffectRefusedError as refusal:
                    if refusal.kind not in {
                        EffectKind.VERIFY_ORDER,
                        EffectKind.FREEZE_ENTRY,
                        EffectKind.ADOPT,
                        EffectKind.TWO_STABLE_READS,
                    }:
                        raise
                    # The cover is durable; the WHOLE effect debt stays pending
                    # until its original QUERY lifecycle supplies causal evidence.
                    expected = None
''')
start = protection.index('                value = PaperRiskEvent.from_bytes(canonical_bytes(debt.payload))\n', protection.index('def publish_checkpoint('))
end = protection.index('            else:\n                expected = None\n', start)
protection = protection[:start] + '''                expected = _checkpoint_effect_completion(
                    journal, writer, debt, checkpoint, closure
                )
''' + protection[end:]
completion_helper = '''def _checkpoint_effect_completion(
    journal: PaperRiskRepository,
    writer: WriterConnection,
    debt: OutboxEvent,
    checkpoint: OutboxEvent,
    closure: ProtectionCheckpointClosure,
) -> PaperPrimaryEffectCompletionV2 | None:
    """All effects or none, under the checkpoint publisher's original FULL/budget."""
    value = PaperRiskEvent.from_bytes(canonical_bytes(debt.payload))
    proof = ProtectionEffectProof(checkpoint, closure.saved.event_id, closure.rule)
    try:
        return derive_primary_effect_completion_v2(
            debt.event_id,
            debt.audit_sequence,
            value,
            debt=debt,
            queries=journal.verified_queries(writer, closure.origin.dispatch.key),
            protection=proof,
        )
    except PaperPrimaryEffectRefusedError as refusal:
        if refusal.kind not in {
            EffectKind.VERIFY_ORDER,
            EffectKind.FREEZE_ENTRY,
            EffectKind.ADOPT,
            EffectKind.TWO_STABLE_READS,
        }:
            raise
        # Keep the WHOLE debt until its original QUERY supplies causal evidence.
        return None


'''
protection = edit(protection, "def publish_checkpoint( ", completion_helper + "def publish_checkpoint( ") if "def publish_checkpoint( " in protection else edit(protection, "def publish_checkpoint(  #", completion_helper + "def publish_checkpoint(  #")
protection = edit(protection, "    from trader.store.repos.paper_risk import PaperRiskPublication\n", "    from trader.store.repos.paper_risk import PaperRiskPublication, PaperRiskRepository\n")
helper = '''def _checkpoint_before_query(
    paper: PaperRepository, writer: WriterConnection, query: OutboxEvent, debt: OutboxEvent
) -> ProtectionEffectProof | None:
    """Join an original QUERY FULL to its exact earlier validated cover."""
    journal = paper._risk
    if journal is None:
        raise AuditIntegrityError("PAPER_PROTECTION_NATIVE_HISTORY_REQUIRED")
    value = PaperRiskEvent.from_bytes(canonical_bytes(debt.payload))
    if value.plan_origin_json is None:
        return None
    origin = loads_strict(value.plan_origin_json.encode("ascii"))
    if not isinstance(origin, dict) or origin.get("format") != (
        "trader.native-paper-primary-observed.v1"
    ):
        return None
    observed = _native_primary_observed_origin(value, origin)
    rows = writer.query(
        "SELECT event_id FROM event_outbox WHERE kind=? AND seq>? AND seq<? "
        "AND json_extract(payload_json,'$.primary_publication_id')=? "
        "AND json_extract(payload_json,'$.event_ordinal')=? ORDER BY seq DESC LIMIT 1",
        (PROTECTION_CHECKPOINT_KIND, debt.sequence, query.sequence, debt.event_id,
         observed["event_ordinal"]),
    )
    if not rows:
        return None
    if len(rows) != 1 or len(rows[0]) != 1 or type(rows[0][0]) is not str:
        raise AuditIntegrityError("PAPER_PROTECTION_ORIGINAL_EVENT_REQUIRED")
    checkpoint = journal._event(writer, rows[0][0])
    if not debt.audit_sequence < checkpoint.audit_sequence < query.audit_sequence:
        raise AuditIntegrityError("PAPER_PROTECTION_EFFECT_CAUSAL_ORDER_CHANGED")
    image = _checkpoint_image(
        paper, writer, _checkpoint_text(checkpoint, "cover_json").encode("ascii")
    )
    # Never fall back to an older settled cover behind the latest pending image.
    if image.unsettled or image.status not in {"VERIFIED", "FLAT"}:
        return None
    saved = _checkpoint_saved(paper, writer, checkpoint, image.trade.scope)
    rule = (
        "PROTECTION_CHECKPOINT_VERIFIED"
        if image.status == "VERIFIED"
        else "PROTECTION_CHECKPOINT_FLAT"
    )
    check_checkpoint_closure(paper, writer, checkpoint, rule, saved)
    proof = ProtectionEffectProof(checkpoint, saved.event_id, rule)
    _protection_discharge(proof, debt, observed)
    return proof


'''
protection = edit(protection, "def completion_proof(\n", helper + "def completion_proof(\n")
protection = edit(protection, '''    """Read and verify only the exact durable checkpoint referenced by this completion."""
    if row.kind != PAPER_PRIMARY_EFFECT_COMPLETION_V2_KIND:
''', '''    """Verify the exact cover for replay, or for an original pending QUERY FULL."""
    if row.kind == PAPER_RISK_EVENT_KIND:
        return _checkpoint_before_query(paper, writer, row, debt)
    if row.kind != PAPER_PRIMARY_EFFECT_COMPLETION_V2_KIND:
''')

changes = {RISK: risk, PROTECTION: protection}
test_append = HERE / "checkpoint_tests.approved.fragment.py"
if test_append.exists():
    tests = snapshot(TEST).decode()
    tests = edit(tests, "from tests.support.journal_wait import FUNCTIONAL_JOURNAL_WAIT_MS\n", "from tests.support.journal_wait import FUNCTIONAL_JOURNAL_WAIT_MS\nfrom tests.unit.execution.oms_normal_inputs import stream_event\n")
    tests = edit(tests, "from tests.unit.sim import core, frame\n", "from tests.unit.sim import core, frame\nfrom tests.unit.store import test_paper_primary_effect_completion as effect_cases\nfrom tests.unit.store import test_paper_primary_effect_completion_v2 as query_cases\n")
    tests = edit(tests, "from trader.adapters.paper.state import capture_engine\n", "from trader.adapters.paper.state import capture_engine, restore_engine\n")
    tests = edit(tests, "from trader.store.repos import paper_protection as protection\n", "from trader.store.repos import paper_protection as protection\nfrom trader.store.repos.events import OutboxEvent\nfrom trader.store.repos.paper_risk import (\n    PaperPrimaryEffectCompletionV2,\n    PaperPrimaryEffectRefusedError,\n    PaperRiskEvent,\n    ProtectionEffectProof,\n    VerifiedPrimaryQuery,\n    check_primary_effect_completion_v2,\n    derive_primary_effect_completion_v2,\n)\nfrom trader_domain.canonical_json import loads_strict\n")
    tests = edit(tests, "from trader_domain.clock import SystemClock\n", "from trader_domain.clock import ManualClock, SystemClock\n")
    tests = edit(tests, "from trader_domain.exchange_models import AlgoStatus, Side\n", "from trader_domain.exchange_models import AlgoStatus, OrderStatus, Side\n")
    tests = edit(tests, "from trader_domain.exec_machine import AlgoRecord, AlgoState, PendingOp, TradeRecord, TradeState\n", "from trader_domain.exec_machine import AlgoRecord, AlgoState, EffectKind, PendingOp, TradeRecord, TradeState\n")
    tests = edit(tests, "from trader_domain.paper_ports import PaperState, native_facts\n", "from trader_domain.paper_ports import PaperSaved, PaperState, PaperTransition, native_facts, project_order\n")
    tests = edit(tests, "    from trader.store.connection import WriterConnection\n", "    from tests.unit.store.test_paper_primary_effect_completion_v2 import Model as QueryModel\n    from trader.store.connection import WriterConnection\n")
    tests = edit(tests, "    from trader_domain.venue_core import CoreAlgo\n", "    from trader_domain.venue_core import CoreAlgo\n    from trader_domain.venue_models import VenueOrder\n")
    changes[TEST] = tests + test_append.read_text()
patches, inverses, proof = [], [], {}
for path, text in changes.items():
    original = snapshot(path)
    candidate = text.encode()
    ast.parse(candidate)
    name = Path(path).stem
    (HERE / f"{name}.original.py").write_bytes(original)
    (HERE / f"{name}.candidate.py").write_bytes(candidate)
    patches.append("".join(difflib.unified_diff(original.decode().splitlines(keepends=True), text.splitlines(keepends=True), fromfile=f"a/{path}", tofile=f"b/{path}")))
    inverses.append("".join(difflib.unified_diff(text.splitlines(keepends=True), original.decode().splitlines(keepends=True), fromfile=f"a/{path}", tofile=f"b/{path}")))
    proof[path] = {"original_sha256": sha(original), "candidate_sha256": sha(candidate)}
(HERE / "checkpoint-query.patch").write_text("".join(patches))
(HERE / "checkpoint-query.inverse.patch").write_text("".join(inverses))
(HERE / "candidate-proof.json").write_text(json.dumps({"status": "WIP_CACHE_NOT_SOURCE_ACK", "pin": PIN, "files": proof}, indent=2) + "\n")
print(json.dumps(proof, indent=2))
