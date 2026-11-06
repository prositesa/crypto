from pathlib import Path
import hashlib
import json
import subprocess
import sys
import time

ROOT=Path('C:/Users/NSDAA/CRYPTO')
OLD=ROOT/'.cache/continuation-20261024/linux-archives/P6-LEDGER-MAIN256A-QUALIFICATION-20261105'
NEW=ROOT/'.cache/continuation-20261024/linux-archives/P6-LEDGER-CURRENT-FULL-R2-0A7'
LABEL='P6-LEDGER-CURRENT-FULL-R2-0A7'
STATE=NEW/'CONDITIONAL_GATE_READINESS.json'
def sha(path):return hashlib.sha256(path.read_bytes()).hexdigest()
old=json.loads((OLD/'manifest.json').read_text(encoding='utf-8'))
new=json.loads((NEW/'manifest.json').read_text(encoding='utf-8'))
assert old['head']=='3dffde31bc70e770c78497cec2af9e1b26a7b61d'
assert new['head']=='0a7a9ae59934d2be5e384f1c70e8f005c1b6f3e3'
assert old['files'].keys()==new['files'].keys() and len(new['files'])==2061
assert [n for n in old['files'] if old['files'][n]!=new['files'][n]]==['docs/HANDOFF.md']
assert not STATE.exists()
state={'state':'WAITING_ACTUAL_X86_AFFECTED_RESULT','new_head':new['head'],'qualified_input_head':old['head'],
 'non_HANDOFF_2060_pins_exact':True,'original_full_gate':'REDff7 unchanged; CP3 cause unknown',
 'claim':'PR106 0a7a9ae59 / main2a742d4ea conditional only; no premature wholeGREEN/readiness'}
STATE.write_text(json.dumps(state,indent=2)+'\n',encoding='utf-8')
print(json.dumps(state),flush=True)
result_file=OLD/'P6-LEDGER-MAIN256A-AFFECTED-X86/result.json'
while not result_file.exists():time.sleep(5)
result=json.loads(result_file.read_text(encoding='utf-8'))
if result.get('acceptance_exit') != 0 or result.get('exit') != 0 or result.get('source_unchanged') is not True:
    state.update(state='DEPENDENCY_RED_OR_UNQUALIFIED_FULL_GATE_NOT_STARTED',actual=result)
    STATE.write_text(json.dumps(state,indent=2)+'\n',encoding='utf-8')
    print(json.dumps(state),flush=True);raise SystemExit(1)
raw_path=result_file.parent/'run.log'
assert sha(raw_path)==result['log_sha256']
reports=[json.loads(line.removeprefix('LINUX-GATE-RESULT ')) for line in raw_path.read_text(encoding='utf-8').splitlines() if line.startswith('LINUX-GATE-RESULT ')]
assert len(reports)==1
native=reports[0]
assert native['machine']=='x86_64' and native['python']=='3.14.8'
assert native['steps']['snapshot']['files']==2061 and native['steps']['snapshot']['skipped']==0
assert native['steps']['pytest-B']['report']['outcomes']=={'passed':1443}
arm_summary=ROOT/'.claude/worktrees/existing-ledger-startup/.cache/linux-gate/P6-LEDGER-MAIN256A-AFFECTED-ARM/run-0001/summary.json'
arm=json.loads(arm_summary.read_text(encoding='utf-8'))
assert arm['steps']['pytest-B']['report']['outcomes']=={'passed':1443} and arm['router']['removed'] is True
for archive,manifest in ((OLD,old),(NEW,new)):
    assert sha(archive/'source.zip')==manifest['archive_sha256']
    assert all(sha(archive/'source'/n)==d for n,d in manifest['files'].items())
state.update(state='AFFECTED_BOTH_HOSTS_QUALIFIED_STARTING_CURRENT_FULL_GATE',x86_log_sha256=result['log_sha256'],
 arm_log_sha256='6ac3358a853380cf0986491646ffd8b4a95add0780ca4bb04b6855691477d708',
 phase_or_merge_accepted=False,whole_result='PENDING actual unmodified Tools+A+B')
STATE.write_text(json.dumps(state,indent=2)+'\n',encoding='utf-8')
print(json.dumps(state),flush=True)
completed=subprocess.run([sys.executable,'-I','-X','utf8',str(ROOT/'.cache/continuation-20261024/run_pinned_gate.py'),str(NEW),'gate',LABEL],cwd=ROOT)
state.update(state='FULL_GATE_PROCESS_RETURNED',exit=completed.returncode,qualification='Use actual outer gate receipt, no inference from process state')
STATE.write_text(json.dumps(state,indent=2)+'\n',encoding='utf-8')
raise SystemExit(completed.returncode)
