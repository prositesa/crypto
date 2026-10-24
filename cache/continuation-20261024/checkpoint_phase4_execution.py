from pathlib import Path
import hashlib
import json
import subprocess
root=Path('C:/Users/NSDAA/CRYPTO')
cache=root/'.cache/continuation-20261024'
h4=cache/'h4-execution'
sha=lambda b:hashlib.sha256(b).hexdigest()
assert sha((h4/'acceptance/first359.json').read_bytes())=='c603dfca9f5a9767cc1c5fdc5066ff72271b0b9ba92b99e032ee5b91c513cf01'
v5=json.loads((h4/'launchers/R11-V5-170-CEF-process.json').read_bytes())
assert v5['pid']==50500
block='''
- 2026-10-24, Codex01a16a93 / win-naji: ALL468 R11 ORIGINAL SOURCE DECISIONS FROZEN; EXECUTION CONTINUES.
  Disjoint v5a100=89READY/11held (67bbdb2e/db07a8db), v5b101=91READY/10held
  (5bb83499/e1689e94). Together with prior overlays:402 source-eligible+2acceptedC3+64held,
  plus41historical metadata. These are source categories, not native kill counts.
  Root manually qualifies ONLY three already-recorded C2 detachment regressions by exact
  valid original fixture/target/named call/InvalidCommit and chained ReservationInputError
  contracts, independent rawc399c1ac. No rerun/test rewrite/driver exception-rule widening.
  RawINFRA and actual_assertion=false preserved; equality operand raises, not a completed
  assertion. Root approvalfa086bcc; first359c603dfca=356strict+3bounded semantic call kills.
  Recovered original338/339 named portfolio oracles from actual old failure logs and exact
  unchanged test module8548d6d3; two metadata proposals now terminal R11-HOLDS-READY EXIT0,
  2causal candidates+restored green checks, independent actual-cause review pending.
  Third340 mapping resolved but remains semantic hold.64static holds reduce to62 after two
  mapping approvals; these three C2 runtime qualifications are separate, not subtracted twice.
  Cache-only scratch driver fixed with EXACT ONE mkdir line, all classifier/resource/origin/
  restore policy unchanged. Native harmless comment validation EXIT0:38pristine+38harmless+
  38restored PASS, SURVIVED1expected,0H4credit; independent17336ae7 CLOSED.
  R0-R8-169 old run TERMINAL baselineINFRA:33GREEN groups/306case executions,1failed38node
  group(22PASS+16tmp_path setup errors),105not-started;0mutants. R11-165 is also TERMINAL
  baselineINFRA:107GREEN/472case executions,1failed2nodegroup(1PASS+1tmp_path setup error),
  19not-started;0mutants. Private/source fully restored. R11 wrapper host exit UNKNOWN,
  host-result absent; never invent it. Peer65ea69eb +root baseline-only attestation5f0563ef
  pin exact restored source/native evidence; only reuse valid GREEN groups, no whole-runGREEN.
  handoff_audit authors bounded v3 baseline reuse for33+107 GREEN groups; independent review
  and causal validation before release. Old failed raw evidence remains untouched.
  New R11-V5-170-CEF PID50500/exec87510 launched from frozen8da0e25c after assembly peer4517667f:
  180READY originals ->170payload trials/10aliases,166new relative to global planned pack
  universe+4additional original named witnesses for same faults. Only one of those4 has an
  actual prior R9 kill; other3 older-pack witnesses remain unexecuted and pending. No duplicate
  credit or completed witness replay. Read terminal receipt before any relaunch.
  NEXT finish ongoing new170, reuse repaired baselines to execute unexecuted169/165, close
  actual cause reviews and remaining explicit semantic/mapping/composite obligations; then
  H4gate and finalVtwice/ARM/thorough/scope/exit handoffs. Phase4 NOT COMPLETE. P5 preserved/deferred.
'''
message=cache/'phase4-execution-checkpoint-message.txt'
message.write_text('docs: record complete R11 source review and validated scratch recovery execution\n',encoding='utf-8')
checkpoints=[]
for tree,branch in [(root,'claude/project-status-remaining-dd262f'),(root/'.claude/worktrees/codex-phase4-integration','codex/phase4-integration')]:
    def git(*args):return subprocess.check_output(['git','-c','core.fsmonitor=false',*args],cwd=tree,text=True).strip()
    assert git('branch','--show-current')==branch and not git('status','--porcelain=v1')
    path=tree/'docs/HANDOFF.md'
    text=path.read_text(encoding='utf-8')
    marker=next(line for line in text.splitlines() if line.startswith('## Now ('))+'\n'
    assert 'ALL468 R11 ORIGINAL SOURCE DECISIONS FROZEN' not in text
    text=text.replace(marker,marker+block,1)
    old=next(line for line in text.splitlines() if line.startswith('| P4 H4 final mutation campaign |'))
    text=text.replace(old,'| P4 H4 final mutation campaign | win-naji; Codex01a16a93 ROOT / handoff_audit / kr4_review / mv14c_review; PR9 | first359 CLOSED bounded causal proofs; all468 R11 source decisions frozen. Scratch-only validation CLOSED114PASS0credit. New170 launched50500; old169/165 zero mutants after baselineINFRA,140GREEN groups reuse repair in review. Two recovered originals native2candidates pending peer. FullH4/V OPEN. |',1)
    path.write_text(text,encoding='utf-8',newline='\n')
    subprocess.run(['git','-c','core.fsmonitor=false','add','--','docs/HANDOFF.md'],cwd=tree,check=True)
    assert git('diff','--cached','--name-only')=='docs/HANDOFF.md'
    subprocess.run(['git','-c','core.fsmonitor=false','commit','-F',str(message)],cwd=tree,check=True)
    subprocess.run(['git','-c','core.fsmonitor=false','push','origin',branch],cwd=tree,check=True)
    checkpoints.append({'branch':branch,'head':git('rev-parse','HEAD')})
