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
from trader_domain.risk_state import RiskState, establish_restored
supplied_state=paper_native_case()[3]
initial=RiskState.start(book=RiskBook.PAPER,scope=supplied_state.scope,equity=supplied_state.ledger.equity,durable=True,now_ns=supplied_state.last_observed_ns)
state=establish_restored(initial,ledger=initial.ledger,day=initial.day,now_ns=initial.last_observed_ns,reconciled=True).state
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
context=native_context((supplied[0],inputs,supplied[2],state,supplied[4],policy))
answer=context.replay(**anchors(context)).answer
record=context.cited_record();spec=reservation_spec_from_context(context.to_bytes(),**anchors(context))
unit=PreparedDecision(EvaluationRequest(supplied[0]),AdmissionStamp(RiskBook.PAPER,0,before.head),answer,(),(record,),ContextBinding(context.to_bytes(),context.context_hash,context.payload.release_sha256,record.record_hash),spec,reserve(before.books[RiskBook.PAPER].ledger,spec).ledger)
parent=sha256(encode_paper_root(before)).hexdigest()
result=prepare_native_paper_decision(before,unit,source,parent=parent)
assert isinstance(result.result,Committed) and result.after is not None and result.step is not None
assert result.result.receipt.cash is not None
assert encode_paper_root(replay_paper_step(before,result.step,parent))==encode_paper_root(result.after)
assert before.books[RiskBook.PAPER].revision==0
import trader.risk.native_paper as origin
print("HOST_PUBLIC_DATA_NATIVE_DECISION_KERNEL_PASS",origin.__file__)
