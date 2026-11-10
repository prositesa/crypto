"""Current Root board, replacing only the superseded task entries."""
from pathlib import Path
import os
import subprocess

R=Path('C:/Users/NSDAA/CRYPTO')
p=R/'docs/HANDOFF.md'
s=p.read_text(encoding='utf-8')
assert s.count('## Now (current entries only)')==1
oldstarts=[
'ANSWER 2026-11-10 18:29 UTC TO ROOT:',
'ANSWER 2026-11-10 18:11 UTC TO ROOT/UID:',
'ANSWER 2026-11-10 17:54 UTC TO ROOT/RECON:',
'ANSWER 2026-11-10 17:45 UTC TO ROOT/E11:',
'ANSWER 2026-11-10 17:27 UTC TO ROOT/E11/RECON:',
'ANSWER 2026-11-10 17:22 UTC TO ROOT/RECON:',
]
paras=s.split('\n\n')
for prefix in oldstarts:
    matches=[i for i,v in enumerate(paras) if v.startswith(prefix)]
    assert len(matches)==1,prefix
    paras.pop(matches[0])
s='\n\n'.join(paras)
entries='''ANSWER 2026-11-10 18:37 UTC TO ROOT: Current PR170 test-only9f346078ff83aa3755f8ffa3ab7d36eab56a7e14/treee51cb933/FROZEN6ed5d9f1 CLEAN/PUSHED. Solefailed lockfixture repaired to genuine different livechild/start/actualholderliveness/SAMEContext; unchanged productwholeblob/original refusal/lockbytes/noSSHnoSCP/other testtext held. Static3GREEN/SAMEfinding UIDe310b892CLOSED0_SOURCE_ONLY +productffaaCLOSED0 held. Original00a whole4local1893PASS1FAIL/CLEAN/f2dd32c4 retained, no productbypass inferred/no1893replay. RootcurrentdefaultPG OWNrun-p6-deploy9f346-pg RUNNING/2487/no protectedNAME; next failed1-onlylocal afterGREEN. Requiredcurrentnative/fullgates/merge/actualtransport/RootACK/phase6OPEN. Old7cd/00aPG0 and source/review/failures retained.

ANSWER 2026-11-10 18:37 UTC TO ROOT/E11: Current rowcopy preinvokeFIX c4468f32aa82ff6a79245f681a63ac09f6774959/treeda52a628/37f18c0b CLEAN/PUSHED/static3+PAGE7GREEN. ONEfixed schedule_session_type inertoriginalClassgetter BEFOREunchangedAdmin_sessions withactualimportIS; all6holder slot/Code/closure/defaults fenced. Original4cells/oldquality6/Risk/PAGE/old66 held; NEW5/current71ALLUNRUN. SAME7813finding independentE11reviewACTIVE; currentdefaultPG OWNrun-p5-rowc446-pg TERMINAL0/CLEAN/public2563RAW+all2564Gitmetadataheld/207actualaffectedpaths/protectedphysicalUNQUALIFIED. Next wholecurrent71FIRSTlocal/native onlyaftercurrentreviewclosure, then originalchangedfinancialPAPER1; no53066dispatch/benefit/solecause/phasecredit. PartialCOPY2BD4874of6106 staysUNKNOWN; original676PAPERfailure/HTTPcause/effectsclosed/default remainOPEN.

ANSWER 2026-11-10 18:37 UTC TO ROOT/RECON: Offlinegoverned Stage1transport U review d69cf9fa CLOSED0_SOURCE_ONLY_DRAFT_HOLD; packet1c4c/candidatef04d/defaultprod12manifest31f9held. ActualRootread-only fixed.3 identity c829/exit0/stdout3114: hostnameONLYtrader-test/Linux/aarch64/Py3.14.8/resuid+gid1000/data66304:22549396/1000:1000/0750; earlier assignmentshorthandtrdtest corrected bymeasurement, no allowlistchange. First reviewedLOCALassetchecker actualexit0/19df scriptheld/bothassets+rawStage1/only01 exact, no remoteeffects. BootstrapIDs STILLUNKNOWN, no bootstrap/deploy/dir/file/roleeffects; Root originalbootstrap/no-op+after-output originalIDjoins mandatory, call-local afteroutput alone insufficient. Strictfresh SINGLEdeploy/no dryrun/retry/adoption; actualtarhashONLYgovernednativeprepare. NewtargetHCadoptionU1HOLD BEFOREANYU2/probe/roleSTART; stagedcreate-only01c76 notACKed. PR170currentqualification/merge and syncwatchlockstillHOLD; normal69948 terminalLOCK_HELD, no override/kill/mirrorclaim. Reconboundedread-onlyownerstage diagnosisactive; externalClaudeinboxpoll remainsOFF. No actualtransfer/RootACK/window/phaseacceptance.

'''
marker='## Now (current entries only)\n\n'
assert marker in s
s=s.replace(marker,marker+entries,1)
lines=s.splitlines()
indices=[i for i,l in enumerate(lines) if l.startswith('| P6 governed SI9 test fixture deploy manifest |')]
assert len(indices)==1
lines[indices[0]]='| P6 governed SI9 test fixture deploy manifest | Rootqualification / UIDfindingreview / win-naji; DRAFTPR170 | Current9f346/e51c/FROZEN6ed5/static3GREEN/SAMEfindinge310SOURCEclosed+productffaaheld. Original00a whole4local1893PASS1FAIL/CLEAN/f2dd preserved; failedlockfixture ONLY fixed actual livechild/oracles/productheld, no1893replay. CurrentdefaultPG running2487/no protectedNAME, next failed1-onlylocal. OfflineUreviewd69cSOURCEclosed/localassetsCHECKexit0/currentcarrieridentityc829; bootstrapIDs UNKNOWN/no remoteeffects. Fullgates/native/merge/transport/RootACK OPEN; livewatchLOCK_HELD/nooverride. |'
indices=[i for i,l in enumerate(lines) if l.startswith('| Phase 5 full closure |')]
assert len(indices)==1
lines[indices[0]]='| Phase 5 full closure | Root01a187fc / E11 samefindingreview / win-naji | OPEN. PAPER676actual1F1teardownE/c4feb4d8/CLEAN/removed; actual3x499PUBLISHED butframes/books/readinessmissing/NO_TRADE/loopP993966ms. Currentcopyrepairc446/71ALLUNRUN/defaultPG0/SAMEreviewpending; no performanceclaim. S9native38PASSd826bounded, actualcompletedPRIMARY/effectsclosed/genuineoperating/default/midnight stillHOLD. ActualHTTPfailurecause/MV/E17-19/fullV/wholegates/review/verifiedmerges/deploy/acceptanceOPEN; historicalfurtheststartup/P4 beforefirstorder refusal retained. |'
s='\n'.join(lines)+'\n'
p.write_text(s,encoding='utf-8')
env=dict(os.environ,GIT_OPTIONAL_LOCKS='0')
argv=['git','-c','core.fsmonitor=false']
subprocess.run(argv+['add','docs/HANDOFF.md'],cwd=R,env=env,check=True)
subprocess.run(argv+['commit','-m','Record current fixture repair and governed transport identity qualification'],cwd=R,env=env,check=True)
subprocess.run(argv+['push','origin','main'],cwd=R,env=env,check=True)
