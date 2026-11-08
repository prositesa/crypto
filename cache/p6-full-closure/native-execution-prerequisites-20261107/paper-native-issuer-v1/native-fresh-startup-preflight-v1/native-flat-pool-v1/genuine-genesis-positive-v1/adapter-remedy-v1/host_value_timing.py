import sys,importlib.util,json,time,hashlib
from pathlib import Path
W=Path("C:/Users/NSDAA/CRYPTO/.claude/worktrees/root-g1-funddiag201");sys.path[:0]=[str(W),str(W/"src")]
p=W/"tests/unit/paper/test_financial_schema_adapters.py";spec=importlib.util.spec_from_file_location("e11_schema_timing",p);assert spec and spec.loader
m=importlib.util.module_from_spec(spec);sys.modules[spec.name]=m;spec.loader.exec_module(m)
policy=m._policy()
def before():
 b=m._before_data(policy);m.TypeAdapter(type(policy)).validate_json(b,strict=True);return b
assert before()==m.financial.encode_financial(policy)
rows={}
for label,fn in [("original",before),("fixed_schema",lambda:m.financial.encode_financial(policy))]:
 samples=[]
 for _ in range(5):
  t=time.perf_counter_ns();fn();samples.append(time.perf_counter_ns()-t)
 rows[label]=samples
result={"grade":"HOST_WINDOWS_SYNTHETIC_DATA_DIAGNOSTIC_NOT_NATIVE_PERFORMANCE","source_sha256":hashlib.sha256(Path(m.financial.__file__).read_bytes()).hexdigest(),"same_original_bytes":True,"original_full_root_validation_both_paths":True,"samples_ns":rows}
Path(__file__).with_name("HOST_VALUE_TIMING_1.json").write_text(json.dumps(result,indent=2)+"\n",encoding="utf-8");print(json.dumps(result))
