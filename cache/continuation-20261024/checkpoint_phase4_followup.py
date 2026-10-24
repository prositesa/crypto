from pathlib import Path
import json
import subprocess

root = Path('C:/Users/NSDAA/CRYPTO')

def git(*args):
    return subprocess.check_output(['git', '-c', 'core.fsmonitor=false', *args], cwd=root, text=True, encoding='utf-8').strip()

assert git('branch', '--show-current') == 'claude/project-status-remaining-dd262f'
assert not git('diff', '--cached', '--name-only')
assert 'docs/HANDOFF.md' not in git('diff', '--name-only').splitlines()
path = root/'docs/HANDOFF.md'
before = path.read_text(encoding='utf-8')
marker = next(line for line in before.splitlines() if line.startswith('## Now (')) + '\n'
block = '''
- 2026-10-24, Codex01a16a93 ROOT / win-naji: same-thread Phase4 follow-up ACTIVE, no code change.
  Created and viewed Codex heartbeat id automation, interval10minutes, currentthread only.
  It resumes this SAME HANDOFF/PR9/Claude memory, staysquiet unchanged, completes actual
  gatepair/thorough/report/formalexit/verifiedmerge, then disables itself. No new project/lane.
  Sourcefrozen dddaf3b505 and existing nativegate74198/88293,thorough23033 remainauthoritative;
  no repeatingpassed work or startingnewphase. Userreaffirmed routertrader-vps is production,
  Windows is development/sync only; current testsrun IN LinuxDocker onlaptop, notWindowsprod.
  Attempt to stop ONLY obsoleteA70 devgate was rejected by automaticapproval BEFOREexecution;
  reason requires directtrustedhuman authorization for exactWindowsprocess+2Dockerstops.
  Zero stops/collectors/actions; rejection93bd1d65 cached inobsolete-a70-cancellation.
  Safealternative adopted: leaveA70gate52697 naturallyfinish, no retry/indirectbypass/userask.
  Rootaccepted mutationobligations closure96821046: all1031resolved,1005distinct payloads,
  zero newexec/credit; H4gate/phaseflags remainFALSE pendingnativefinalchecks.
  Finalbatch source/runtime/disposition sealed37d65d4a; reportdraft5ca194d2 READY, original
  limitlabel/table/H5handoff bytes preserved. Actualpublic56 >expected40 stays explicit.
  Publication docs audit5efcbf65: canonical57d18 incoming12commits ONLY HANDOFF+readmeanswers;
  AGENTSexact. Fournewuserdecisionblocks absentPR9; eventualordinarymerge mustpreserveboth
  HANDOFFstates/Phase6Kimi updates; prove allnon-doc blobs remainexactddd afterresolution.
  Lastmanualsync51597 EXIT0at57d18, state2up/0down/0conflicts,routerreachable/drift5,
  7695massdeletionsREFUSED unchanged. DoNOT --allow-deletions orforce/reset sharedrefs.
  PR9body now accuratelyreports finalsource/public1/weight56/1031dispositions; DRAFT/OPEN.
  NEXT actualfinalpair+40property10000stats→accuratefinalreport/batch→formalexit→eligiblePR9
  merge+canonical/shared-memorysync. No currentPhase4completion/routerdeploymentclaim.
'''
assert 'same-thread Phase4 follow-up ACTIVE, no code change.' not in before
assert path.read_text(encoding='utf-8') == before
path.write_text(before.replace(marker, marker+block, 1), encoding='utf-8', newline='\n')
subprocess.run(['git', '-c', 'core.fsmonitor=false', 'add', '--', 'docs/HANDOFF.md'], cwd=root, check=True)
assert git('diff', '--cached', '--name-only') == 'docs/HANDOFF.md'
subprocess.run(['git', '-c', 'core.fsmonitor=false', 'commit', '--only', 'docs/HANDOFF.md', '-m', 'docs: preserve phase4 follow-up and router development boundary'], cwd=root, check=True)
subprocess.run(['git', '-c', 'core.fsmonitor=false', 'push', 'origin', 'claude/project-status-remaining-dd262f'], cwd=root, check=True)
memory = Path('C:/Users/NSDAA/.claude/projects/C--Users-NSDAA-CRYPTO/memory/project_pr-workflow.md')
old = memory.read_bytes()
append = '''

2026-10-24 FOLLOW-UP ACTIVE id automation, heartbeat10min SAMEthread/project/memory only.
CurrentfinalsourceDDD/PR9 and gates74198/88293/thorough23033 persist; neverrestart knownjobs.
Automaticapproval rejected obsoleteA70 stop beforeexecution, zeroactions;93bd1d65cached.
LeaveA70 oldgate52697 naturallyfinish, no workaround/newstop. Userclarifies productionrouter
trader-vps, Windowsdevelopment/sync only, laptoptests IN DockerLinux, notWindowsproduction.
Root H4source-bound-obligations96821046 accepts1031resolved/1005distinct with0newexec/credit;
fullphase/H4gateflagsFALSE untilactualfinalchecks. Finalbatchindex37d65d4a, reportdraft5ca194d2,
docs audit5efcbf65 canonical57d18→PR9ONLYHANDOFF/readme (4userdecisionblocks missing), AGENTSexact.
Preservebothdocs histories/Phase6Kimi onpublication, prove non-docsource exactddd afterwards.
Heartbeatstaysquiet unchanged, finishesfinalpair/thorough40x10000/report/formalexit/verifiedPR9merge,
syncscanonical+sharedmemory, disablesitself oncomplete, startsnonewphase. Actualpublic56>expected40
remainsreported. Lastmanualsync51597 EXIT0/state2up0conflict, massdeletionsrefused, noallow-deletions.
'''.encode('utf-8')
assert b'FOLLOW-UP ACTIVE id automation' not in old
assert memory.read_bytes() == old
with memory.open('ab') as stream:
    stream.write(append)
print(json.dumps({'canonical_head':git('rev-parse','HEAD'), 'heartbeat':'ACTIVE_10_MIN_CURRENT_THREAD', 'phase4_complete':False}), flush=True)
