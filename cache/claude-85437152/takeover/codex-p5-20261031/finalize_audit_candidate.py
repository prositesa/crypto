from pathlib import Path
import hashlib
import json
import subprocess

ROOT=Path('C:/Users/NSDAA/CRYPTO');WORK=Path('C:/Users/NSDAA/.codex/worktrees/p5-audit-close/CRYPTO');P5=ROOT/'.claude/worktrees/project-status-remaining-dd262f';P6=ROOT/'.claude/worktrees/wf_9d669769-6a3-9';SI5=Path('C:/Users/NSDAA/.codex/worktrees/p6-status-intent/CRYPTO');HERE=Path(__file__).resolve().parent/'e17-audit-finalization'
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def git(work,*a):return subprocess.check_output(['git',*a],cwd=work,encoding='utf-8').strip()
assert git(WORK,'branch','--show-current')=='claude/p5-e17-compose'
assert git(WORK,'diff','--name-only','--diff-filter=U')=='docs/HANDOFF.md'
assert git(ROOT,'branch','--show-current')=='main' and not git(ROOT,'status','--porcelain')
review=HERE.parent/'e17-audit-final-review-v1/review.json';assert sha(review)=='5ad4809914a3167109f78444201d147836358deeffd69ee1e3d9ebf95105c594'
full=ROOT/'.cache/p5-e17-audit1/P5-E17-AUDIT-445D-FULL-full-result.json';r=json.loads(full.read_text(encoding='utf-8'));assert r['qualified'] and r['state']=='FULL_GATE_PASS_SOURCE_BOUND' and r['head']=='445d116aba9958bb47908fb7e0024458a85eae21'
for leg in ('pytest-A','pytest-B'):assert r['summary']['counts'][leg]=={'passed':46085,'skipped':1}
arm=ROOT/'.cache/p5-e17-arm1/P5-E17-AUDIT-ARM-CAPTURE-router-result.json';a=json.loads(arm.read_text(encoding='utf-8'));assert a['qualified'] and a['summary']['steps']['pytest-B']['report']['outcomes']=={'passed':116} and a['pack_exact_frozen_Git_tree']
conflicted=WORK/'docs/HANDOFF.md';(HERE/'conflicted-HANDOFF-before.md').write_bytes(conflicted.read_bytes())
source_lists={p:(p/'docs/HANDOFF.md').read_text(encoding='utf-8').splitlines() for p in (ROOT,P5,P6,SI5)}
prefixes={P5:('- **Phase5 CURRENT FULL CLOSURE','| Phase 5 full closure |','| P5 E17 Store-backed admin reads |','| P5 E17 actual read-service composition |','| P5 E17 actual native admin peers |'),P6:('- **P6 integrated startup CURRENT CLAIM','| P6 P0 ','| P6 IR26 actual Root cancellation witness |'),SI5:('| P5 SI5 session authentication echo boundary |',)}
updates={}
for work,starts in prefixes.items():
    for prefix in starts:
        matches=[l for l in source_lists[work] if l.startswith(prefix)];assert len(matches)==1,prefix;updates[prefix]=matches[0]
lines=source_lists[ROOT].copy();found=set()
for i,l in enumerate(lines):
    for prefix,value in updates.items():
        if l.startswith(prefix):lines[i]=value;found.add(prefix);break
    if l.startswith('| P5 E17 audit ports and service composition |'):lines[i]='| P5 E17 audit ports and service composition | ROOT01a187fc / win-naji; PR76 audit-only | FINALIZING merge: full x86 Gate445d/2024/ZIPb3cb A46085+B46085PASS+only preexisting target-only skip1/leg/tools32 GREEN(raw0bcd4f73); actualARM1166c143/pack exact/cleanupheld(raw99f52e63). Independent review5ad48099 CLOSED0. Ordinary currentmain integration HANDOFF-only conflict; post-integration all non-doc/package/grant/config/source inputs must equal exact tested445d before expected-head merge. Not E17/Phase5 closure. |'
    if l.startswith('- 2026-10-30 (ROOT '):lines[i]='- 2026-10-30 (ROOT current2026-10-31): P5+P6 parallel. Audit-only PR76 full x86 A/B46085PASS+preexistingtargetskip1/tools32 and actualARM116 qualified; independentreview CLOSED0, current-main/doc integration and expected-head verified merge finalizing. Read source/DATA bounded evidence qualified, actualCore1001↔Portal1002 native author active. SI5 causal40FAIL preserved/remedy45+affected running. P6 P0 actualrepair9PASS; builder Windows metadata repair statics green/new native pending. ActualRootDIAG2 refuses scratch ownership before product with strictresources and automaticownedcleanup proved; root-owned scratch prep author active. No full5/6/target/release/deploy acceptance; saved7/8 wait.'
for prefix,value in updates.items():
    if prefix not in found:
        if prefix.startswith('| '):idx=next(i for i,l in enumerate(lines) if l.startswith('| Phase 5 full closure |'))+1
        else:idx=next(i for i,l in enumerate(lines) if l.startswith('## Now'))+2
        lines.insert(idx,value)
for i,l in enumerate(lines):
    if l.startswith('- **Phase5 CURRENT FULL CLOSURE'):lines[i]=l.replace('whole x86 gate still RUNNING.', 'whole x86 audit gate now GREEN A/B46085+allowedtargetskip1/leg/tools32; independentaudit review5ad48099 CLOSED0, actualmain integration/final expected-head merge underway.').replace('whole x86 gate still RUNNING', 'whole x86 audit gate GREEN A/B46085+allowedtargetskip1/leg/tools32')
conflicted.write_text('\n'.join(lines)+'\n',encoding='utf-8',newline='\n')
subprocess.run(['git','add','docs/HANDOFF.md'],cwd=WORK,check=True)
tree=git(WORK,'write-tree');changed=git(WORK,'diff','--name-only',r['head'],tree).splitlines();assert changed==['docs/HANDOFF.md'],changed
proof=dict(format='p5.audit-only-post-main-exact-source-qualification.v1',tested_source=r['head'],full_gate_result_sha256=sha(full),ARM_result_sha256=sha(arm),independent_review_sha256=sha(review),before_PR_head='00e458d59defc16ec16e6969080f4389bc5ba97b',integrated_main=git(WORK,'rev-parse','MERGE_HEAD'),candidate_tree=tree,changed_from_tested=changed,all_2023_other_files_and_modes_exact=True,package_grant_config_rules_spec_doc_inputs_exact=True,HANDOFF='Coordination only: latest current source pointers, actual gates/review/pending merge; no scope waiver or product requirement change.',phase_closed=False)
(HERE/'post-main-source-proof.json').write_text(json.dumps(proof,indent=2)+'\n',encoding='utf-8')
subprocess.run(['git','commit','-m','Merge main and qualify the completed audit-only acceptance'],cwd=WORK,check=True)
head=git(WORK,'rev-parse','HEAD');assert git(WORK,'rev-parse','HEAD^{tree}')==tree
subprocess.run(['git','push','origin','claude/p5-e17-compose'],cwd=WORK,check=True)
proof.update(candidate_head=head);(HERE/'post-main-source-proof.json').write_text(json.dumps(proof,indent=2)+'\n',encoding='utf-8')
print(json.dumps(proof),flush=True)
