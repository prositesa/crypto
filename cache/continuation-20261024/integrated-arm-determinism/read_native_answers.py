from pathlib import Path
import sys,json,hashlib
sys.dont_write_bytecode=True
source=Path(sys.argv[1]).resolve()
sys.path[:0]=[str(source/'src'),str(source)]
from tests.unit.risk import test_determinism as native
from trader_domain import risk_evaluate,risk_verify
result={"source":str(source),"cases":{},"imports":{}}
for name,(build,pinned) in native.PINNED.items():
 case=build()
 answer=risk_evaluate.evaluate(*case)
 texts=native.fingerprint(case,answer)
 observed=native.digests(texts)
 result["cases"][name]={"pinned":dict(pinned),"observed":observed,"matches_pinned":observed==dict(pinned),"decision":str(answer.verdict.decision),"approved_quantity":str(answer.verdict.approved_quantity),"independent_verify":risk_verify.verify_approval(*case,answer),"answer":json.loads(texts["answer"]),"record":json.loads(texts["record"])}
for name,module in sorted(sys.modules.items()):
 if name.split('.')[0] in {"tests","trader","trader_domain","trader_safebox"}:
  file=getattr(module,"__file__",None)
  if file:
   path=Path(file).resolve()
   if not path.is_relative_to(source):
    raise RuntimeError("unexpected module source: "+name+"="+str(path))
   result["imports"][name]={"path":str(path),"relative":path.relative_to(source).as_posix(),"sha256":hashlib.sha256(path.read_bytes()).hexdigest()}
Path(sys.argv[2]).write_text(json.dumps(result,ensure_ascii=True,indent=2)+"\n",encoding="utf-8")
print(json.dumps({"source":str(source),"cases":{k:{x:v[x] for x in ["matches_pinned","decision","approved_quantity","independent_verify"]} for k,v in result["cases"].items()},"pinned_imports":len(result["imports"])},ensure_ascii=True))