memory=Path('C:/Users/NSDAA/.claude/projects/C--Users-NSDAA-CRYPTO/memory/project_pr-workflow.md')
text=memory.read_text(encoding='utf-8')
assert 'LATEST all468 R11 original source decisions FROZEN' not in text
memory.write_text(text+'''\n\n2026-10-24 LATEST all468 R11 original source decisions FROZEN (not native acceptance).
402sourceeligible+2acceptedC3+64holds+41historicalmetadata; v5a89/11 andv5b91/10.
first359c603dfca=356strict+3 exactC2semanticcall qualifications (fa086bcc), original independentc399.
No rawINFRA relabel or assertion invented; exact caller/answer detachment fault raises InvalidCommit
from ReservationInputError at valid repository snapshot. No rerun/blanketdriverexception allowance.
338/339 original portfolio named mappings recovered byteexact8548, nativeR11-HOLDS-READY2candidates
withrestoredgreenchecks;peerpending.340stillsemantic.64->62static holds only;C2supplement separate.
Scratchdriver exact1mkdirline validated114PASS(38original/38harmless/38restored),SURVIVED1expected,
0H4credit,peer17336ae7CLOSED. R0old169 TERMINAL0mutants/33GREEN+1failed+105unrunbaselinegroups;
R11old165 TERMINAL0mutants/107GREEN+1failed+19unrun;exact source/private restored. Missing scratch
parents causedtmp_path setup errors. R11hostexitUNKNOWN/hostresultabsent;rootbaselineonly5f0563ef
andpeer65ea69eb pin native/source assurance, never fabricate hostexit/wholeGREEN. v3reuse140GREEN
proposalhandOffauthor;root/peernativevalidation before use. NewV5-170PID50500exec87510RUNNINGfrom
8da0e25c;180READYorigins->170physicaltrials/10aliases.166newplanned+4newnamedwitnesssamefault,
only1oldactualkill;other3oldwitnessesstillpending. Readterminalbeforeanyrelaunch.
Phase4prioritycontinues;H4allobligations/gate/finalVtwiceARMthoroughscope/SI1productionfactsuser
commands remainOPEN. P5WIPpreserved/deferred, main usermerge only, no routerdeploy/LIVE.
''',encoding='utf-8',newline='\n')
(cache/'phase4-execution-checkpoints.json').write_text(json.dumps(checkpoints,indent=2)+'\n',encoding='utf-8')
print(json.dumps(checkpoints),flush=True)
