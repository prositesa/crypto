from pathlib import Path
from datetime import datetime, timezone
import ast
import hashlib
import json
import subprocess

R=Path('C:/Users/NSDAA/CRYPTO')
W=R/'.claude/worktrees/wf_716d3a0b-6d1-1'
M=R/'.claude/worktrees/p6-market-schema-metadata'
S=R/'.claude/worktrees/p5-stdlib3148-input-a'
F=R/'.cache/p6-full-closure/canary-schedule-20261113/startup-vertical-source-lease-v1/native-core-schema-export-proposal-v1/preflight'
A=F.parent.parent/'native-core-schema-export-audit-v1'
def sha(raw):return hashlib.sha256(raw).hexdigest()
def git(w,*args):return subprocess.run(['git',*args],cwd=w,capture_output=True,check=True).stdout.decode('utf-8').strip()
auditraw=(A/'AUDIT.json').read_bytes()
assert sha(auditraw)=='9993a167725fa93002603fe255664171af2ec76e9d46a742ac811aeeccb9e4cf'
audit=json.loads(auditraw)
core5=audit['one_delegateable_goal']['Core5_source_lease']
test6=audit['one_delegateable_goal']['Core_test_lease']
companions=['src/trader/admin/api/api.py','src/trader/sys/service/server.py','src/trader/sys/service/retained_job.py','src/trader/sys/service/native_risk_reads.py','src/trader/store/reader_thread.py','src/trader/store/writer_thread.py','src/trader/store/store.py','src/trader/store/migrate.py','src/trader/store/connection.py','src/trader/store/runtime_facts.py','src/trader/sys/service/runtime_inputs.py','src/trader/sys/service/paper_inputs.py','src/trader/sys/service/execution_bootstrap.py','tests/architecture/test_tripwires.py','tests/architecture/test_process_boundaries.py','tests/architecture/test_import_contracts.py','tests/architecture/rules/scope.py','docs/ARCHITECTURE.md','docs/spec/RULES-PRECEDENCE.md','docs/spec/readme-answers.md','AGENTS.md','docs/spec/mistakes-ledger.md','docs/HANDOFF.md']
paths=list(dict.fromkeys(core5+test6+companions))
def freeze(w,label,names):
    head=git(w,'rev-parse','HEAD')
    tree=git(w,'rev-parse','HEAD^{tree}')
    index={}
    for line in git(w,'ls-files','--stage','--',*names).splitlines():
        meta,path=line.split('\t',1)
        mode,oid,stage=meta.split()
        assert stage=='0'
        index[path]={'mode':mode,'index_oid':oid}
    assert set(index)==set(names), sorted(set(names)-set(index))
    rows={}
    for path in names:
        raw=(w/path).read_bytes()
        target=F/'before'/label/path
        target.parent.mkdir(parents=True,exist_ok=True)
        assert not target.exists(), str(target)
        target.write_bytes(raw)
        status=git(w,'status','--porcelain','--untracked-files=no','--',path)
        rows[path]=index[path]|{'sha256':sha(raw),'bytes':len(raw),'selected_dirty':status,'snapshot':str(target)}
    assert git(w,'rev-parse','HEAD')==head, label+' HEAD advanced during snapshot'
    return {'worktree':str(w),'HEAD':head,'tree':tree,'branch':git(w,'branch','--show-current'),'selected_dirty':git(w,'status','--porcelain','--untracked-files=no','--',*names),'public_inputs':rows}
assert git(W,'branch','--show-current')=='claude/p5-primary-receiver'
owner=freeze(W,'P5_owner',paths)
snap=freeze(S,'e9c_diagnostic_snapshot',core5+test6+['src/trader/store/store.py'])
assert snap['HEAD']=='e9c1083dcebcb079fac68d96f582122b54e0ee4b'
ancestry=subprocess.run(['git','merge-base','--is-ancestor',snap['HEAD'],owner['HEAD']],cwd=W,capture_output=True).returncode==0
assert ancestry
baselinecmp={p:{'equal_physical_sha':owner['public_inputs'][p]['sha256']==snap['public_inputs'][p]['sha256'],'owner_sha256':owner['public_inputs'][p]['sha256'],'e9c_sha256':snap['public_inputs'][p]['sha256']} for p in core5+test6+['src/trader/store/store.py']}
meta_names=['src/trader/store/migrate.py','src/trader/store/market_schema.py','src/trader/store/migrations/0005_market.sql','src/trader/store/runtime.py','src/trader/store/runtime_facts.py','src/trader/store/store.py','src/trader/sys/service/app.py','tests/architecture/test_tripwires.py','tests/unit/store/test_market_schema.py','tests/unit/store/test_execution_runtime.py','tests/unit/service/test_app.py']
tracked=set(git(M,'ls-files','--',*meta_names).splitlines())
missing=sorted(set(meta_names)-tracked)
meta=freeze(M,'Meta202',sorted(tracked))
meta['requested_missing_public_names']=missing
effective={}
for path,old in audit['effective_inputs_sha256'].items():
    raw=(R/path).read_bytes()
    target=F/'before/effective'/path
    target.parent.mkdir(parents=True,exist_ok=True)
    target.write_bytes(raw)
    effective[path]={'sha256':sha(raw),'audit_sha256':old,'audit_reuse_current_exact':sha(raw)==old}
head_records=git(R,'worktree','list','--porcelain').split('\n\n')
selected_metadata=[b for b in head_records if any(str(w).replace('\\','/') in b for w in (W,M,S))]
out={'at':datetime.now(timezone.utc).isoformat(),'status':'READONLY_PRE_EDIT_PUBLIC_SOURCE_SNAPSHOT_NO_SOURCE_LEASE','reuse_audit_sha256':sha(auditraw),'owner':owner,'diagnostic_snapshot':snap,'owner_e9c_ancestry':ancestry,'owner_vs_e9c_public_comparison':baselinecmp,'Meta202':meta,'effective':effective,'worktree_metadata_selected':selected_metadata,'core5':core5,'test6':test6,'companions_readonly':companions,'limits':'Only explicitly selected tracked public file bytes/index metadata were accessed. No source/HF/PR edits, product imports/pytest/Docker/native/SSH/runtime/network or dependency integration. Protected path/name/blob/stat/hash not queried; no global status/tree content inventory.'}
target=F/'BEFORE.json'
assert not target.exists()
target.write_text(json.dumps(out,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
print(json.dumps({'BEFORE':str(target),'sha256':sha(target.read_bytes()),'P5ownerHEAD':owner['HEAD'],'P5ownerTree':owner['tree'],'owner_selected_dirty':owner['selected_dirty'],'Store_sha256':owner['public_inputs']['src/trader/store/store.py']['sha256'],'e9c_equal_all12':all(v['equal_physical_sha'] for v in baselinecmp.values()),'MetaHEAD':meta['HEAD'],'Meta_requested_missing':missing,'effective_all_reused':all(v['audit_reuse_current_exact'] for v in effective.values())},ensure_ascii=False,indent=2))
