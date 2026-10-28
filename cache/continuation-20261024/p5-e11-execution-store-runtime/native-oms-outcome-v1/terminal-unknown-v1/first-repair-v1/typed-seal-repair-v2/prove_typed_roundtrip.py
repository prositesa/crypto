"""Pure synthetic Domain codec controls; no pytest, Store, network or authority."""
import hashlib,json,sys
from pathlib import Path
from dataclasses import replace
from decimal import Decimal
from fractions import Fraction
sys.path.insert(0,str(Path.cwd()/"src"))
from trader_domain.contract_family import ContractFamily,ContractVenue
from trader_domain.exec_ids import DispatchKey,DispatchPurpose
from trader_domain.exec_machine import OrderRecord,OrderState,OrderEvidence,EvidenceSource
from trader_domain.exec_publication import OrderOutcomeData,OrderOutcomeKind,OutcomeDisposition,_issue_prepared_order_outcome,_outcome_bytes
from trader_domain.exec_journal import note_payload
from trader_domain.outcomes import ClassifiedOutcome,ClassifiedWriteOutcome,OutcomeClass
from trader_domain.risk_intent import RiskBook
from trader_domain.risk_reservations import ReservationEvent,ReservationEventKind,OrderBinding,empty_ledger
from trader_domain.risk_codes import RiskCode
from trader_domain.venue_models import VenueScope,VenueResult
from trader_domain.venues import InstrumentKey,venue_of
scope=VenueScope(book=RiskBook.LIVE,venue_id=venue_of(ContractVenue.USD_M),segment=ContractVenue.USD_M)
key=InstrumentKey(scope.segment,"BTCUSDT"); cid="entL00"+"0"*26
before=OrderRecord(scope,key,ContractFamily.CRYPTO_PERPETUAL,cid,Decimal(10),1000000000,None,None,state=OrderState.SENT,sent_mono_ns=10000000000,sent_exchange_ms=1000,acceptance_horizon_mono_ns=11000000000)
dispatch=DispatchKey("ti_"+"0"*26,DispatchPurpose.PRIMARY,0,0)
ledger=empty_ledger(RiskBook.LIVE); binding=OrderBinding(RiskBook.LIVE,key,None,cid)
results=[]
for name,state,kind,units,write in [("unknown-write",OrderState.UNKNOWN,OrderOutcomeKind.UNKNOWN,None,True),("rejected-write-zero-rational",OrderState.REJECTED,OrderOutcomeKind.REJECTED,Fraction(0,1),True),("cancelled-read-exact-rational",OrderState.CANCELED,OrderOutcomeKind.CANCELED,Fraction(1,8),False)]:
 outcome=ClassifiedWriteOutcome(OutcomeClass.INDETERMINATE if units is None else OutcomeClass.REJECTED,"synthetic:pure_codec",segment=scope.segment,reason_code=RiskCode.INDETERMINATE,needs_clock_resync=True,retry_after_ms=200) if write else ClassifiedOutcome(OutcomeClass.ACCEPTED,"synthetic:pure_codec")
 evidence=OrderEvidence(EvidenceSource.QUERY,scope,key,ContractFamily.CRYPTO_PERPETUAL,cid,12000000000,result=VenueResult(outcome,None))
 after=replace(before,state=state,cumulative_quantity=Decimal(0) if units is None else Decimal(units.numerator)/Decimal(units.denominator))
 lifecycle=ReservationEvent(ReservationEventKind.UNKNOWN if units is None else ReservationEventKind.TERMINAL,"synthetic:pure_codec",binding,units,"a"*64)
 data=OrderOutcomeData(dispatch,before,after,evidence,(),ledger,ledger,"synthetic:reservation","b"*64,"c"*64,kind,OutcomeDisposition.FRESH,lifecycle)
 writer=object(); prepared=_issue_prepared_order_outcome(writer,data); copied=prepared.data
 assert copied is not data and copied.evidence is not data.evidence and copied.evidence.result is not data.evidence.result
 assert type(copied.evidence.result.outcome) is type(outcome)
 assert copied.evidence.result.outcome==outcome and copied.lifecycle.units==units
 assert units is None or type(copied.lifecycle.units) is Fraction
 assert _outcome_bytes(copied)==_outcome_bytes(data)
 assert note_payload(dispatch,copied.evidence)==note_payload(dispatch,evidence)
 if write:
  object.__setattr__(copied.evidence.result.outcome,"retry_after_ms",400)
  assert prepared.data.evidence.result.outcome.retry_after_ms==200
  object.__setattr__(evidence.result.outcome,"retry_after_ms",999)
  try:prepared.check(writer)
  except ValueError as exc:assert str(exc)=="native OMS outcome preparation owner or data changed"
  else:raise AssertionError("metadata mutation escaped full typed seal")
 results.append({"case":name,"exact_subtype":type(copied.evidence.result.outcome).__name__,"exact_fraction":str(units),"canonical_cause_equal":True,"detached_copy":True,"all_payload_bytes_equal":True,"metadata_tamper_rejected":write})
assert not any(n.startswith(("tests.","trader.store","trader.risk")) for n in sys.modules)
report={"status":"PURE_DOMAIN_TYPED_ROUNDTRIP_GREEN","no_pytest_Store_network_or_native":True,"qualification":"synthetic constructor-valid codec proof only; not exchange, Store, financial or authoritative acceptance","source_sha256":hashlib.sha256(Path("src/trader_domain/exec_publication.py").read_bytes()).hexdigest(),"cases":results}
Path(__file__).with_name("pure-roundtrip-proof.json").write_text(json.dumps(report,indent=2)+"\n",encoding="utf-8");print(json.dumps(report))
