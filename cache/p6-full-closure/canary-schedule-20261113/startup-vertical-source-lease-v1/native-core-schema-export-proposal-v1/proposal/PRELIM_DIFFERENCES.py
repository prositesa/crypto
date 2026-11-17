from pathlib import Path
import ast,json,difflib
P=Path('C:/Users/NSDAA/CRYPTO/.cache/p6-full-closure/canary-schedule-20261113/startup-vertical-source-lease-v1/native-core-schema-export-proposal-v1/proposal');F=P.parent/'preflight/before/P5_owner'
def functions(source):
    return {n.name:ast.dump(n,include_attributes=False) for n in ast.walk(ast.parse(source)) if isinstance(n,(ast.FunctionDef,ast.AsyncFunctionDef))}
out={}
for name in ['src/trader/store/migrate.py','tests/unit/store/test_e4_migrate.py']:
    a=(F/name).read_text(encoding='utf-8');b=(P/'dependency/target'/name).read_text(encoding='utf-8');old,new=functions(a),functions(b)
    out[name]={'old_functions_changed':[n for n in old if n not in new or old[n]!=new[n]],'new_functions':sorted(new.keys()-old.keys())}
name='docs/ARCHITECTURE.md';a=(P/'base'/name).read_text(encoding='utf-8');b=(P/'dependency/target'/name).read_text(encoding='utf-8');diff=list(difflib.unified_diff(a.splitlines(),b.splitlines(),n=2));out[name]={'diff_lines':len(diff),'diff':diff}
(P/'DEPENDENCY_PRELIM_DIFF.json').write_text(json.dumps(out,ensure_ascii=False,indent=2)+'\n',encoding='utf-8');print(json.dumps(out,ensure_ascii=False,indent=2))
