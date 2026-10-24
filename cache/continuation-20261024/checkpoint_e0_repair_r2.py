from pathlib import Path
import hashlib
import json
import subprocess

root=Path('C:/Users/NSDAA/CRYPTO')
tree=root/'.claude/worktrees/codex-p5-e0-guardrails'
base=root/'.cache/continuation-20261024'
evidence=base/'phase5-continuation/E0/repair-v2'
def read_pinned(name,digest):
 p=evidence/name
 assert hashlib.sha256(p.read_bytes()).hexdigest()==digest,name
 return json.loads(p.read_text(encoding='utf-8'))
receipt=read_pinned('final-source-review-r2.json','e5d29a3d4687f62016f8a226841e48dfad7da069e885f55fbc431dc009443db6')
peer=read_pinned('mv14-source-review-r2.json','98d1ff4bf971360d5c070e19e6ad6c210450beaf3efdbfe9bdd1be418c74c984')
def git(place,*args):
 return subprocess.check_output(['git','-c','core.fsmonitor=false',*args],cwd=place,text=True,encoding='utf-8').strip()
assert git(tree,'branch','--show-current')=='codex/p5-e0-guardrails'
assert git(tree,'rev-parse','HEAD')=='6eb29d90f63c916d165a7f562761f68c789811b3'
assert git(root,'branch','--show-current')=='claude/project-status-remaining-dd262f'
assert not git(root,'status','--porcelain=v1')
assert not git(tree,'diff','--cached','--name-only')
for name,digest in receipt['source_pins'].items():
 assert hashlib.sha256((tree/name).read_bytes()).hexdigest()==digest,name
paths=receipt['changed_paths_vs048']
assert len(paths)==5
assert set(git(tree,'diff','--name-only').splitlines())==set(paths)
assert hashlib.sha256((tree/'src/trader/adapters/paper/__init__.py').read_bytes()).hexdigest()=='7e3291ad3b1fe402491b378462f5618dc2a49b2b033dfb62a9c26e35c98b496e'
block='''
- 2026-10-24, Codex01a16a93 ROOT / kr4_review / mv14c_review / win-naji: E0 repair-r2 checkpoint.
  Native048 baseline321PASS/7callAssertionFAIL/0error/skip retained; all7 original oracles ASTexact.
  Root cause Grimp** one-or-more fixed via six exact future-source optional literals delegated
  to original ForbiddenContract when present; all22oldcontracts/27forbiddenlists/indirect flags
  preserved. TRADEFACE exact currentparent roots incl preflight/marketcheck cover __init__;
  absent futurecontrol parent stays independentfrontier failclosed, no placeholders/exemption.
  Fixture PYTHONPATH fixture/src then PROJECT_ROOT solely pinnedplugin; all8producer roots and
  nativegraph/sourceorigin controls required. Repair5paths staticGREEN; sourcepinreceipt
  e5d29a3d4687f62016f8a226841e48dfad7da069e885f55fbc431dc009443db6,
  independentfinaldelta peer98d1ff4bf971360d5c070e19e6ad6c210450beaf3efdbfe9bdd1be418c74c984.
  New scoped native selectiona27b5651 and five actualmutationsbd8735c0 pending; no replay321.
  No E0/Phase5 acceptance. E1 threepath IDs claim sync68298 EXIT0 atc2dce576; source RELEASED.
  Phase6 B6component sourcea81ed4de actual70LinuxPASS/0fail/skip/deselect; all1254sourcepins
  unchanged, nativeverification710279edf1cdcbaccf9936cc52540c444f8e34cc5eb36005c740fcebd0aa525c.
  PriorGrok145 and corpus97 remain reused; no145/97 replay. B6fullruntime/S09/attestd/IMAGE stillOPEN.
  P4 firstgateGREEN retained; second75901/property94629 stillrunning, not formalclose/merge yet.
  User quicklist H4original47/R9three/residual234/R14three/H3/KR6foundation already boundedDONE;
  mapping5f897dac7c5a3bd4e8612406c2f7376a6c16c13e17b32f02b4311cde43ae3376 prevents repeats.
'''
heads={}
for place,branch in [(tree,'codex/p5-e0-guardrails'),(root,'claude/project-status-remaining-dd262f')]:
 p=place/'docs/HANDOFF.md';before=p.read_text(encoding='utf-8')
 assert 'E0 repair-r2 checkpoint.' not in before
 marker=next(x for x in before.splitlines() if x.startswith('## Now ('))+'\n'
 after=before.replace(marker,marker+block,1)
 old=next(x for x in after.splitlines() if x.startswith('| P5 E0 independent guardrail preparation |'))
 row='| P5 E0 independent guardrail preparation | win-naji; Codex01a16a93 ROOT / kr4_review; PR14 | Repair-r2 fivepaths staticGREEN and independentpeer closed; original321PASS/7FAIL retained. Scoped repair native/five realmutants pending, no E0/Phase5 acceptance. |'
 after=after.replace(old,row,1)
 if place==root:
  first=next(x for x in after.splitlines() if x.startswith('- 2026-10-24'))
  after=after.replace(first,'- 2026-10-24، أُغلق تصحيح E0 ومراجعته في المصدر؛ فحص Linux المحدد والطفرات الخمس تالية. الخامسة IDs جارية، والسادسة أضافت70نجاحًا فعليًا لمكوّنB6 فوق145و97المحفوظة. فحص الرابعة الثاني والخصائص جاريان؛ لا إعادة للقائمة السريعة المغلقة ولا اعتماد نهائي بعد.',1)
 assert p.read_text(encoding='utf-8')==before
 p.write_text(after,encoding='utf-8',newline='\n')
 staged=['docs/HANDOFF.md']+(paths if place==tree else [])
 subprocess.run(['git','-c','core.fsmonitor=false','add','--',*staged],cwd=place,check=True)
 assert set(git(place,'diff','--cached','--name-only').splitlines())==set(staged)
 subprocess.run(['git','-c','core.fsmonitor=false','commit','-m','test(execution): guard exact future modules and package initializers'],cwd=place,check=True)
 subprocess.run(['git','-c','core.fsmonitor=false','push','origin',branch],cwd=place,check=True)
 heads[branch]=git(place,'rev-parse','HEAD')
with (evidence/'programming-checkpoint-r2.json').open('x',encoding='utf-8') as f:
 json.dump({'heads':heads,'source_pins':receipt['source_pins'],'source_review':'98d1ff4bf971360d5c070e19e6ad6c210450beaf3efdbfe9bdd1be418c74c984','native':'PENDING','mutants_executed':0,'phase_acceptance':False},f,indent=2)
print(json.dumps(heads),flush=True)
