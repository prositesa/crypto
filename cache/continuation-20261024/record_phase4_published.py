from pathlib import Path
import hashlib
import json
import subprocess

root=Path('C:/Users/NSDAA/CRYPTO')
base=root/'.cache/continuation-20261024'
def git(*args):return subprocess.check_output(['git','-c','core.fsmonitor=false',*args],cwd=root,text=True,encoding='utf-8').strip()
assert git('branch','--show-current')=='claude/project-status-remaining-dd262f'
assert git('rev-parse','HEAD')=='bcdf167c247d69bc2fe3efba9015a9eb42b021dc'
assert not git('status','--porcelain=v1')
accepted=json.loads((base/'phase4-acceptance-97e/main-merge-verified.json').read_text(encoding='utf-8'))
assert accepted['merged'] is True and accepted['main']==git('rev-parse','HEAD')
block='''
- 2026-10-24, Codex01a16a93 ROOT / win-naji: Phase4 CLOSED, PUBLISHED AND MERGED.
  GitHub PR9 merged19:14:34UTC, expectedreviewedheadc7533427e verified;
  mainbcdf167c247d69bc2fe3efba9015a9eb42b021dc, literalphaseAPIactualpassedTRUE
  SHA6e889b8635f2adac23dec26f5a34a1060eb1edeb74d8ea94a7db9ba4966cf1f6.
  BothfinalgatesGREEN and40propertiesx10000 complete; finaltwopeersclean. Reportbfbf2b5c is
  publishedmain; ALL1276nondocGitentries exact97e. Canonicalreceivedmain fastforward and pushed;
 21legacyworkingtreefiles have onlyCRLFcheckoutnormalization, recordedwithout rewritingthem.
  NO remainingPhase4 acceptance work; never restart pair/property/H4/R9/ARM/residual campaigns.
  Laterphasehandoff/runtimeDB/LIVE remain their existingowners, not Phase4 publication claims.
  NEXT: SAMEPR10 ordinaryacceptedmainintegration preserving12foundationblobs, ONEcombinedgate.
  PR14 E0 authorfiveactualmutants+union8 CLOSED; independentrawreviewee1ec82335d3223481d091d3b232f371485bc5c16809e43a60c68561f3ff4cde clean;
  integrateacceptedmain then requiredfinalguardrailgate, no321/29/8replays. FullPhase5stillOPEN.
  PR15 IDs94native andpeer9de9closed; nextoutcomes/codes/OP4sixpathproposal45220532 awaitsclaimsync.
  PR13 Grok145/corpus97/B6component70 retained; SI6A8source421874+peerfbc0ac31 frozen,
  ROOTMANIFESTcheckpoint/mainintegration thennew128+affectednative pending. No oldcohort replay.
  Accounts/subscriptions deferredbyuser; no sign-in/switch/paidmodel/capturefabrication/deploy.
'''
p=root/'docs/HANDOFF.md';before=p.read_text(encoding='utf-8')
assert 'Phase4 CLOSED, PUBLISHED AND MERGED.' not in before
marker=next(x for x in before.splitlines() if x.startswith('## Now ('))+'\n'
after=before.replace(marker,marker+block,1)
first=next(x for x in after.splitlines() if x.startswith('- 2026-10-24'))
after=after.replace(first,'- 2026-10-24، المرحلة الرابعة مغلقة رسميًا ومنشورة ومدمجة فيmain عبرPR9. النسخة المحلية استقبلتها؛ لا عمل قبول متبقٍ فيالرابعة ولا إعادة لفحوصها. المتابعة الحاليةPR10 ثم تكملةالخامسة والسادسة بالأدلة المحفوظة.',1)
prefix='| Coherent phase4/venue integration review |'
old=next(x for x in after.splitlines() if x.startswith(prefix))
after=after.replace(old,'| Coherent phase4/venue integration review | win-naji; Codex01a16a93 ROOT; PR9 | CLOSED/PUBLISHED/MERGED mainbcdf167c2; source97e pairGREEN,40properties complete, finalreviews/APIpassed. No Phase4 acceptance work remains; no replay. |',1)
prefix='| P4 chunk B (R8-R14, H1-H4, then the Phase 4 verifier; COIN-M collateral allowance in R8/R9) |'
old=next(x for x in after.splitlines() if x.startswith(prefix))
after=after.replace(old,prefix+' win-naji; Codex01a16a93 ROOT and disjoint reviewers | CLOSED/PUBLISHED/MERGED PR9 mainbcdf167c2; finalnativepair/40statistics/reviews/literalAPIpassed. Reuse evidence; continue only later-phase handoff. |',1)
assert p.read_text(encoding='utf-8')==before
p.write_text(after,encoding='utf-8',newline='\n')
subprocess.run(['git','-c','core.fsmonitor=false','add','--','docs/HANDOFF.md'],cwd=root,check=True)
subprocess.run(['git','-c','core.fsmonitor=false','commit','-m','docs: record merged phase4 and carry forward only open work'],cwd=root,check=True)
subprocess.run(['git','-c','core.fsmonitor=false','push','origin','claude/project-status-remaining-dd262f'],cwd=root,check=True)
m=Path('C:/Users/NSDAA/.claude/projects/C--Users-NSDAA-CRYPTO/memory/project_pr-workflow.md')
original=m.read_bytes()
text='''

## Phase4 CLOSED/PUBLISHED/MERGED 2026-10-24 19:14:34 UTC

PR9 https://github.com/prositesa/crypto/pull/9 merged expectedheadc7533427e into
mainbcdf167c247d69bc2fe3efba9015a9eb42b021dc. Canonical received/pushed the SAME main source.
Formal literal evaluate_phase_exit ran in locked Linux3.14.8: all5booleanTRUE, actualpassedTRUE,
missing/failed/unexpected empty; phase-exit.json SHA6e889b8635f2adac23dec26f5a34a1060eb1edeb74d8ea94a7db9ba4966cf1f6.
Finalreport mainbfbf2b5c7530b6d2685fe1f3d3ff4f852ae7655ba9f0e78b28d56e38d7327eb1.
Both native97e gatesGREEN, fourlegs33493P/5knownF/3knowncollect/115knownskip ledgerexact;
40uniquepropertiesx10000passing each (37new+3qualifiedR14), nofailing. Pairseal2fa786ca,
stats2cafb852, independentfinal5f1a624c/7e77004b clean. H4binding7a64518b andARM5a239c4c closed.
No Phase4acceptance work remains. NEVER restart pair/property/H4/R9/residual234/H3/R14/ARM
campaigns from stalehistory. Mainother1276Gitentries exact97e;21legacyWTfiles onlyCRLF differ,
verifiedwithout rewritingfiles. First globalWindowsPython APIimport failedpydantic beforeAPI;
actualsuccess is nativeLinux, rawapi-native-run.log preserved, nofakeglobalpass.

Continue SAME authorized5/6+PR10. PR10readypreparationf943afc7:12foundationblobs equal native5ad117;
ordinarymainintegration then ONEcombinedofficialgate, no117/K6-5routine replay/fullKR6runtimeblock.
PR14 E0 scopedrepair29 andfiveactualmutants/union8 complete; authorbcad980a plus independentraw
ee1ec82335d3223481d091d3b232f371485bc5c16809e43a60c68561f3ff4cde clean. Mainintegration/finalguardrailgate NEXT;
no321/29/8replay. FormalE0prerequisites/fullPhase5 notinventedGREEN. IDsPR15 source74c0b891 actual94native
andpeer9de9done; E1outcomes/codes/OP4 sixpathproposal45220532 needsclaim+sync beforecode.
P2critical segmentcorrection: DAPI-4188 twinFAPI-5028 INDETERMINATE+clock; DAPI-4087/-4088 invalidpair/time,
not accountrestricted; permissiontwins-4089/-4090. HTTP200REJECTED unknown→conservativeINDETERMINATE policy,
do notinventno-fill. Old frozeninventory noteswrong retained/corrected inproposal, notrewritten.
PR13 SAMEKimi:145+97+70native retained; SI6A8source421874+peerfbc0ac31 frozen, ROOTMANIFESTandcheckpoint/
acceptedmainintegration then new128+affectednative pending. No oldcohort replay, server/IMAGE/adapter/
bytecustody/attestation/S09/full6 remainOPEN. Keepallunknownreleasepins HELD, accounts activationlater.
'''
assert '## Phase4 CLOSED/PUBLISHED/MERGED 2026-10-24 19:14:34 UTC' not in original.decode('utf-8')
assert m.read_bytes()==original
m.write_bytes(original+text.encode('utf-8'))
print(json.dumps({'canonical':git('rev-parse','HEAD'),'main':accepted['main'],'phase4':'CLOSED_PUBLISHED_MERGED','existing_shared_memory_updated':True}),flush=True)
