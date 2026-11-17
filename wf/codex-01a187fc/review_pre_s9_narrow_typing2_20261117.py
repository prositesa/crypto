from pathlib import Path
from datetime import datetime,timezone
import hashlib,json,os,subprocess
R=Path('C:/Users/NSDAA/CRYPTO');W=R/'.claude/worktrees/wf_716d3a0b-6d1-1';TA=R/'.cache/claude-85437152/p5-primary-receiver/root-takeover-20261113';H=lambda b:hashlib.sha256(b).hexdigest();xp=lambda p:Path(str(p)if str(p).startswith('\\\\?\\')else'\\\\?\\'+str(p));env=dict(os.environ,GIT_OPTIONAL_LOCKS='0')
rows=[v.split(b'\t',1)for v in subprocess.check_output(['git','-c','core.fsmonitor=false','ls-files','-s','-z'],cwd=W,env=env).split(b'\0')if v];assert len(rows)==2596 and[n.decode('utf-8')for f,n in rows if f.split()[1]==b'007735c8c2f6a76bc7e5788597dbf8b32228b47f']==['deploy/router/bootstrap.toml']
j=json.loads((R/'.cache/p5-birth8-factory20-type3-preparation/INPUT_JOIN_FINAL.json').read_bytes());Q=xp(j['birth_packet_path']).parent.parent.parent.parent/'original-pre-s9-recovery-source3-r21-v1';D=Q/'typing-r3-v1'
def checked(p,h):
    b=xp(p).read_bytes();assert H(b)==h,str(p);return b
f=json.loads(checked(D/'SOURCE_FREEZE.json','f5bdea60ecc64b2dc64625388662ad589304cbb278d9b5c0cd5ea29918ec85ca'));prior=json.loads(checked(Q/'freeze-r2/SOURCE_FREEZE_FINAL.json','8495e8e9df7409f3ecd3812d8620790d41ef040744ae7de76b33ce07cfc0c315'));byname={v['logical_path']:v for v in prior['files']};out=[]
for row in f['files']:
    n=row['logical_path'];b=checked(row['path'],row['sha256']);p=byname[n];old=checked(p['path'],p['sha256']);assert H(old)==row['prior_sha256'];rev=b
    if n.endswith('/paper_service.py'):
        segment=b'    Callable[\n        ...,\n        tuple[object, paper_inputs.NativePaperInputState, Callable[[object | None], None]],\n    ],\n';assert rev.count(segment)==2;rev=rev.replace(segment,b'    Callable[..., object],\n')
    elif n.endswith('/test_default_paper_execution.py'):
        segment=b'                    started_owner = service._execution\n                    assert started_owner is not None\n                    owner = started_owner\n';assert rev.count(segment)==1;rev=rev.replace(segment,b'                    owner = service._execution\n                    assert owner is not None\n',1)
    assert rev==old;out.append({'path':n,'sha256':H(b),'exact_whole_RAW_inverse_to_independently_reviewed_R2':True})
review={'at':datetime.now(timezone.utc).isoformat(),'status':'CLOSED0_NARROW_TYPING_SOURCE_REVIEW_ONLY','reviewer':'RootCodex01a1d35d','source_freeze':'f5bdea60ecc64b2dc64625388662ad589304cbb278d9b5c0cd5ea29918ec85ca','semantic_baseline_C0':'b5979ca14bcd1c267981aeb28d9396f79dfc3b71239b176f8c98e08304524c42','prior_RED4':'635ce952687f530cd006dda8619087ec8cbd75bdadc7e70bada76a901386aa35','rows':out,'scope':'Only two existing Callable return-annotations made precise; sameactual testowner in freshlocal withsame Noneassert and oracle order. Source functionbodies/Execution originalCode/schema/grants/deadlines/constructors unchanged; doNOTclaim annotations or Codeobjectidentity unchanged. All50casepayloads held. No runtimecast ornewcallback/helper invocation.','types2':'UNRUN','runtime':'UNRUN','phase5':'OPEN'}
dest=TA/'pre-s9-typing2-root-review-20261117-v1';dest.mkdir(exist_ok=False)
with(dest/'SOURCE_REVIEW.json').open('xb')as file:file.write(json.dumps(review,ensure_ascii=False,sort_keys=True,indent=2).encode('utf-8'))
print(json.dumps({'path':str(dest/'SOURCE_REVIEW.json'),'sha256':H((dest/'SOURCE_REVIEW.json').read_bytes()),'status':review['status']}),flush=True)
