from pathlib import Path
from datetime import datetime,timezone
import json,hashlib,subprocess,ast
R=Path('C:/Users/NSDAA/CRYPTO');E=R/'.cache/p6-full-closure/canary-schedule-20261113/startup-vertical-source-lease-v1/native-core-schema-export-proposal-v1';J=E/'retained-startup-join-v1';W=R/'.claude/worktrees/wf_716d3a0b-6d1-1';TA=R/'.cache/claude-85437152/p5-primary-receiver/root-takeover-20261113'
def sha(x):return hashlib.sha256(x).hexdigest()
def git(*a):return subprocess.run(['git',*a],cwd=W,capture_output=True,check=True).stdout.decode('utf-8').strip()
meta_names=['factory-r16-physical-integration-20261117-v1/SOURCE_INTEGRATION.json','factory-r16-physical-integration-20261117-v1/STATIC_PHYSICAL2112_AFTER.json','factory-r16-physical-integration-20261117-v1/COMMITTED_SOURCE.json','P5_F17_EARLIER_CALLER_PRODUCER9_CACHE_LEASE.json','P5_F17_EXISTING_RISK_PARENT1_CACHE_ADDENDUM.json'];meta={}
for name in meta_names:
    raw=(TA/name).read_bytes();out=J/'metadata-inputs'/name;out.parent.mkdir(parents=True,exist_ok=True);assert not out.exists();out.write_bytes(raw);meta[name]={'sha256':sha(raw),'bytes':len(raw)}
assert meta[meta_names[0]]['sha256']=='bee8082990d4004c6c3485c7f9a323e81af1428a7615dafbf81eb67d8aadc912'
assert meta[meta_names[1]]['sha256']=='f8f95a0a79e385dcab08e36aabb01fecf5efdd920653e5e33581cdfccc41e0c7'
assert meta[meta_names[3]]['sha256'].startswith('4cad9954') and meta[meta_names[4]]['sha256'].startswith('79e78a')
names=['src/trader/store/runtime.py','src/trader/store/__init__.py','src/trader/store/migrate.py','src/trader/store/reader_thread.py','src/trader/store/writer_thread.py','src/trader/sys/service/app.py','src/trader/sys/service/execution_bootstrap.py','src/trader/sys/service/admin_composition.py','src/trader/sys/service/retained_job.py','tests/unit/service/test_app.py','tests/unit/service/test_execution_store.py','tests/unit/service/test_production_execution_inputs.py','tests/unit/service/test_default_paper_bootstrap.py','tests/unit/service/test_native_paper_fresh_bootstrap.py','tests/unit/store/test_execution_runtime.py']
head=git('rev-parse','HEAD');tree=git('rev-parse','HEAD^{tree}');index={}
for line in git('ls-files','--stage','--',*names).splitlines():
    info,name=line.split('\t',1);mode,oid,stage=info.split();assert stage=='0' and not oid.startswith('007735');index[name]={'mode':mode,'index_oid':oid}
assert set(index)==set(names),set(names)-set(index)
rows={};landmarks={}
for name in names:
    raw=(W/name).read_bytes();out=J/'before/currentP5'/name;out.parent.mkdir(parents=True,exist_ok=True);assert not out.exists();out.write_bytes(raw)
    rows[name]=index[name]|{'sha256':sha(raw),'bytes':len(raw),'selected_dirty':git('status','--porcelain','--untracked-files=no','--',name)}
    parsed=ast.parse(raw.decode('utf-8'));lines=raw.splitlines(keepends=True);found={}
    def walk(nodes,prefix=''):
        for node in nodes:
            if isinstance(node,(ast.FunctionDef,ast.AsyncFunctionDef,ast.ClassDef)):
                key=prefix+node.name
                if not isinstance(node,ast.ClassDef):
                    first=min([node.lineno]+[n.lineno for n in node.decorator_list]);found[key]={'lines':[first,node.end_lineno],'raw_sha256':sha(b''.join(lines[first-1:node.end_lineno])),'AST_sha256':sha(ast.dump(node,include_attributes=False).encode())}
                walk(node.body,key+'.')
    walk(parsed.body);landmarks[name]=found
assert rows['src/trader/store/runtime.py']['sha256']=='fab734ef369fb7e3bbbc17032cf4db0c8ce2cbe6806b177139a66d321a0f2640'
delta=git('diff','--name-only','728eb914894c75f79c0d9c050ecfb8d3e88b5c27',head,'--',*names).splitlines();assert not delta
assert git('rev-parse','HEAD')==head
out={'at':datetime.now(timezone.utc).isoformat(),'status':'CURRENT_P5_READONLY_PUBLIC_PREFLIGHT_ONLY_NO_NEW_CANDIDATE','physical_carrier_HEAD':head,'physical_carrier_tree':tree,'source_HEAD':'728eb914894c75f79c0d9c050ecfb8d3e88b5c27','source_tree':git('rev-parse','728eb914894c75f79c0d9c050ecfb8d3e88b5c27^{tree}'),'carrier_selected_public_source_delta':delta,'metadata_read_before_source':meta,'public_inputs':rows,'landmarks':landmarks,'limits':'No source patch/candidate/code edit. Previous20/CP26514 immutable. Active Candle seal90b381 and native_quote actualCore offloop fixture1lease768cd are excluded from edits/ownership. Existingstartup guard preserved. No protected old7 or aliases queried/read/stat/hash/blob; explicit public.py metadata screened before reads. No productimport/pytest/native/PG/Docker/build/SSH/network/.3.'}
target=J/'CURRENT_PUBLIC_INPUTS.json';target.write_text(json.dumps(out,ensure_ascii=False,indent=2)+'\n',encoding='utf-8');print(json.dumps({'path':str(target),'sha256':sha(target.read_bytes()),'source':out['source_HEAD'],'carrier':head,'source_files':len(rows),'source728_to_current_delta':delta,'selected_dirty':[n for n,r in rows.items() if r['selected_dirty']]},indent=2))
