from pathlib import Path
import hashlib
import json
import re
import subprocess

root=Path('C:/Users/NSDAA/CRYPTO');base=root/'.cache/continuation-20261024'
out=base/'handoff-rule-adoption';proposal=base/'handoff-current-reconciliation'
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def git(*args):return subprocess.check_output(['git','-c','core.fsmonitor=false',*args],cwd=root,text=True,encoding='utf-8').strip()
assert not out.exists()
assert git('rev-parse','HEAD')=='4d297e9967babc93fe69e2c797522fa8420b7ed3'
assert not git('diff','--cached','--name-only') and not git('diff','--name-only')
handoff=root/'docs/HANDOFF.md';original=handoff.read_bytes()
assert sha(handoff)=='ded773c5de11290ed5c25cd38ea7e02834079f2e4be5c5886688e34040d57c74'
after=proposal/'after-HANDOFF-proposed.md'
assert sha(after)=='dc8e66fec931b3d2634775e51bc098fa1083b073d21b07d6d809deb4f5ccf3b9'
text=after.read_text(encoding='utf-8')
historical=text.index('### ملخصات تاريخية — ليست الحالة الحالية')
now=text.index('## Now (single current state;')
old=text.index('## Historical checkpoints (superseded;')
assert historical<now<old
text=text[:historical]+text[now:old]+'## Earlier Arabic summaries (historical; not current task state)\n\n'+text[historical:now]+text[old:]
text=text.replace('Server/slots4+bounded-close v2 are frozen/staticPASS; native53+affected exact controls are\n   pending ROOT coherent metadata/checkpoint. ROOT owns MANIFEST/socket scope; author4stayfrozen.',
'''Server/slots4+bounded-close v2 passed actual65Linux cases (53new+12affected), all1360pins
   unchanged. Source7083411d, raw7d379cc0, ROOT independent peer39d5c4c8; bounded component
   CLOSED. Exact4FILE manifest additions and2localNET grants verified, no old cohort replay.''',1)
text=text.replace('kr4_review owns the4model/port repair paths;\n   ROOT owns exact5abstract-declaration scope metadata. Models repair/native/fullE1/events remain',
'''kr4_review owns the4model/port paths, v2typed-copy repair frozen9c14832e before first native;
   ROOT owns exact5abstract-declaration scope metadata (implemented; focused native pending).
   Models/native/fullE1/events remain''',1)
text=text.replace('PR13 server metadata/native checkpoint and PR15 repaired models/scope. Update this one Now',
                  'PR13 terminal evidence publication and PR15 repaired models/scope. Update this one Now',1)
text=text.replace('ملخصات المتابعة الأقدم أدناه تاريخية؛ حالة العمليات الحالية في أول Now ولوحة العمل.',
                  'الحالة الحالية الوحيدة في Now ولوحة العمل أدناه؛ الملخصات الأقدم في قسم التاريخ بعدهما.',1)
text=text.replace('3: no-such-placeholder','3: no-such-placeholder')
# Update only current board cells; historical checkpoint bytes remain intact.
start=text.index('## Work board (');end=text.index('## Earlier Arabic summaries',start)
board=text[start:end]
beforeboard=board
updates={
    'Phase 6 B13 provider programming (Codex retained, Grok continuation)': 'ACTIVE SAME PR13 head7083411d. Grok145/corpus97/B6component70/SI6Aprotocol149/B5migration8 retained; server component CLOSED actual65LinuxPASS (53new+12affected),1360pins unchanged/raw7d379cc0/ROOTpeer39d5c4c8. S09/IMAGE/trusted execution/release/custody/ledger/remainingproviders/fullPhase6 OPEN; accounts deferred.',
    'Phase6 B6/SI6A protocol/profile preparation': 'CLOSED bounded pure component actual149LinuxPASS/1356pins/static/peerfbc0 retained; B5migration8 separately CLOSED. New server component actual65LinuxPASS on7083411d,1360pins unchanged. IMAGE/custody/attestation/release/fullPhase6 remain OPEN.',
    'Phase6 SI6A server and slots': 'CLOSED bounded component SAME PR13 source7083411d10ebddb87d3f0c1284237104bc56bdb0: actual65LinuxPASS (53new+12affected),1360pins exact/static/ROOT independent peer39d5c4c8. Exactly4FILE manifest rows+2localNET grants. Synthetic positive backend stays synthetic; actual uid1000 kernel refusal only. IMAGE/charter/authority ledger/Phase6 OPEN.',
    'P5 E1 models and ports': 'ACTIVE SAME PR15 head7a163; exact4source v2 frozen9c14832e (strict typed-copy repair before first native),18reads/7token-first write Protocols. ROOT2scope metadata implemented. Native132+affected controls pending coherent checkpoint; actual UserEvent/events/fullE1 remain OPEN.',
}
for task,state in updates.items():
    lines=board.splitlines();hits=[i for i,line in enumerate(lines) if line.startswith('| '+task+' |')]
    assert len(hits)==1,task
    i=hits[0];parts=lines[i].split('|');assert len(parts)==5
    parts[3]=' '+state+' ';lines[i]='|'.join(parts)
    board='\n'.join(lines)+'\n'
