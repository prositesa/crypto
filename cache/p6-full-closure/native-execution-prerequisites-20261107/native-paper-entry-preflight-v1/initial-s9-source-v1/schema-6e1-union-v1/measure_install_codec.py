import ast
import hashlib
import importlib.util
import json
import sys
from decimal import Decimal
from pathlib import Path

W=Path("C:/Users/NSDAA/CRYPTO/.claude/worktrees/p5-native-paper-issuer")
Q=Path(__file__).parent
sys.path[:0]=[str(W),str(W/"src")]
test=W/"tests/unit/paper/test_financial_schema_adapters.py"
spec=importlib.util.spec_from_file_location("e11_install_codec_public_data",test)
assert spec and spec.loader
m=importlib.util.module_from_spec(spec);sys.modules[spec.name]=m;spec.loader.exec_module(m)
from trader_domain.paper_ports import PaperState, decode_state, encode_state

rows=[]
for native in (True,False):
    policy=m._policy(native=native);row=policy.instruments[0];clock=m.ManualClock(1_800_000_000_000_000_000)
    record=m.capture_engine(m.VenueCore(row.profile,clock,wallet=row.initial_wallet,isolated_collateral=Decimal(0) if native else row.isolated_collateral,leverage=1 if native else row.leverage,native_flat_pool=native),book_update_id=None,mark_event_ms=None,captured_utc_ns=clock.now_utc_ns())
    state=PaperState(format_version=1,fill_model_version=1,calibration="UNCALIBRATED",scope=row.profile.capabilities.scope,engines=(record,),contexts=(),wire_counter=0)
    original=encode_state(state);installed=decode_state(original)
    assert type(installed) is type(state) is PaperState
    assert installed is not state and installed==state
    assert encode_state(installed)==original
    changed=installed.model_copy(update={"wire_counter":1})
    assert type(changed) is PaperState and encode_state(changed)!=original
    rows.append({"kind":"NATIVE_FLAT_PUBLIC_DATA" if native else "LEGACY_PUBLIC_DATA","exact_types":True,"installed_is_original_state":False,"installed_value_equal":True,"original_canonical_bytes_equal":True,"wire_counter_changed_canonical_bytes_equal":False,"state_sha256":hashlib.sha256(original).hexdigest()})
venue=W/"src/trader/adapters/paper/venue.py"
tree=ast.parse(venue.read_text(encoding="utf-8"));cls=next(n for n in tree.body if isinstance(n,ast.ClassDef) and n.name=="PaperVenue")
install=next(n for n in cls.body if isinstance(n,ast.FunctionDef) and n.name=="_install")
assign=install.body[0];assert isinstance(assign,ast.Assign)
assert ast.dump(assign.value,include_attributes=False)==ast.dump(ast.parse("decode_state(encode_state(saved.transition.state))",mode="eval").body,include_attributes=False)
assert any(isinstance(n,ast.Assign) and ast.dump(n.targets[0],include_attributes=False)==ast.dump(ast.parse("self._saved, self._state = saved, state").body[0].targets[0],include_attributes=False) for n in install.body)
source=W/"src/trader/sys/service/paper_financial_source.py"
out={"grade":"ACTUAL_ORIGINAL_CODEC_HOST_DATA_CAUSAL_NOT_NATIVE_OWNER_OR_RESTORATION_PROOF","source":"81f2af639 result-onlycarrier/nativeexecuted2a5 exactproducts","native_failure":"ROOT-S9-FOUR-2A5-ARM positive756 impossiblecrossdecodedidentity; raw+receipt preserved","original_install_ast_sha256":hashlib.sha256(ast.dump(install,include_attributes=False).encode()).hexdigest(),"chain":"NativePaperFinancialSource.install invokes ORIGINAL PaperVenue._install onactual committedWriter; originalinstall decodesstate then assigns self._saved=saved,self._state=decoded; newS9guard demands decoded IS saved.transition.state","codec_file_sha256":hashlib.sha256((W/"src/trader_domain/paper_ports.py").read_bytes()).hexdigest(),"source_file_sha256":hashlib.sha256(source.read_bytes()).hexdigest(),"data_controls":rows,"before_product":"No trackedproduct edits/guards/clock/timeouts changed; syntheticDATA here provescodec/representationonly, no actualActor/Store/currenthistory approval","remedy_constraint":"Canonical exact originalstatecodec equality AFTER genuineowner/actor/scope/currentSaved/history validation; retain original installed localstate/saved identities through physicalWriter boundary, not equals-only/dropguard"}
(Q/"HOST_INSTALL_CODEC_CAUSE.json").write_text(json.dumps(out,indent=2)+"\n",encoding="utf-8")
print(json.dumps(out,indent=2))
