from pathlib import Path
import hashlib
import json
import subprocess

root=Path('C:/Users/NSDAA/CRYPTO');base=root/'.cache/continuation-20261024';tree=root/'.claude/worktrees/codex-p5-e1-vocabulary'
out=base/'phase5-continuation/E1-ports-proposal/root-scope-claim'
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def git(place,*args):return subprocess.check_output(['git','-c','core.fsmonitor=false',*args],cwd=place,text=True,encoding='utf-8').strip()
impact=base/'phase5-continuation/E1-ports-proposal/scope-impact.json';assert sha(impact)=='394c1e8c30e4162bb66f210546edde1cefa84681c2fed8773255636ace6adfad'
assert git(tree,'rev-parse','HEAD')=='6901bbc50a8be3f2e1eb6a4c02d29f3666e19bfd'
assert not git(tree,'diff','--cached','--name-only')
assert not git(root,'status','--porcelain=v1')
paths=['tests/architecture/rules/scope.py','tests/architecture/test_tripwires.py']
preimages={name:sha(tree/name) for name in paths}
out.mkdir()
for name in paths:
 p=out/'preimages'/name;p.parent.mkdir(parents=True,exist_ok=True);p.write_bytes((tree/name).read_bytes())
note='''
- 2026-10-24, Codex01a16a93 ROOT / kr4_review / mv14c_review / win-naji: E1 exactprotocol scope CLAIM.
  Fourmodels/ports frozen58f288a4/independentpeer0737d429 issues[]/staticGREEN, nativeNOTYET.
  Actualexisting scope scanner394c1e8c findsmodels0 andONLY5ports SCOPE-TRADE declarations:
  defines submit_order,cancel_order,amend_order,set_leverage,set_margin_type inL0venue_ports.py.
  E0scope737 explicitlyrequireslaterownedtasks toaddactualfindings. ROOTclaimsONLY
  tests/architecture/rules/scope.py and tests/architecture/test_tripwires.py on SAMEPR15,
  for exact5pureProtocol declarationrows and independentclosedpins/abstractbodycontrols.
  No NET/CRED/PROC/URL/STREAM/calls grant, no endpoint/signing/runtime implementation; every
  VenueWrites body remains a token-first abstractProtocol declaration. ExistingPhase2fiveREAD
  namepin and earlierstage/restrictedidentity guards stayclosed. E0emptytableproof remains
  sourceboundto1b1de34c; E1legitimate5declarations supersedeonlythatstage'sempty expectation,
  notpermitarbitraryfinancialgrant. Seededunknown/calls grant muststillfail exactpinwitness.
  Sourceonlyafterclaimcommit+sync. ROOTmetadata/Git; fourauthorfiles remainfrozen/unmodified.
  ONEcoherentmodels+affectedscope native thennewpinwitness, no132/default/old426replay.
'''
heads={}
for place,branch in [(tree,'codex/p5-e1-vocabulary'),(root,'claude/project-status-remaining-dd262f')]:
 p=place/'docs/HANDOFF.md';before=p.read_text(encoding='utf-8');marker=next(x for x in before.splitlines() if x.startswith('## Now ('))+'\n'
 after=before.replace(marker,marker+note,1);row='| P5 E1 pure-protocol scope metadata | win-naji; Codex01a16a93 ROOT; SAME PR15 | Exact2existingmetadatafiles CLAIMED for actual5L0abstractdeclarations only, independentpin/body controls; source aftersync. No runtime/network/signing permission. |'
 assert '| P5 E1 pure-protocol scope metadata |' not in before
 old=next(x for x in after.splitlines() if x.startswith('| P5 E1 models and ports |'));after=after.replace(old,old+'\n'+row,1)
 assert p.read_text(encoding='utf-8')==before;p.write_text(after,encoding='utf-8',newline='\n')
 subprocess.run(['git','-c','core.fsmonitor=false','add','--','docs/HANDOFF.md'],cwd=place,check=True)
 assert git(place,'diff','--cached','--name-only')=='docs/HANDOFF.md'
 subprocess.run(['git','-c','core.fsmonitor=false','commit','-m','docs: claim exact E1 abstract protocol scope pins'],cwd=place,check=True)
 subprocess.run(['git','-c','core.fsmonitor=false','push','origin',branch],cwd=place,check=True)
 heads[branch]=git(place,'rev-parse','HEAD')
(out/'receipt.json').write_text(json.dumps({'heads':heads,'paths':preimages,'actual_scope_receipt_sha256':sha(impact),'new_scope':'only five named pureProtocol definitions; no calls or runtimegrants','release':'WAIT_SUCCESSFUL_SYNC','phase_acceptance':False},indent=2),encoding='utf-8',newline='\n')
print(json.dumps(heads),flush=True)
