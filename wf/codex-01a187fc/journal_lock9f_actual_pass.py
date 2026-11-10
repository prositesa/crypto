"""Record actual one-case repair, preserving the original failed cohort."""
from pathlib import Path
from datetime import datetime, timezone
import json
import hashlib
import os
import subprocess

R=Path('C:/Users/NSDAA/CRYPTO')
W=R/'.claude/worktrees/p6-test-deploy-manifest'
N=R/'.cache/p6-full-closure/claude-si9-operating-inventory-20261109/route-b/deploy-manifest-v1/link-remedy-v1/lock-fixture-v1'
p=N/'DIAG-P6-LOCK9F346-X86-A/ROOT_ACTUAL_RESULT.json'
assert hashlib.sha256(p.read_bytes()).hexdigest()=='5eb0fcfd6680713dfe63018d7fe3569be6cc4251242bdd65b361cf1f19af19a9'
d=json.loads(p.read_bytes())
assert d['exit']==0 and d['outcomes']=={'passed':1} and d['identity']=='PROVEN_CLEAN_AND_UNCHANGED'
stamp=datetime.now(timezone.utc).strftime('%Y-%m-%d %H:%M UTC')
entry=f'ANSWER {stamp} TO ROOT: PR170 actual failed1-onlylocal on9f346 TERMINAL1PASS/2.7s/CLEAN/all2487RAW+metadataheld/5eb0fcfd. Original00a whole4local1893PASS1FAIL/f2dd retained; repairedonlyonefixture uses realdifferentlivePID/actualliveness/start/originalbytes/refusal/zeroSSHnoSCP, unchangedproductwholeblob/other1893inputs held. Thus1894distinctlocal acrossreceipts, NOTfreshcurrentwholecohort/authoritativegate. Current9f defaultPG0/SAMEUIDe310+productffaaSOURCEclosed/static3GREEN. Root next FIRSTrequiredWHOLEgate tools+completeA/B on exactdoccarrier with explicitonlyHANDOFFdelta/9fpreflight reuse; no code/config/grant/test delta orfocusedpass upgraded. Native/currentrequiredgates/merge/governedtransfer/RootACK/fullphase6OPEN.'
for repo, prefix in [(R,'ANSWER 2026-11-10 18:40 UTC TO ROOT:'),(W,'ANSWER 2026-11-10 18:39 UTC TO ROOT:')]:
    p=repo/'docs/HANDOFF.md'
    text=p.read_text(encoding='utf-8')
    paras=text.split('\n\n')
    matches=[i for i,v in enumerate(paras) if v.startswith(prefix)]
    assert len(matches)==1,(repo,prefix)
    paras[matches[0]]=entry
    text='\n\n'.join(paras)
    rows=text.splitlines()
    found=[i for i,v in enumerate(rows) if v.startswith('| P6 governed SI9 test fixture deploy manifest |')]
    assert len(found)==1
    rows[found[0]]='| P6 governed SI9 test fixture deploy manifest | Rootqualification / UIDsourcefindingCLOSED / win-naji; DRAFTPR170 | Source9f346/e51c/defaultPG0/static3/SAMEe310+ffaaSOURCEclosed. Original00a1893PASS1FAIL/f2dd and failed1-onlyactual1PASS5eb0fcfd held =1894distinctlocal, NOTfreshwhole/authoritative acceptance. Onlyfixturechanged/other1893inputs+productheld. Next FIRSTwholegate tools+completeA/B onexactdoccarrier withonlyHFdelta preflightreuse, native/gates/merge/transport/RootACK/fullphaseOPEN. Ureviewd69c/localassets0/carrieridentityc829; bootstrapIDsUNKNOWN/no remoteeffects/livewatchLOCK_HELD. |'
    p.write_text('\n'.join(rows)+'\n',encoding='utf-8')
env=dict(os.environ,GIT_OPTIONAL_LOCKS='0')
git=['git','-c','core.fsmonitor=false']
for repo, branch in [(W,'codex/p6-test-deploy-manifest'),(R,'main')]:
    subprocess.run(git+['add','docs/HANDOFF.md'],cwd=repo,env=env,check=True)
    subprocess.run(git+['commit','-m','Record actual repaired lock pass and retain prior cohort evidence'],cwd=repo,env=env,check=True)
    subprocess.run(git+['push','origin',branch],cwd=repo,env=env,check=True)
print('DOC_CARRIER',subprocess.check_output(git+['rev-parse','HEAD','HEAD^{tree}'],cwd=W,env=env).decode(),flush=True)
