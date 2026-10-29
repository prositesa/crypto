from pathlib import Path
import hashlib,json,sys
S=Path("C:/Users/NSDAA/CRYPTO/.cache/continuation-20261024/linux-archives/P5-E15-GAP56-SOURCE-20261029/source")
sys.path[:0]=[str(S),str(S/"src")]
import pydantic
from pydantic import ValidationError
from tests.unit.paper import profile,order
from tests.unit.sim import profile as sim_profile,NOW
from trader_domain.exec_ids import DispatchKey
from trader_domain.risk_intent import RiskBook
from trader_domain.venue_models import VenueScope,VenueCapabilities
from trader_domain.venue_profile import VenueProfile
from trader_domain.venues import InstrumentKey
from trader_domain.exchange_models import TimeInForce
rows=[]
def copy_checked(label,base,overrides):
 fields=type(base).model_fields; raw=dict(base)
 assert set(raw)==set(fields)
 assert all(raw[k] is getattr(base,k) for k in fields)
 new=type(base).model_validate({**raw,**overrides},strict=True)
 assert all(getattr(new,k)==getattr(base,k) for k in fields if k not in overrides)
 assert all(getattr(new,k)==v for k,v in overrides.items())
 rows.append({"label":label,"model":type(base).__name__,"model_fields":len(fields),"all_raw_fields_same_typed_objects":True,"all_other_validated_fields_equal":True,"override_fields":list(overrides)})
 return new
old_refusals=[]
for inverse in (False,True):
 label="inverse" if inverse else "linear"
 if inverse:
  base=sim_profile(inverse=True)
  scope=VenueScope(book=RiskBook.PAPER,venue_id=base.capabilities.scope.venue_id,segment=base.key.segment)
  caps=copy_checked(label+"_capabilities",base.capabilities,{"scope":scope})
  p=copy_checked(label+"_profile",base,{"capabilities":caps})
 else:
  p=profile()
  caps=copy_checked(label+"_capabilities",p.capabilities,{})
  p=copy_checked(label+"_profile",p,{})
 assert type(p.key) is InstrumentKey and p.capabilities.scope.book is RiskBook.PAPER
 copy_checked(label+"_engine_latency0",p,{"latency_ns":0})
 copy_checked(label+"_traced_latency",p,{"latency_ns":1000000})
 copy_checked(label+"_minimum_notional",p,{"minimum_notional":__import__("decimal").Decimal(10)})
 original=order(p)
 assert type(original.key) is InstrumentKey and type(original.dispatch_key) is DispatchKey
 assert original.scope.book is RiskBook.PAPER
 for name,overrides in [("FOK",{"tif":TimeInForce.FOK}),("GTD",{"tif":TimeInForce.GTD,"good_till_date_ms":NOW//1000000+500})]:
  value=copy_checked(label+"_"+name,original,overrides)
  assert type(value.key) is InstrumentKey and type(value.dispatch_key) is DispatchKey and value.scope.book is RiskBook.PAPER
 for name,model in [("VenueProfile",p),("OrderRequest",original)]:
  try:type(model).model_validate(model.model_dump(mode="python"),strict=True)
  except ValidationError as exc:
   errors=exc.errors(include_url=False,include_context=False,include_input=False)
   assert any(row["type"] in {"dataclass_exact_type","dataclass_type"} for row in errors)
   old_refusals.append({"label":label,"model":name,"errors":errors})
  else:raise AssertionError("old serialized clone unexpectedly passed")
result={"status":"PURE_TYPED_CONSTRUCTOR_PARITY_GREEN","rows":rows,"original_serialized_clone_refusals_reproduced":old_refusals,"runtime":{"python":sys.version,"pydantic":pydantic.__version__},"source_archive":str(S),"source_gate_sha256":hashlib.sha256((S/"scripts/linux_gate.py").read_bytes()).hexdigest(),"fixture_module_imports":["tests.unit.paper","tests.unit.sim"],"only_profile_order_fixture_constructors_executed":True,"pytest_collection_or_testcases":0,"Docker_calls":0,"network_calls":0,"native_runs":0}
p=Path(__file__).with_name("pure-type-parity.json");assert not p.exists();p.write_bytes((json.dumps(result,indent=2)+"\n").encode("utf-8"));print(json.dumps(result),flush=True)
