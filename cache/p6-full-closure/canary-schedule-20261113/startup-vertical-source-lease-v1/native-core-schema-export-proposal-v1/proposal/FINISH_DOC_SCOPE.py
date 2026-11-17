from pathlib import Path
from datetime import datetime,timezone
import json,hashlib,subprocess,os
P=Path('C:/Users/NSDAA/CRYPTO/.cache/p6-full-closure/canary-schedule-20261113/startup-vertical-source-lease-v1/native-core-schema-export-proposal-v1/proposal');D=P/'dependency';name='docs/ARCHITECTURE.md'
def sha(x):return hashlib.sha256(x).hexdigest()
old=(D/'rejected-wide-doc-join'/name).read_bytes();base=(P/'base'/name).read_bytes();scratch=D/'doc-minimum-scratch';minimal=(scratch/name).read_bytes();append=(P/'doc-appends'/name).read_text(encoding='utf-8').encode('utf-8');current=(P/'target'/name).read_bytes();assert current==old+append
patch=D/'META10_DOC_ONLY.patch';env=os.environ.copy();env['GIT_CEILING_DIRECTORIES']=str(scratch.resolve());checks=[]
for flags in (['--reverse','--check'],['--reverse'],[]):
    run=subprocess.run(['git','-c','core.autocrlf=false','apply',*flags,str(patch)],cwd=scratch,env=env,capture_output=True);checks.append({'flags':flags,'exit':run.returncode,'stderr_sha256':sha(run.stderr)});assert run.returncode==0,run.stderr.decode()
    if flags==['--reverse']:assert (scratch/name).read_bytes()==base
assert (scratch/name).read_bytes()==minimal
(D/'target'/name).write_bytes(minimal);(P/'target'/name).write_bytes(minimal+append)
out={'at':datetime.now(timezone.utc).isoformat(),'status':'EXACT_META10_DOC_SCOPE_ONLY_WIDE_CANDIDATE_REJECTED','rejected_sha256':sha(old),'base_sha256':sha(base),'minimal_dependency_sha256':sha(minimal),'exact_original_Meta10_doc_patch_sha256':sha(patch.read_bytes()),'final_target_sha256':sha(minimal+append),'byte_inverse_checks':checks,'reason':'Common-ancestor candidate included unrelated provider prose. It remains preserved and UNQUALIFIED/rejected. Only original Meta10 two-hunk doc change plus original own L10 appendix now remains.','preparation_refusal':'Initial finalizer correctly stopped at append-byte guard: evidence .write_text had CRLF while target append was LF. Original bytes preserved, normalized evidence text compared explicitly; no target writes occurred before that refusal.','physical_source_or_index_edits':False}
(D/'DOC_SCOPE_CORRECTION.json').write_text(json.dumps(out,indent=2)+'\n',encoding='utf-8');print(json.dumps(out,indent=2))
