"""Pure actualproduction codec proof; synthetic DATA only, no pytest/Store/socket."""
import ast,hashlib,json,sys
from pathlib import Path
sys.path.insert(0,str(Path.cwd()/"src"))
from trader.adapters.base import sbox_client as client
from trader_domain.canonical_json import canonical_bytes
q=Path(__file__).parent
source=(q/"sbox_client.py.preimage").read_text(encoding="utf-8")
n=next(n for n in ast.parse(source).body if isinstance(n,ast.FunctionDef) and n.name=="decode_reply")
namespace={k:getattr(client,k) for k in ["GateOutcome","loads_strict","canonical_bytes","decode","WireError","CanonicalJsonError","ProtocolRefusedError","_VERSION","_VERB"]}
exec(compile(ast.Module(body=[n],type_ignores=[]),"original_decode_reply_ast","exec"),namespace)
original=namespace["decode_reply"]
fixture=Path("tests/fixtures/sbox_gate_write_v1.json");outer=json.loads(fixture.read_text(encoding="utf-8"))["reply_outer"];canonical=canonical_bytes(outer);ident="SYNTHETIC_E7_REQUEST"
vectors={"whitespace":b" "+canonical+b"\n","member_order":json.dumps(dict(reversed(tuple(json.loads(canonical).items()))),separators=(",",":"),ensure_ascii=False).encode("utf-8"),"escape":canonical.replace(b"SYNTHETIC_E7_REQUEST",bytes([92])+b"u0053YNTHETIC_E7_REQUEST")}
assert client.decode_reply(canonical,ident)==original(canonical,ident)
rows=[]
for label,raw in vectors.items():
 assert json.loads(raw)==outer and raw!=canonical
 old=original(raw,ident);assert type(old) is client.GateOutcome and old.request_id==ident
 try:client.decode_reply(raw,ident)
 except client.ProtocolRefusedError as exc:assert str(exc)=="SBOX_REPLY_REFUSED" and exc.__context__ is None
 else:raise AssertionError("noncanonicalouteraccepted")
 rows.append({"case":label,"same_valid_JSON_object":True,"oldactualcodec_accepts":True,"currentactualcodec_localrefuses":True,"payload_not_echoed":True})
assert not any(k.startswith(("tests.","trader.store")) for k in sys.modules)
report={"status":"ACTUAL_OLD_NEW_CANONICAL_BYTE_CAUSE_PURE_GREEN","qualification":"syntheticDATA codec behavior only; no Linux gate/peer/auth/Store/native credit","source_sha256":hashlib.sha256(Path("src/trader/adapters/base/sbox_client.py").read_bytes()).hexdigest(),"original_sha256":hashlib.sha256((q/"sbox_client.py.preimage").read_bytes()).hexdigest(),"golden_sha256":hashlib.sha256(fixture.read_bytes()).hexdigest(),"positivecanonical_same_outcome":True,"cases":rows}
(q/"pure-proof.json").write_text(json.dumps(report,indent=2)+"\n",encoding="utf-8");print(json.dumps(report))
