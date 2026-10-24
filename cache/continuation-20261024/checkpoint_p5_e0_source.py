from pathlib import Path
import hashlib
import json
import subprocess

root=Path('C:/Users/NSDAA/CRYPTO')
tree=root/'.claude/worktrees/codex-p5-e0-guardrails'
base=root/'.cache/continuation-20261024'
final=base/'phase5-continuation/E0/final/final-verification.json'
assert hashlib.sha256(final.read_bytes()).hexdigest()=='c1e86b4f2ec5e31099a72e162d153b945b4bbe827f6b323f53022f1880b1b189'
verification=json.loads(final.read_text(encoding='utf-8'))
pins=verification['owned_source_pins']
paper=verification['root_owned_paper_doc']
pins={**pins,paper['path']:paper['sha256']}
def git(place,*args):
 return subprocess.check_output(['git','-c','core.fsmonitor=false',*args],cwd=place,text=True,encoding='utf-8').strip()
assert len(pins)==10
assert git(tree,'branch','--show-current')=='codex/p5-e0-guardrails'
assert git(tree,'rev-parse','HEAD')=='cd42ba383a44d92c2d6ab153415fa84df622379e'
assert not git(tree,'diff','--cached','--name-only')
for name,digest in pins.items():assert hashlib.sha256((tree/name).read_bytes()).hexdigest()==digest,name
block='''
- 2026-10-24, Codex01a16a93 ROOT / kr4_review / win-naji: E0 coherent source checkpoint.
  Exact9owned guardrail paths + ROOT PaperVenue docstring C07 frozen; scoped source-matched
  Ruff/format/strictmypy GREEN. Finalreceipt c1e86b4f2ec5e31099a72e162d153b945b4bbe827f6b323f53022f1880b1b189.
  Empty Phase5 grants/packages pinned;5 native import-linter contracts with exact future-source
  patterns and breakingfixtures; scanner/security pin emptycorebuilders/refusedfinancialwrites.
  Exact3inheritedGETrows and4legacy signer ASTidentities retained, not broadexceptions; their
  E7/LX-L6/SI9migration debt explicit. AMD3durablelvaallowed; no oldblanket persistenceban.
  No product/runtimewritecode; historical53Windows NOT nativecredit. New native5modules,
 5actualmutations/restoration and independentfinalpeer PENDING, not E0/fullPhase5acceptance.
  P1/P2 research/tables DONE reused; remainingE1-E19/H1-H5/V genuinely OPEN, stubs notacceptance.
  PR9/source97e P4-CLOSE-V1 actualGREEN:33493PASS/leg, knownledgerexact5fail/3collect/115skip,
  zeroNEWfindings; rawf5a687e0710bd6422819ed6aa5cd0a1f05b0041e04e3a791d2707bf3ea9d0a1c.
  V2 stillrunning75901; thorough37 still94629. P4formalclose/merge awaitactualremainingevidence.
  Phase6 samePR13 b3ab native145 and766corpusnative97 PASS/sourceunchanged; counts are scoped,
  notfullPhase6acceptance. S09 110/111 explicit, nofixturewaiver/fakecapture. B6 component8paths
  handoff_audit RELEASED after verified backgroundsyncround1509 oncanonical976237e2/up16/0conflicts
  andround1477samehead/up8/0conflicts. Manual11310/49687/status92492 EXIT1lockheld are preserved;
  no lockbreak/kill. Existingcore/attestd/IMAGE/B6runtime/PC2-14 missingdeps stay explicit.
  mv14 syncauditcce603230b0fc1bc77d3100f617e6b9675e6f0d4ec28e214ef6436238ae14b07:
 7696missingcache names/1338localblobs retainedinbase+remote; no activecodeorwf/router/memorymissing;
  never--allow-deletions/blanketrestore;7oldP5reports are not duplicates. Freshuploads succeed.
'''
arabic='- 2026-10-24، نجحت بوابة الإغلاق الأولى للرابعة على المصدر97e بلا إخفاق جديد خارج الديون المعروفة؛ الثانية والخصائص المتبقية جارية. الخامسة: حواجزE0 مجمدة للفحص والمراجعة. السادسة:145حالة Linux لتكملةGrok و97لـcorpus ناجحة؛ مشغّلB6 وبقية القبول مفتوحة. لا إعادة للأدلة المكتملة ولا اعتماد نهائي للمراحل بعد.'
heads={}
for place,branch in [(tree,'codex/p5-e0-guardrails'),(root,'claude/project-status-remaining-dd262f')]:
 assert git(place,'branch','--show-current')==branch
 assert not git(place,'diff','--cached','--name-only')
 assert 'docs/HANDOFF.md' not in git(place,'diff','--name-only').splitlines()
 p=place/'docs/HANDOFF.md'
 before=p.read_text(encoding='utf-8')
 assert 'E0 coherent source checkpoint.' not in before
 marker=next(x for x in before.splitlines() if x.startswith('## Now ('))+'\n'
 after=before.replace(marker,marker+block,1)
 first=next(x for x in after.splitlines() if x.startswith('- 2026-10-24'))
 after=after.replace(first,arabic,1)
 old=next((x for x in after.splitlines() if x.startswith('| P5 E0 independent guardrail preparation |')),None)
 if old:after=after.replace(old,'| P5 E0 independent guardrail preparation | win-naji; Codex01a16a93 ROOT / kr4_review; codex/p5-e0-guardrails | Exact9guardrail paths+PaperC07 checkpoint staticPASS; native5modules/5mutants/finalpeer pending. P1/P2 retained; no productfinancialwrites/fullPhase5acceptance. |',1)
 assert p.read_text(encoding='utf-8')==before
 p.write_text(after,encoding='utf-8',newline='\n')
 paths=['docs/HANDOFF.md']+([*pins] if place==tree else [])
 subprocess.run(['git','-c','core.fsmonitor=false','add','--',*paths],cwd=place,check=True)
 assert set(git(place,'diff','--cached','--name-only').splitlines())==set(paths)
 subprocess.run(['git','-c','core.fsmonitor=false','commit','-m','test(execution): install phase5 import, scope and financial-write guardrails'],cwd=place,check=True)
 subprocess.run(['git','-c','core.fsmonitor=false','push','origin',branch],cwd=place,check=True)
 heads[branch]=git(place,'rev-parse','HEAD')
out=base/'phase5-continuation/E0/programming-checkpoint.json'
with out.open('x',encoding='utf-8') as f:json.dump({'heads':heads,'files':pins,'native':'PENDING','mutations':'PENDING','phase_acceptance':False},f,indent=2)
print(json.dumps({'heads':heads,'files':len(pins),'native':'PENDING'}),flush=True)
