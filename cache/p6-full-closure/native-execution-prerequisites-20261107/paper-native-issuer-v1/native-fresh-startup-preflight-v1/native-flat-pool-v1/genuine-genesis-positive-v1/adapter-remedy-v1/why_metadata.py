import sys,importlib.util,dataclasses,json
from pathlib import Path
W=Path("C:/Users/NSDAA/CRYPTO/.claude/worktrees/root-g1-funddiag201");sys.path[:0]=[str(W),str(W/"src")]
from trader_domain import paper_financial as f
from tests.unit.risk.test_ceilings import _ceiling
out={"unqualified":[],"meta_changes":[]}
for kind in {c for a,b,deps in f._CODEC_SCHEMA_TEMPLATES for c in deps}:
 if f._codec_class_definition(kind) is None and dataclasses.is_dataclass(kind):
  for field in dataclasses.fields(kind):
   for name,value in [("type",field.type),("default",field.default),("factory",field.default_factory),("metadata",field.metadata)]:
    if f._codec_definition(value) is None:out["unqualified"].append([kind.__name__,field.name,name,type(value).__name__])
for kind,original in f._CODEC_METADATA_ORIGINALS:
 # Trigger only the same genuine original metadata-bearing DATA constructor.
 _ceiling()
 now=f._codec_metadata_layout(kind)
 if now!=original:
  oldmap={ref.value:dict((n,v) for n,v,c in fields) for ref,fields in original}
  current={ref.value:dict((n,v) for n,v,c in fields) for ref,fields in now}
  out["meta_changes"].append({"kind":kind.__name__,"differences":[{"base":base.__name__,"added":sorted(set(vals)-set(oldmap.get(base,{}))),"removed":sorted(set(oldmap.get(base,{}))-set(vals)),"changed":[n for n in vals.keys()&oldmap.get(base,{}).keys() if vals[n]!=oldmap[base][n]]} for base,vals in current.items() if vals!=oldmap.get(base)]})
print(json.dumps(out,indent=2))
Path(__file__).with_name("HOST_METADATA_QUALIFICATION_CAUSE.json").write_text(json.dumps(out,indent=2)+"\n",encoding="utf-8")
