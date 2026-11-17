from pathlib import Path
import hashlib,json,subprocess,datetime,os,sys
R=Path('C:/Users/NSDAA/CRYPTO');W=R/'.claude/worktrees/p6-portal-arabic-assets';B=R/'.cache/p6-full-closure/canary-schedule-20261113/startup-vertical-source-lease-v1';E=B/'safe-public-bootstrap-template-v1';T=R/'_wf/codex-01a187fc/run_p6_actual_source_count_http2553_20261114.py';OLD='007735c8c2f6a76bc7e5788597dbf8b32228b47f';NEW='eaa2021c1f614a2da1c5c9c484555758e3b21a02';BASE='b7641e7ad65fbd1994a785ab755fcac0244e4a7f'
PGREL='.cache/p6-full-closure/canary-schedule-20261113/startup-vertical-source-lease-v1/portal-http-runtime-next-v1/arabic-http-arch1-safe-template-current-pregate-v1';WORK='p6-http-arch1-safe-template-current-pg'
sha=lambda b:hashlib.sha256(b).hexdigest()
def g(w,*a):return subprocess.run(['git','-C',str(w),*a],capture_output=True,check=True).stdout
assert sha(T.read_bytes())=='c60c3d9b4e0029e353b6fdd92667ebe58df703f8605dd6c14bb42c5b7fe304f5'
head=g(W,'rev-parse','HEAD').decode().strip();tree=g(W,'rev-parse',head+'^{tree}').decode().strip();assert g(W,'symbolic-ref','--short','HEAD').decode().strip()=='codex/p6-portal-arabic-assets'
def rows(raw):
 out={}
 assert raw.endswith(b'\0')
 for entry in raw[:-1].split(b'\0'):
  meta,encoded=entry.split(b'\t',1);mode,kind,oid=meta.decode('ascii').split();name=encoded.decode('utf-8')
  assert mode in {'100644','100755'} and kind=='blob' and oid!=OLD and name!='deploy/router/bootstrap.toml' and name not in out
  out[name]={'mode':mode,'oid':oid}
 return out
current_raw=g(W,'ls-tree','-r','-z','--full-tree',head);current=rows(current_raw);assert len(current)==2553
# Baseline is parsed as metadata only: its old opaque template is never loaded.
base={}
for entry in g(W,'ls-tree','-r','-z','--full-tree',BASE)[:-1].split(b'\0'):
 m,n=entry.split(b'\t',1);mode,kind,oid=m.decode().split();assert kind=='blob';base[n.decode('utf-8')]={'mode':mode,'oid':oid}
assert set(current)==set(base);assert {n for n in current if current[n]!=base[n]}=={'deploy/router/bootstrap.example.toml','docs/HANDOFF.md'}
assert current['deploy/router/bootstrap.example.toml']=={'mode':'100644','oid':NEW}
index={}
for entry in g(W,'ls-files','--stage','-z')[:-1].split(b'\0'):
 m,n=entry.split(b'\t',1);mode,oid,stage=m.decode().split();assert stage=='0';index[n.decode('utf-8')]={'mode':mode,'oid':oid}
assert index==current
assert sha((W/'tests/architecture/test_tripwires.py').read_bytes())=='4788dc229084c4bb4fe7e4c2468300638c4d31f29bd1f157e1ac42e72d6df59b'
assert sha((W/'deploy/router/bootstrap.example.toml').read_bytes())=='b0ad3c1274e6d08ba3174632e3189e6522f48ff5207bfd5074a8eff2fc14b734'
assert sha((E/'IR.json').read_bytes())=='685df03030e040f46bac999de40bf6ccfd603d30a160977998064e8a33fa3149'
argv=[sys.executable,'-I','-B','-X','utf8',str(T),head,tree,'2553',PGREL,WORK]
fence={'at':datetime.datetime.now(datetime.UTC).isoformat(),'status':'COMPLETE_IMMUTABLE_METADATA_DENIED_OID_ABSENT_BEFORE_ORIGINAL_WORKTREE_CAPTURE','head':head,'tree':tree,'source_metadata_sha256':sha(current_raw),'count':len(current),'index_tree_metadata_exact':True,'all_rows_denied_OID_absent':True,'protected_oldname_absent':True,'only_dependency_delta_from_reviewed_b764':['deploy/router/bootstrap.example.toml','docs/HANDOFF.md'],'fresh_public_template_oid':NEW,'fresh_public_template_IR_sha256':'685df03030e040f46bac999de40bf6ccfd603d30a160977998064e8a33fa3149','ARCH1_static_and_independent_review_reused':'a73e/1f9d exact4788; no source changes or repeated static run','argv':argv,'scope':'Original current default pregate only; no runtime/Docker/native/build'}
p=E/'HTTP_PG_METADATA_FENCE.json';assert not p.exists();p.write_text(json.dumps(fence,indent=2)+'\n',encoding='utf-8');print('PG_METADATA_FENCE',sha(p.read_bytes()),head,tree,flush=True)
subprocess.run(argv,cwd=R,check=True)
