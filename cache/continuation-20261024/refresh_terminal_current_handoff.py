from pathlib import Path
import hashlib
import json
import subprocess

root=Path('C:/Users/NSDAA/CRYPTO');base=root/'.cache/continuation-20261024'
p=root/'docs/HANDOFF.md';out=base/'handoff-rule-adoption/terminal-refresh'
assert not out.exists()
def git(*args):return subprocess.check_output(['git','-c','core.fsmonitor=false',*args],cwd=root,text=True,encoding='utf-8').strip()
assert git('rev-parse','HEAD')=='3d1eba406dd2618af956f914ebb5025aca1f9c47'
before=p.read_bytes();text=before.decode('utf-8')
respath=base/'linux-archives/KR6-FOUNDATION-INTEGRATED/gate-KR6-FOUNDATION-FINAL-result.json'
res=json.loads(respath.read_text(encoding='utf-8'))
assert res=={'head':'b3dd4a80aba49f4da64a8138f1d7149b4fb779fa','exit':1,'source_unchanged':True,'log_sha256':'02377b77c52fa66b3d8528a415ebf0c3aa0587f958567243e622c1aaba39b025'}
def replace_block(text,start,end,new):
    a=text.index(start);b=text.index(end,a);return text[:a]+new+text[b:]
text=replace_block(text,'- **Only existing official full gates continue:**','- **PR13 / Phase6 active:**','''- **PR10 latest full gate is RED (terminal).** Sourceb3dd4a80, all1291pins unchanged;
  A33608PASS/7FAIL, B33606PASS/9FAIL, each3known collection entries/115known skips.
  Six NEW unique stage_a_wiring findings remain OPEN; kr4_review reads their actual traces.
  Raw02377b77; no cause or repair success is claimed. PR10 is not merge-ready; no rerun.
- **PR14 E0 original full gate53913 continues.** Frozenhead1b1de34c preserves11owned pins;
  actual5mutants/restored8 and independent review CLOSED. Latest observed containers active;
  no terminal result claimed, no restart. Formal LX-V/B12/fullPhase5 remain separate OPEN.
''')
text=replace_block(text,'- **PR13 / Phase6 active:**','- **PR15 / Phase5 active:**','''- **PR13 / Phase6 active:** sourcehead`7083411d10ebddb87d3f0c1284237104bc56bdb0`.
  Grok145/corpus97/B6component70/SI6Aprotocol149/B5migration8 bounded deliveries retained.
  Server/slots v2 component CLOSED: actual65LinuxPASS (53new+12affected),1360pins unchanged,
  raw7d379cc0, independent ROOTpeer39d5c4c8. Exactly4FILE rows+2localNET grants verified.
  Synthetic positives stay synthetic; actual kernel uid1000 is a refusal proof only.
  S09/realtoolwatcher/backend/IMAGE/custody/attestation/release/ledger/fullPhase6 remain OPEN.
''')
text=replace_block(text,'- **PR15 / Phase5 active:**','- **Other ownership preserved.**','''- **PR15 / Phase5 active:** currentcommittedhead`7a163`; IDs94 and write vocabulary426,
  with2NEW OP4x10000, CLOSED bounded components. Four model/port paths frozenv2/9c14832e;
  typed-copy concern repaired before first native, exact132 assertions retained.
  ROOT2scope metadata implemented/staticGREEN/peer3d065af4; copy peerbe7daf5a CLOSED.
  Coherent model/scope checkpoint and native132+affected controls NEXT. UserEvent/events
  member/finalE1/fullPhase5 remain OPEN; Protocols grant no network/signing/write authority.
''')
text=replace_block(text,'- **NEXT:**','## Work board (','''- **NEXT:** kr4_review diagnoses PR10 actual6new failures; consume PR14 original terminal
  result when available. ROOT publishes these actual statuses, completes PR15 coherent
  models/scope checkpoint/native, then claims pure UserEvent types without redoing old proofs.
  Update this one current Now/board/summary with every actual result. Older entries are history.

## Work board (''')
# The replacement above includes the marker prefix; preserve the rest of its heading once.
text=text.replace('## Work board (## Work board (','## Work board (',1)
lines=text.splitlines();owners_before={}
for line in lines:
    if line.startswith('| '):
        parts=line.split('|')
        if len(parts)==5:owners_before[parts[1]]=parts[2]
for i,line in enumerate(lines):
    if line.startswith('| KR6 public-read foundation, offline preparation |'):
        parts=line.split('|');parts[3]=' TERMINAL RED gate18911 onb3dd4a80/all1291pins unchanged/raw02377b77. A33608P/7F;B33606P/9F;3knowncollection+115knownskip each. SixNEW stage_a_wiring failures OPEN, kr4_review actual-trace diagnosis; no merge/retry/source repair claim. Bounded117/K6-5/source reviews retained; fullKR6/runtime separate OPEN. ';lines[i]='|'.join(parts)
    if line.startswith('| MV and KR continuation (MV2...MV16, KR1...KR25) |'):
        lines[i]=line.replace('SAMEPR10 foundation finalgate18911 continues;','SAMEPR10 finalgate18911 terminalRED/6newfindings under diagnosis;')
text='\n'.join(lines)+'\n'
summary='- 2026-10-25، آخر نتائج المتابعة: مكوّن الخادم فيPR13 نجح في65اختبار Linux (53جديدة و12متأثرة). بوابةPR10 انتهت RED بست حالات جديدة قيد التشخيص؛ PR14 جارٍ بلا إعادة. الخامسة والسادسة غير مكتملتين.\n\n'
anchor='دليل الإغلاق:';index=text.index(anchor);text=text[:index]+summary+text[index:]
owners_after={}
for line in text.splitlines():
    if line.startswith('| '):
        parts=line.split('|')
        if len(parts)==5:owners_after[parts[1]]=parts[2]
assert owners_before==owners_after
assert text.count('## Now (')==1 and text.count('## Work board (')==1
assert 'native53+affected exact controls are' not in text[:text.index('## Earlier Arabic summaries')]
out.mkdir();(out/'HANDOFF.before.md').write_bytes(before)
assert p.read_bytes()==before;p.write_text(text,encoding='utf-8',newline='\n')
subprocess.run(['git','-c','core.fsmonitor=false','diff','--check'],cwd=root,check=True)
subprocess.run(['git','-c','core.fsmonitor=false','add','--','docs/HANDOFF.md'],cwd=root,check=True)
subprocess.run(['git','-c','core.fsmonitor=false','commit','-m','docs: record terminal KR6 gate failures and verified server result in current state'],cwd=root,check=True)
head=git('rev-parse','HEAD');subprocess.run(['git','-c','core.fsmonitor=false','push','origin','claude/project-status-remaining-dd262f'],cwd=root,check=True)
receipt={'head':head,'HANDOFF_sha256':hashlib.sha256(p.read_bytes()).hexdigest(),'original_task_owners_preserved':True,'PR10_terminal_result':res,'server_actual_passes':65,'new_runs':0,'source_edits':0}
(out/'receipt.json').write_text(json.dumps(receipt,indent=2),encoding='utf-8',newline='\n');print(json.dumps(receipt),flush=True)
