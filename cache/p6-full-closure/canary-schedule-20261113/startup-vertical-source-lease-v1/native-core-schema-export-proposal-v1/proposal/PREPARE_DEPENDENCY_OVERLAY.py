from pathlib import Path
import hashlib,json,subprocess
from datetime import datetime,timezone
E=Path('C:/Users/NSDAA/CRYPTO/.cache/p6-full-closure/canary-schedule-20261113/startup-vertical-source-lease-v1/native-core-schema-export-proposal-v1')
P=E/'proposal';F=E/'preflight';b=json.loads((F/'BEFORE.json').read_text(encoding='utf-8'));s=json.loads((F/'BEFORE_SUPPLEMENT.json').read_text(encoding='utf-8'))
W=Path(b['owner']['worktree']);M=Path(b['Meta202']['worktree'])
def sha(x):return hashlib.sha256(x).hexdigest()
def git(*a):return subprocess.run(['git',*a],cwd=W,capture_output=True,check=True).stdout
ancestor=git('merge-base',b['owner']['HEAD'],'e557f36fce496a8794a92ed7bc369de6d5edb917').decode().strip()
rows={};conflicts=[]
for name in s['Meta_metadata10_public_paths']:
    meta=(F/'before/Meta202'/name).read_bytes(); owner=(F/'before/P5_owner'/name)
    assert sha(meta)==(b['Meta202']['public_inputs']|s['groups']['Meta202']['public_inputs'])[name]['sha256']
    dr=P/'dependency'; ms=dr/'meta-e557'/name;ms.parent.mkdir(parents=True,exist_ok=True);ms.write_bytes(meta)
    original=subprocess.run(['git','show',ancestor+':'+name],cwd=W,capture_output=True)
    ar=dr/'ancestor'/name;ar.parent.mkdir(parents=True,exist_ok=True)
    if original.returncode==0:ar.write_bytes(original.stdout)
    if not owner.exists():
        assert original.returncode!=0,name+' ownerless but ancestor exists requires manual boundary'
        result=meta;rc=0;kind='NEW_META_MODULE_NO_OWNER_REPLACEMENT'
    else:
        own=owner.read_bytes();cr=dr/'P5-original'/name;cr.parent.mkdir(parents=True,exist_ok=True);cr.write_bytes(own)
        assert original.returncode==0,name
        run=subprocess.run(['git','-c','core.autocrlf=false','merge-file','--stdout','--diff3',str(cr),str(ar),str(ms)],cwd=dr,capture_output=True)
        result=run.stdout;rc=run.returncode;kind='EXPLICIT_CACHE_ONLY_TEXTUAL_3WAY_CANDIDATE_UNQUALIFIED'
        if rc:conflicts.append(name)
        rr=dr/'merge-raw'/name;rr.parent.mkdir(parents=True,exist_ok=True);rr.write_bytes(result)
        (rr.parent/(rr.name+'.stderr')).write_bytes(run.stderr)
    out=dr/'target'/name;out.parent.mkdir(parents=True,exist_ok=True);out.write_bytes(result)
    if not rc:
        target=P/'target'/name;target.parent.mkdir(parents=True,exist_ok=True);target.write_bytes(result)
    rows[name]={'kind':kind,'owner_sha256':sha(owner.read_bytes()) if owner.exists() else None,'ancestor_sha256':sha(original.stdout) if original.returncode==0 else None,'Meta_sha256':sha(meta),'candidate_sha256':sha(result),'merge_exit':rc,'merge_conflicts':rc!=0}
out={'at':datetime.now(timezone.utc).isoformat(),'status':'PLANNED_DEPENDENCY_OVERLAY_UNQUALIFIED_CACHE_ONLY_NOT_A_GIT_MERGE','P5_base':b['owner']['HEAD'],'Meta_frozen':'e557f36fce496a8794a92ed7bc369de6d5edb917','public_ancestor':ancestor,'paths':rows,'conflicts':conflicts,'physical_source_or_index_writes':False,'acceptance':False,'limit':'Only exact declared Meta10 public files. Raw/ancestor/P5/Meta bytes preserved. A successful textual merge is not dependency qualification. Any conflict stays raw pending bounded manual disposition. CurrentP5 source9/R17/health/constructor/collector must be preserved explicitly; no whole-file Meta replacement.'}
(P/'dependency/OVERLAY_PREPARATION.json').write_text(json.dumps(out,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
print(json.dumps({'ancestor':ancestor,'conflicts':conflicts,'paths':{p:r['merge_exit'] for p,r in rows.items()}},ensure_ascii=False,indent=2))
