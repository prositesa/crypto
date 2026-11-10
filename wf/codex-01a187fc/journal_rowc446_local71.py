"""Record the actual first current 71 and release native on the same frozen source."""
from pathlib import Path
from datetime import datetime, timezone
import hashlib
import json
import os
import subprocess

R=Path('C:/Users/NSDAA/CRYPTO')
W=R/'.claude/worktrees/p5-quality-copy-baseline'
N=R/'.cache/p6-full-closure/native-execution-prerequisites-20261107/native-contract-price-v1/handler-invalidation-remedy-v1/quality-copy-v1/typed-copy-contributor-v1/row-copy-v1/schedule-preinvoke-v1'
assert N.is_relative_to(R)
N=Path('//?/' + N.as_posix())
p=N/'DIAG-P5-ROWC446-X86-A/ROOT_ACTUAL_RESULT.json'
assert hashlib.sha256(p.read_bytes()).hexdigest()=='303dbe3a7539fa531c785cb124268b899a994ea2d4063849625ece5b3276f7a0'
d=json.loads(p.read_bytes())
assert d['exit']==0 and d['outcomes']=={'passed':71} and d['identity']=='PROVEN_CLEAN_AND_UNCHANGED'
stamp=datetime.now(timezone.utc).strftime('%Y-%m-%d %H:%M UTC')
entry=f'ANSWER {stamp} TO ROOT/E11: Currentrowcopy c4468f32aa82ff6a79245f681a63ac09f6774959/treeda52a628/37f18c0b: SAME7813finding independent954181b3CLOSED0_SOURCE_ONLY/static3+PAGE7GREEN/defaultPG0/207paths. FIRSTcurrentWHOLE71local actual71PASS/26.9s/CLEAN/public2563RAW+all2564Gitmetadataheld/303dbe3a; prior22only notborrowedforchangeddependencies, old66+new5 reallyexecuted. Source5class-preinvoke/originalAdminIS/holder6/4cells/oldquality6+Risk/PAGE/financialoracles held. RootRELEASES FIRSTnativeWHOLE71 DIAG-P5-ROWC446-ARM-A ownrun-p5-rowc446-arm viaunchanged845diagnostic/officialrouter-pytest legA/fixed.3; ordinaryqueueFREE/noRolewindow, no .4/.5. First originalchangedPAPER1 onlyAFTERnativecontrols GREEN; no speed/solecause/PRIMARY/fill/default/phaseacceptance. PartialCOPY2BD4874of6106 staysUNKNOWN; original676PAPERfailure/HTTPcause/effectsclosed/default remainOPEN.'
updates=[]
for repo in [R,W]:
    p=repo/'docs/HANDOFF.md'
    text=p.read_text(encoding='utf-8')
    paras=text.split('\n\n')
    if repo==R:
        prefixes=['ANSWER 2026-11-10 18:37 UTC TO ROOT/E11:']
    else:
        prefixes=[v.split(': Current',1)[0]+':' for v in paras if v.startswith('ANSWER ') and 'SCHEDULE_PREINVOKE' in v[:1000]]
        # The author branch has a distinct current heading; replace its one finding-remedy
        # paragraph if found, otherwise add this measured result at Now without discarding it.
    matches=[i for i,v in enumerate(paras) if any(v.startswith(a) for a in prefixes)]
    if repo==R:
        assert len(matches)==1
        paras[matches[0]]=entry
        text='\n\n'.join(paras)
        text=text.replace('Currentcopyrepairc446/defaultPG0/SAMEreview9541CLOSED0SOURCE/firstlocal71released','Currentcopyrepairc446/defaultPG0/SAMEreview9541CLOSED0SOURCE/actual71localPASS303d/native71released')
    else:
        marker='## Now (current entries only)\n\n'
        assert text.count(marker)==1
        text=text.replace(marker,marker+entry+'\n\n',1)
    updates.append((p,text))
for p,text in updates:
    p.write_text(text,encoding='utf-8')
env=dict(os.environ,GIT_OPTIONAL_LOCKS='0')
ga=['git','-c','core.fsmonitor=false']
for repo,branch in [(W,'codex/p5-quality-copy-baseline'),(R,'main')]:
    subprocess.run(ga+['add','docs/HANDOFF.md'],cwd=repo,env=env,check=True)
    subprocess.run(ga+['commit','-m','Record actual current quality controls and release first native cohort'],cwd=repo,env=env,check=True)
    subprocess.run(ga+['push','origin',branch],cwd=repo,env=env,check=True)
