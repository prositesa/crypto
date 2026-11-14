from pathlib import Path
from datetime import datetime, timezone
import hashlib,json,subprocess
R=Path('C:/Users/NSDAA/CRYPTO')
F=R/'.cache/p6-full-closure/canary-schedule-20261113/startup-vertical-source-lease-v1/native-core-schema-export-proposal-v1/preflight'
base=json.loads((F/'BEFORE.json').read_text(encoding='utf-8'))
def sha(raw):return hashlib.sha256(raw).hexdigest()
def git(w,*a):return subprocess.run(['git',*a],cwd=w,capture_output=True,check=True).stdout.decode('utf-8').strip()
groups={'P5_owner':['pyproject.toml','tests/unit/store/test_e4_migrate.py','src/trader/risk/inputs.py','tests/unit/risk/test_collector.py','src/trader/sys/service/paper_runtime.py','src/trader/sys/service/paper_service.py','src/trader/store/repos/paper.py'],'Meta202':['docs/ARCHITECTURE.md','tests/unit/store/test_e4_migrate.py']}
out={'at':datetime.now(timezone.utc).isoformat(),'purpose':'Finite read-only dependency/wire/layer/constructor/collector public supplemental originals','groups':{}}
for label,paths in groups.items():
    info=base['owner'] if label=='P5_owner' else base['Meta202']
    w=Path(info['worktree'])
    assert git(w,'rev-parse','HEAD')==info['HEAD'],label
    index={}
    for line in git(w,'ls-files','--stage','--',*paths).splitlines():
        meta,path=line.split('\t',1);mode,oid,stage=meta.split();assert stage=='0'
        index[path]={'mode':mode,'index_oid':oid}
    assert set(index)==set(paths),set(paths)-set(index)
    rows={}
    for path in paths:
        raw=(w/path).read_bytes(); target=F/'before'/label/path
        assert not target.exists(),path
        target.parent.mkdir(parents=True,exist_ok=True);target.write_bytes(raw)
        rows[path]=index[path]|{'sha256':sha(raw),'bytes':len(raw),'selected_dirty':git(w,'status','--porcelain','--untracked-files=no','--',path),'snapshot':str(target)}
    out['groups'][label]={'worktree':str(w),'HEAD':info['HEAD'],'tree':info['tree'],'public_inputs':rows}
out['Meta_e557_to_29b_current_public_delta']=git(Path(base['Meta202']['worktree']),'diff','--name-only','e557f36fce496a8794a92ed7bc369de6d5edb917','HEAD','--','src','tests','docs','AGENTS.md','pyproject.toml').splitlines()
out['Meta_original_metadata10_commit']='2a47b1e3f6f14bf815d37c8a3e3a753f7eb28436'
out['Meta_metadata10_public_paths']=git(Path(base['Meta202']['worktree']),'show','--format=','--name-only',out['Meta_original_metadata10_commit'],'--','src','tests','docs/ARCHITECTURE.md').splitlines()
target=F/'BEFORE_SUPPLEMENT.json';assert not target.exists();target.write_text(json.dumps(out,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
print(json.dumps({'path':str(target),'sha256':sha(target.read_bytes()),'counts':{k:len(v['public_inputs']) for k,v in out['groups'].items()},'metadata10_count':len(out['Meta_metadata10_public_paths'])},ensure_ascii=False))
