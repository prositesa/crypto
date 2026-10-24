from pathlib import Path
import hashlib
import json
import subprocess
import sys
r=Path('C:/Users/NSDAA/CRYPTO');t=r/'.claude/worktrees/codex-phase4-integration';out=r/'.cache/continuation-20261024/phase4-guard-dependency'
sha=lambda b:hashlib.sha256(b).hexdigest()
subprocess.run([sys.executable,'-I',str(r/'.cache/continuation-20261024/refresh_guard_test_manifest.py')],check=True)
claim=json.loads((out/'claim-before-code.json').read_bytes());paths=claim['scope']
def git(*args):return subprocess.check_output(['git','-c','core.fsmonitor=false',*args],cwd=t,text=True,encoding='utf-8').strip()
assert git('branch','--show-current')=='codex/phase4-integration' and not git('diff','--cached','--name-only')
changed=set(git('diff','--name-only').splitlines())|set(git('ls-files','--others','--exclude-standard').splitlines())
assert changed==set(paths),('Unowned source changes',sorted(changed-set(paths)))
original=json.loads((r/'.cache/si-impl/SI1/candidate/adoption.json').read_bytes())
for name,pin in original['files'].items():
    if name.startswith('src/trader_safebox/guard/'):
        assert sha((t/name).read_bytes())==pin['sha256']
assert sha((t/'tests/safebox/frozen/test_guard_properties.py').read_bytes())=='75f67054557647ea64bc02f8f0538d6db7838066b0072f8fdb958bf74ba50dd9'
p=t/'docs/HANDOFF.md';text=p.read_text(encoding='utf-8');marker=next(x for x in text.splitlines() if x.startswith('## Now ('))+'\n'
block='''
- 2026-10-24, Codex01a16a93 / win-naji: ORIGINAL GUARD REVIEWDRAFT +32REGRESSIONS PRESERVED.
  Original9SI1purekernel bytepins remain EXACT; no producerfix applied. Adopted15new source/
  data/test files incl realSI2Kraken,20existingmanifest/4locks unchanged, frozen75f67054exact.
  Added currentshippedfeeconfigpin and32ordinary regressioncases for9reviewed findings:
  conditionalAMENDclassification/routing, applicableKrakenIMtier, exactaccepted40digitprice/
  quantity/U/trim/protection rounding. All121originalordinarytest/classASTs preserved.
  This publishedPR9DRAFT is expectedtofail those newlywritten regressions; nativeRED NOTYET
  OBSERVED atcommit. Sourceaudit43b39c9e, original/currentef3eba09, alltestsfirstc974740e;
  complete4file cachefix73ab0910/e0324793 NOTapplied before nativeRED. No currentSI1/Phase4
  acceptance, no futureSAFEBOX vendorapproval/mainmerge/router/LIVE. NEXT freezeexactcommit
  andrun ONEnewregressioncohort, thenindependentpatchreview/minimalrepair/affectedGREEN.
'''
assert 'ORIGINAL GUARD REVIEWDRAFT +32REGRESSIONS PRESERVED' not in text
p.write_text(text.replace(marker,marker+block,1),encoding='utf-8',newline='\n')
message=out/'original-regression-draft-message.txt';message.write_text('test: preserve original guard review draft and expose conditional and precision regressions\n',encoding='utf-8')
subprocess.run(['git','-c','core.fsmonitor=false','add','--',*paths,'docs/HANDOFF.md'],cwd=t,check=True)
assert set(git('diff','--cached','--name-only').splitlines())==set(paths)|{'docs/HANDOFF.md'}
subprocess.run(['git','-c','core.fsmonitor=false','commit','-F',str(message)],cwd=t,check=True)
subprocess.run(['git','-c','core.fsmonitor=false','push','origin','codex/phase4-integration'],cwd=t,check=True)
head=git('rev-parse','HEAD');assert not git('status','--porcelain=v1')
record={'status':'PUBLISHED_DRAFT_EXPECTED_NEW_REGRESSIONS_RED_NOT_YET_EXECUTED','head':head,'source_files_added':15,'original9kernel_unchanged':True,'newregressioncases':32,'phase_acceptance':False}
(out/'original-regression-draft-commit.json').write_text(json.dumps(record,indent=2)+'\n',encoding='utf-8')
print(json.dumps(record),flush=True)
