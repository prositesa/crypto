from pathlib import Path
from dataclasses import replace
from types import MappingProxyType
from hashlib import sha256
from pydantic import TypeAdapter
from tests.unit.risk.test_memory_store import _repo, _case
from tests.unit.risk.test_paper_native_context import paper_native_case, native_context, anchors
from tests.unit.risk.test_paper_native_inputs import native_source
from trader.risk.native_paper import encode_paper_root, prepare_native_paper_decision, replay_paper_step
from trader.risk.memory_store import _Book, PreparedDecision, EvaluationRequest, AdmissionStamp, ContextBinding, Committed
from trader.risk.reservations import reservation_spec_from_context
from trader_domain.risk_inputs import NativePaperSourceV2, RiskInputs
from trader_domain.risk_reservations import empty_ledger, reserve, reservation_views
from trader_domain.risk_intent import RiskBook
from trader_domain.canonical_json import canonical_bytes, loads_strict
from trader_domain.paper_financial import native_paper_projection
from trader_domain.risk_ceilings import native_paper_guard_facts
original = _repo(_case())._capture_root()
state = paper_native_case()[3]
before = replace(original, books=MappingProxyType({RiskBook.PAPER:_Book(0,(state,),empty_ledger(RiskBook.PAPER),(),None)}))
source=NativePaperSourceV2(version=2,economic_source=native_source(),economic_event_id="a"*64,economic_audit_sequence=1,risk_publication_id="b"*64,risk_revision=0,risk_audit_head=before.head,risk_ledger_json=canonical_bytes(loads_strict(TypeAdapter(type(before.books[RiskBook.PAPER].ledger)).dump_json(before.books[RiskBook.PAPER].ledger))).decode("ascii"))
supplied=paper_native_case(source.economic_source)
projection=native_paper_projection(source)
inputs=RiskInputs.model_validate(supplied[1].model_dump()|{"native_paper":source,"accounts":projection.accounts,"reservations":reservation_views(projection.reservation_ledger).views},strict=True)
guard=native_paper_guard_facts(source,None)
original_origin=supplied[5].guard_origin
assert original_origin is not None
origin=type(original_origin).model_validate(original_origin.model_dump()|{"virtual_account_hash":guard.virtual_account_hash},strict=True)
policy=replace(supplied[5],guard=guard,guard_origin=origin)
from trader_domain.risk_evaluate import evaluate_gates, _entry, _early_codes, _EntryCase
import traceback
try:
    inputs=inputs.canonical_snapshot()
    gates=evaluate_gates(supplied[0],inputs,supplied[2],supplied[3],policy)
    print("PUBLIC_DATA_GATES",gates.open,tuple(code.name for code in gates.codes))
    if gates.open:
        early=_early_codes(supplied[0],inputs,supplied[2],supplied[3],policy)
        print("PUBLIC_DATA_EARLY",tuple(code.name for code in early))
        case=_EntryCase(supplied[0],inputs,supplied[2],supplied[3],supplied[4],policy,gates)
        result=case.answer(case.search())
        print("PUBLIC_DATA_ENTRY",result.verdict.decision.name,tuple(code.name for code in result.verdict.reason_codes))
except Exception as error:
    print("PUBLIC_DATA_EXCEPTION_CLASS",type(error).__name__)
    for frame in traceback.extract_tb(error.__traceback__):
        print("PUBLIC_DATA_FRAME",Path(frame.filename).name,frame.name,frame.lineno)
