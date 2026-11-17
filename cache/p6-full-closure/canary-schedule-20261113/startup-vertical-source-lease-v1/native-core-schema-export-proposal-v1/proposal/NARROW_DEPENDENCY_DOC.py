from pathlib import Path
from datetime import datetime,timezone
import subprocess,json,hashlib,os
P=Path('C:/Users/NSDAA/CRYPTO/.cache/p6-full-closure/canary-schedule-20261113/startup-vertical-source-lease-v1/native-core-schema-export-proposal-v1/proposal');W=Path('C:/Users/NSDAA/CRYPTO/.claude/worktrees/p6-market-schema-metadata');D=P/'dependency';name='docs/ARCHITECTURE.md'
def sha(x):return hashlib.sha256(x).hexdigest()
old=(D/'target'/name).read_bytes();rejected=D/'rejected-wide-doc-join'/name;rejected.parent.mkdir(parents=True,exist_ok=True);assert not rejected.exists();rejected.write_bytes(old)
patch=subprocess.run(['git','diff','--binary','2a47b1e3f6f14bf815d37c8a3e3a753f7eb28436^','2a47b1e3f6f14bf815d37c8a3e3a753f7eb28436','--',name],cwd=W,capture_output=True,check=True).stdout
patchpath=D/'META10_DOC_ONLY.patch';patchpath.write_bytes(patch)
scratch=D/'doc-minimum-scratch';target=scratch/name;target.parent.mkdir(parents=True,exist_ok=True);base=(P/'base'/name).read_bytes();target.write_bytes(base)
env=os.environ.copy();env['GIT_CEILING_DIRECTORIES']=str(scratch.resolve())
checks=[]
for flags in (['--check'],[]):
    run=subprocess.run(['git','-c','core.autocrlf=false','apply',*flags,str(patchpath)],cwd=scratch,env=env,capture_output=True);checks.append({'flags':flags,'exit':run.returncode,'stderr_sha256':sha(run.stderr)});assert run.returncode==0,run.stderr.decode()
minimal=target.read_bytes();append=(P/'doc-appends'/name).read_bytes();current=(P/'target'/name).read_bytes();assert current==old+append
(D/'target'/name).write_bytes(minimal);(P/'target'/name).write_bytes(minimal+append)
out={'at':datetime.now(timezone.utc).isoformat(),'status':'WIDE_DOC_CANDIDATE_REJECTED_SCOPE_NARROWED_TO_EXACT_META10_DOC_PATCH','rejected_sha256':sha(old),'base_sha256':sha(base),'minimal_dependency_sha256':sha(minimal),'exact_original_Meta10_doc_patch_sha256':sha(patch),'final_target_sha256':sha(minimal+append),'checks':checks,'reason':'Common-ancestor textual doc merge imported unrelated later-provider prose. It is retained as UNQUALIFIED/rejected; only original Meta10 commit S1 paragraph and market-ledger row are now overlaid on currentP5 base. Own L10 appendix remains exact. No physical source/docs/index edit or speculative provider scope.'}
(D/'DOC_SCOPE_CORRECTION.json').write_text(json.dumps(out,indent=2)+'\n',encoding='utf-8');print(json.dumps(out,indent=2))