assert len([x for x in board.splitlines() if x.startswith('| ')])==len([x for x in beforeboard.splitlines() if x.startswith('| ')])
text=text[:start]+board+'\n'+text[end:]
marker='## Now (single current state; 2026-10-24; owners remain on the work board)\n'
rule_note='''
- **HANDOFF update is part of finishing each step (user 2026-10-24).** AGENTS section3 requires
  updating this one current Now, the exact board row and current summary in the same commit
  as each meaningful repair/result/review/merge. Record source/evidence/status/owner/NEXT,
  replace superseded current claims, and keep old evidence explicitly historical.
  No invented CLOSED-versus-complete phase distinction or old proof replay from stale prose.
'''
assert marker in text;text=text.replace(marker,marker+rule_note,1)
agents=root/'AGENTS.md';araw=agents.read_bytes();astr=araw.decode('utf-8')
anchor='## 3. Rules while working\n\n'
assert astr.count(anchor)==1
new_rule='''- HANDOFF is part of every completed step (user, 2026-10-24): after each meaningful repair,
  terminal check result, review disposition or merge, update the existing `docs/HANDOFF.md`
  current Now, corresponding work-board row and current summary in the SAME commit as the
  work/result it describes; do not defer this until the session ends. Record the actual status,
  source commit and saved evidence, owner, remaining work/blockers and exact next step.
  Replace superseded current-state claims instead of appending a contradictory new status.
  Keep one current Now and one current row per task; mark retained old checkpoints explicitly
  historical, below the current state. Preserve original failures and evidence. Read the latest
  shared file immediately before editing and preserve other sessions' updates. Never infer
  unfinished work from an old historical entry or replay completed checks without a new change,
  failure or concrete concern. Verify GitHub's actual merge result before recording MERGED;
  report bounded component completion separately from full phase acceptance. Do not invent
  different meanings for CLOSED and complete to conceal unfinished work.

'''
assert 'HANDOFF is part of every completed step' not in astr
astr=astr.replace(anchor,anchor+new_rule,1)
answers=root/'docs/spec/readme-answers.md';rraw=answers.read_bytes();rstr=rraw.decode('utf-8')
decision='''

## 2026-10-24 — Keep HANDOFF current after every resolved step

User: «طيب ليش ماتصلح هاند اوف بعد حل شوي نسوي عشان مايصير لخبطه حتى لباقي المبرمجين»
then «اذن حطها بقواعد البرمجه عشان بقيه المبرمجين مايسوون نفس غلطتك».
Every assistant updates the existing HANDOFF current Now, corresponding work-board row and
current summary with each meaningful repair, terminal check, review disposition or merge,
in the same commit as the work/result. Include actual source/evidence/status, owner, remaining
work and exact next step. Replace superseded current claims; keep one current state, with
retained checkpoints clearly historical below it. Preserve concurrent updates and original
failure evidence; stale history never requests replay of completed work. Confirm the actual
GitHub merge before marking MERGED. Bounded component acceptance is distinct from full phase
acceptance; an invented CLOSED-versus-complete terminology does not replace reporting real
unfinished work. AGENTS section3 carries this rule for all programmers; CLAUDE imports AGENTS.
This is workflow/documentation discipline, not a product requirement or a gate waiver.
'''
assert 'Keep HANDOFF current after every resolved step' not in rstr
out.mkdir()
for p,raw,newtext in ((handoff,original,text),(agents,araw,astr),(answers,rraw,rstr+decision)):
    (out/(p.name+'.before')).write_bytes(raw)
    assert p.read_bytes()==raw
    p.write_text(newtext,encoding='utf-8',newline='\n')
assert sum(line.startswith('## Now (') for line in text.splitlines())==1
assert sum(line.startswith('## Work board (') for line in text.splitlines())==1
assert text.index('## Now (')<text.index('## Work board (')<text.index('## Earlier Arabic summaries')
native=base/'linux-archives/P6-SI6A-SERVER-V2/P6-SI6A-SERVER-NATIVE'
result=json.loads((native/'result.json').read_text(encoding='utf-8'))
assert result['exit']==0 and result['source_unchanged'] is True
assert result['log_sha256']=='7d379cc00e627185c4966755e7493f80fe3c6fe816e37b04e0c92794d87535b3'
log=(native/'run.log').read_text(encoding='utf-8')
report=json.loads(next(line.removeprefix('LINUX-GATE-RESULT ') for line in log.splitlines() if line.startswith('LINUX-GATE-RESULT ')))
assert report['python']=='3.14.8'
assert report['steps']['pytest-B']['report']['outcomes']=={'passed':65}
assert report['steps']['pytest-B']['report']['failures']==[]
receipt={'reviewed_proposal':'eb8635470ec5681ddf689914ff5fb6f9b4a3ed62e8ec4abe2ee3ed3aab6654d0','original44_board_tasks_and_owners_preserved':True,'current_sections_first':True,'single_Now':True,'server_native_actual':result,'changed':{str(p.relative_to(root)):sha(p) for p in (agents,answers,handoff)},'product_test_gate_changes':0,'test_replays':0,'native_credit_added':'53new+12affected=65 server component only'}
(out/'receipt.json').write_text(json.dumps(receipt,indent=2),encoding='utf-8',newline='\n')
files=['AGENTS.md','docs/spec/readme-answers.md','docs/HANDOFF.md']
subprocess.run(['git','-c','core.fsmonitor=false','diff','--check'],cwd=root,check=True)
subprocess.run(['git','-c','core.fsmonitor=false','add','--',*files],cwd=root,check=True)
assert set(git('diff','--cached','--name-only').splitlines())==set(files)
subprocess.run(['git','-c','core.fsmonitor=false','commit','-m','docs: require current handoff with every resolved step and reconcile the work board'],cwd=root,check=True)
receipt['head']=git('rev-parse','HEAD')
subprocess.run(['git','-c','core.fsmonitor=false','push','origin','claude/project-status-remaining-dd262f'],cwd=root,check=True)
(out/'receipt.json').write_text(json.dumps(receipt,indent=2),encoding='utf-8',newline='\n')
print(json.dumps(receipt),flush=True)
