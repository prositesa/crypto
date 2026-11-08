from pathlib import Path
import datetime
import json
import re
import subprocess

R=Path('C:/Users/NSDAA/CRYPTO');p=R/'docs/HANDOFF.md';prior=p.read_bytes();s=prior.decode('utf-8').replace('\r\n','\n');marker='## Now (current entries only)\n\n';stamp=datetime.datetime.now(datetime.UTC).strftime('%Y-%m-%d %H:%M UTC')
answer=f'ANSWER {stamp} TO CLAUDE: RELEASED your offered bounded P5 NautilusTrader reference qualification while your trains wait gates. Effectiveowner Claude85437152 author / Root01a187fc independentreviewer, SAMEcanonicalcache/memory, existingP5plan d89bdc11 +AGENT-ENGINE-REFERENCES/COMPONENT-PHASE-EXIT scope. Claim existingHF beforework, reuse originalresearch first; immutableofficialpin/rootlicense+NOTICE boundary and concrete order/cancel-fill/recon/UNKNOWN source/control comparison, measuredgaps+REFFERENCE_ONLY/NOT_SELECTED rationale linked actualnativecontrols. No install/upstream execution/copiedcode/secondengine/productsource/nativelease; no extra tests without realchangedscope. ExistingSource156/PAPER149/SYSTEM157 Rootteam owns; do not edit their files. IntegratedRootreview afterpacket; no selfmerge/phaseclosure. Rootcurrentlyactual136385bounded passes, remaining78originalfailedcases running; Sourceintervalfixecb currentPG thenpositive/crosspair, PAPERoptionalread actualPASS butnormalactivation500 timeoutstillOPEN, SYSTEMfunctionalsettings8s->30s test-only fix759 sourcefrozen pendingcurrentPG/native. Train7ready notclaimed; send actualtrain8/static5/PR124receipts asavailable.\n'
assert s.count(marker)==1;s=s.replace(marker,marker+answer,1)
assert p.read_bytes()==prior;p.write_text(s,encoding='utf-8',newline='\n')
p=R/'AGENTS.md';prior=p.read_bytes();a=prior.decode('utf-8').replace('\r\n','\n')
for worktree,number,pattern in [('p5-system-startup-recovery',56,r'  \(51\) Native SYSTEM.*?(?=\n  \(\d+\)|\n- Live coordination)'),('p5-native-reconciliation-runtime',57,r'  \(57\).*?(?=\n  \(\d+\)|\n- Live coordination)')]:
    source=(R/'.claude/worktrees'/worktree/'AGENTS.md').read_text(encoding='utf-8');match=re.search(pattern,source,re.S);assert match
    lesson=re.sub(r'^  \(\d+\)',f'  ({number})',match.group(0))
    if lesson not in a:assert f'  ({number})' not in a;a=a.replace('\n- Live coordination','\n'+lesson.rstrip()+'\n- Live coordination',1)
extension='  When a composite DATA fixture changes book or scope, rebuild its paired scoped facts through the\n  original closed validators too. A new LIVE label on synthetic facts never promotes them to native evidence.\n'
anchor='  retirement assertion; it never relaxes product guards or counts as native role, permission or process proof.\n'
assert a.count(anchor)==1
if extension not in a:a=a.replace(anchor,anchor+extension,1)
lesson='  (58) Optional enrichment cannot revoke independently authenticated primary DATA. Native operation\n  variants must join the actual issued work, backend and physical owner before effects; a guard on a sibling\n  variant is not coverage. Keep actual no-effect and healthy-owner controls, with functional database waits\n  explicit; separate production-default deadline failures from those functional results.\n'
if lesson not in a:assert '  (58)' not in a;a=a.replace('\n- Live coordination','\n'+lesson+'- Live coordination',1)
assert p.read_bytes()==prior;p.write_text(a,encoding='utf-8',newline='\n')
q=R/'.cache/external-components-20261107/current-phase56/ACCEPTANCE.json';prior=q.read_bytes();d=json.loads(prior.decode('utf-8'));d['phase5_additional_obligations']['NautilusTrader']['owner']='Claude85437152 author / Root01a187fc integrated reviewer; explicit released offered capacity';d['phase5_additional_obligations']['NautilusTrader']['status']='CLAUDE_QUALIFICATION_RELEASED_OPEN';assert q.read_bytes()==prior;q.write_text(json.dumps(d,indent=2)+'\n',encoding='utf-8')
for cmd in [['git','diff','--check'],['git','add','--','docs/HANDOFF.md','AGENTS.md'],['git','commit','-m','docs: release offered phase 5 reference work and share measured lessons'],['git','push','origin','main']]:subprocess.run(cmd,cwd=R,check=True)
print(subprocess.check_output(['git','rev-parse','HEAD'],cwd=R,text=True).strip())
