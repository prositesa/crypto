from pathlib import Path
import hashlib
import json
import subprocess

ROOT=Path('C:/Users/NSDAA/CRYPTO');WORK=Path('C:/Users/NSDAA/.codex/worktrees/p5-audit-close/CRYPTO');HERE=Path(__file__).resolve().parent/'e17-audit-finalization';GH='C:/Program Files/GitHub CLI/gh.exe';HEAD='a96422579b145bcd13329975f3ec7eb83adef229';BASE='c2c780ec98ba700bc314cfdd9a39cdbbcbe3c266'
def gh(*a):return subprocess.check_output([GH,*a],cwd=WORK,encoding='utf-8').strip()
def git(*a):return subprocess.check_output(['git',*a],cwd=WORK,encoding='utf-8').strip()
proof=json.loads((HERE/'post-main-source-proof.json').read_text(encoding='utf-8'));assert proof['candidate_head']==HEAD and proof['changed_from_tested']==['docs/HANDOFF.md'] and proof['package_grant_config_rules_spec_doc_inputs_exact']
assert hashlib.sha256((HERE.parent/'e17-audit-final-review-v1/post-main-input-qualification.json').read_bytes()).hexdigest()=='9ef7352217bbd73ebfd8db72550a28b9129e9f97cc5cd3829d92daa719bb5373'
info=json.loads(gh('pr','view','76','--repo','prositesa/crypto','--json','headRefOid,baseRefOid,state,isDraft,mergeStateStatus'));assert info==dict(baseRefOid=BASE,headRefOid=HEAD,isDraft=False,mergeStateStatus='CLEAN',state='OPEN'),info
assert git('rev-parse','HEAD')==HEAD and git('rev-parse','HEAD^{tree}')==proof['candidate_tree'] and not git('status','--porcelain')
request=HERE/'enable-repo-auto-merge.json';request.write_text(json.dumps({'allow_auto_merge':True})+'\n',encoding='utf-8')
setting=subprocess.run([GH,'api','--method','PATCH','repos/prositesa/crypto','--input',str(request)],cwd=WORK,stdout=subprocess.PIPE,stderr=subprocess.STDOUT,encoding='utf-8');(HERE/'repo-auto-merge-setting.log').write_text(setting.stdout,encoding='utf-8')
setting_ok=setting.returncode==0 and json.loads(setting.stdout)['allow_auto_merge'] is True
body=HERE/'PR76-body.md';body.write_text('''Core admin authority changes can now append a durable, verified core.db audit before an effect and replay accepted control records. Kernel UID actors use the token form accepted by AuthorityState; a non-core database owner is refused before a write.

Validation: full Linux x86 gate on445d116a: 46,085 passed in each A/B leg, the existing router-only SI5 latency skip once per leg, tools and32 import contracts green. Native router controls:116 passed via the official trader-test UID1000 runner with exact source pack and cleanup. Independent audit review is closed with zero findings. After merging current main, every file/mode except docs/HANDOFF.md remains identical to the tested445d source; candidate a96422579b.

This delivery closes the audit-port component. Production admin composition and the remaining E17/Phase5 acceptance continue on their claimed work branches.
''',encoding='utf-8')
subprocess.run([GH,'pr','edit','76','--repo','prositesa/crypto','--title','P5 E17: persist Core admin control audit and compatible UID actors','--body-file',str(body)],cwd=WORK,check=True)
args=[GH,'pr','merge','76','--repo','prositesa/crypto','--merge','--match-head-commit',HEAD]
attempt=subprocess.run([*args,'--auto'] if setting_ok else args,cwd=WORK,stdout=subprocess.PIPE,stderr=subprocess.STDOUT,encoding='utf-8');(HERE/'merge-first.log').write_text(attempt.stdout,encoding='utf-8')
actual=json.loads(gh('pr','view','76','--repo','prositesa/crypto','--json','state,headRefOid,baseRefOid,mergeCommit,url,autoMergeRequest'))
if actual['state']=='OPEN' and attempt.returncode:
    assert actual['headRefOid']==HEAD and actual['baseRefOid']==BASE
    fallback=subprocess.run(args,cwd=WORK,stdout=subprocess.PIPE,stderr=subprocess.STDOUT,encoding='utf-8');(HERE/'merge-direct-fallback.log').write_text(fallback.stdout,encoding='utf-8')
    actual=json.loads(gh('pr','view','76','--repo','prositesa/crypto','--json','state,headRefOid,baseRefOid,mergeCommit,url,autoMergeRequest'))
(HERE/'actual-GitHub-merge-state.json').write_text(json.dumps(actual,indent=2)+'\n',encoding='utf-8')
assert actual['state']=='MERGED' and actual['headRefOid']==HEAD and actual['mergeCommit']['oid'],actual
subprocess.run(['git','fetch','origin','main'],cwd=WORK,check=True);merged=actual['mergeCommit']['oid'];assert git('rev-parse','origin/main')==merged
assert git('rev-parse',merged+'^{tree}')==proof['candidate_tree']
parents=git('show','-s','--format=%P',merged).split();assert parents==[BASE,HEAD],parents
receipt=dict(format='p5.audit-only-verified-GitHub-merge.v1',PR=76,url=actual['url'],expected_head=HEAD,merge_commit=merged,parents=parents,merged_tree=proof['candidate_tree'],tested_source='445d116aba9958bb47908fb7e0024458a85eae21',all_non_HANDOFF_inputs_exact=True,full_gate_and_ARM_and_independent_review_qualified=True,repository_auto_merge_enabled=setting_ok,no_branch_deleted=True,phase_closed=False)
(HERE/'VERIFIED-MERGE.json').write_text(json.dumps(receipt,indent=2)+'\n',encoding='utf-8');print(json.dumps(receipt),flush=True)
