import sys,json,dataclasses,hashlib
from pathlib import Path
W=Path("C:/Users/NSDAA/CRYPTO/.claude/worktrees/root-g1-funddiag201")
sys.path.insert(0,str(W/"src"))
from trader_domain import paper_financial as f
roots=(f.PaperFinancialPolicy,f.PaperFinancialInputs,f.PaperFinancialCut)
rows=[]
for root in roots:
 for name,field in root.model_fields.items():
  a,b=field.rebuild_annotation(),field.rebuild_annotation()
  rows.append({"owner":root.__name__,"field":name,"repeat_annotation_is_same":a is b,"metadata_count":len(field.metadata)})
out=Path(__file__).with_name("HOST_SCHEMA_IDENTITIES.json")
assert not out.exists()
out.write_text(json.dumps({"grade":"HOST_METADATA_ONLY","financial_values_or_owners_created":0,"rows":rows},indent=2)+"\n",encoding="utf-8")
print(json.dumps({"fields":len(rows),"stable_identity":sum(x["repeat_annotation_is_same"] for x in rows),"nonstable":[x for x in rows if not x["repeat_annotation_is_same"]],"sha256":hashlib.sha256(out.read_bytes()).hexdigest()}))
