from pathlib import Path
import hashlib
import json
import subprocess

ROOT=Path('C:/Users/NSDAA/CRYPTO');WORK=Path('C:/Users/NSDAA/.codex/worktrees/p6-status-intent/CRYPTO');HERE=Path(__file__).resolve().parent
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def git(*a):return subprocess.check_output(['git',*a],cwd=WORK,encoding='utf-8').strip()
assert git('branch','--show-current')=='codex/si5-session-secret-echo' and not git('status','--porcelain')
ready=json.loads((HERE/'READY.json').read_text(encoding='utf-8'));p=ROOT/'.cache/si5-echo-baseline1/SI5-ECHO-CAUSAL-BASELINE40-result.json';r=json.loads(p.read_text(encoding='utf-8'));report=r['summary']['steps']['pytest-B']['report']
assert report['outcomes']=={'failed':40} and not report['deselected'] and not report['skips'] and r['before']==r['after']==[] and r['image_before']==r['image_after']
log=(p.parent/'SI5-ECHO-CAUSAL-BASELINE40.log').read_text(encoding='utf-8');assert set(l.strip() for l in log.splitlines() if l.startswith('>'))=={'>           assert collected.items == [None, event]'.strip()}
source='src/trader_safebox/gate/websock.py';test='tests/safebox/gate/test_websock.py';assert sha(WORK/source)==ready['before_CAS'][source] and sha(WORK/test)==ready['source_pins'][test]
(HERE/'CAUSAL-BASELINE-RESULT.json').write_text(json.dumps(dict(format='si5.auth-echo-actual-causal-baseline.v1',source=r['head'],files=r['file_count'],ZIP=r['archive_sha256'],result_sha256=sha(p),raw_sha256=r['log_sha256'],actual_failed=40,all_fail_at_actual_relay_equality_after_real_logon=True,source_ZIP_image_outcomes_held=True,original_RED=True,interpretation='Expected causal security failure with synthetic fixture credentials over loopback TLS, never an acceptance pass. Original40 failures and gate zero-pass finding retained.',phase_closed=False),indent=2)+'\n',encoding='utf-8')
(WORK/source).write_bytes((HERE/'files'/source).read_bytes());assert sha(WORK/source)==ready['source_pins'][source]
ruff=str(ROOT/'.venv/Scripts/ruff.exe');commands=[[ruff,'check','--no-cache',source,test],[ruff,'format','--check','--no-cache',source,test],[str(ROOT/'.venv/Scripts/python.exe'),'-I','-B','-m','mypy','--strict','--config-file','pyproject.toml','--cache-dir',str(HERE/'main-config-mypy'),source,test]]
for i,cmd in enumerate(commands):
    step=subprocess.run(cmd,cwd=WORK,stdout=subprocess.PIPE,stderr=subprocess.STDOUT,encoding='utf-8');(HERE/f'main-config-static-{i}.log').write_text(step.stdout,encoding='utf-8');print(step.stdout[:2500],flush=True)
    if step.returncode:raise SystemExit(step.returncode)
adoption=dict(format='si5.auth-echo-parent-remedy-adoption.v1',source_pins=ready['source_pins'],ready_sha256=sha(HERE/'READY.json'),actual_main_config_sha256=sha(WORK/'pyproject.toml'),actual_main_config_statics='Ruff2/format2/strictmypy2 GREEN; no borrowed P6 config qualification',baseline='Actual40 causal security failures preserved; production512cc ->c75 one generation/one signer call/exact outbound bytes/session values withheld including decoded/duplicate/malformed echoes.',native='Failed40 +new5 +concretely affected old TLS/grammar/import boundary NEXT; no phase/fullgate pass',phase_closed=False)
(HERE/'parent-remedy-adoption.json').write_text(json.dumps(adoption,indent=2)+'\n',encoding='utf-8')
p=WORK/'docs/HANDOFF.md';before=p.read_bytes();lines=before.decode('utf-8').splitlines()
for i,l in enumerate(lines):
    if l.startswith('| P5 SI5 session authentication echo boundary |'):lines[i]='| P5 SI5 session authentication echo boundary | ROOT01a187fc / win-naji; codex/si5-session-secret-echo | Actual causal40 FAIL at relay equality on114f/2022/ZIPe5f004b7/rawe4f6d171, synthetic actual TLS logon/captured auth; source/ZIP/image held, original RED retained. Remedy sourcec75 adopted READY1eb3: sign once/exact old outbound bytes, retain actual session auth, decoded/duplicate/malformed echo ->gap, following normal event relays. Actual MAIN-config Ruff2/format2/strictmypy2 GREEN. Failed40+new5+affected TLS/grammar/architecture/native review/full required gates NEXT; separate bugfix PR pending, no actual credentials/venue/LIVE/phase acceptance. |'
    if l.startswith('- **Phase5 CURRENT FULL CLOSURE'):lines[i]+=' SI5 separate auth-echo causal40 now actualFAIL at relay equality114f/2022/ZIPe5f004b7/rawe4f6d171; sourcec75 remedy adopted with actual MAIN-config statics2 GREEN, native failed/new/affected NEXT. Not a whole-SI5/phase acceptance.'
assert p.read_bytes()==before;p.write_text('\n'.join(lines)+'\n',encoding='utf-8',newline='\n')
for args in [['git','add',source,'docs/HANDOFF.md'],['git','commit','-m','fix(si5): withhold exact session authentication from private stream echoes'],['git','push','origin','codex/si5-session-secret-echo']]:subprocess.run(args,cwd=WORK,check=True)
print(json.dumps(dict(head=git('rev-parse','HEAD'),native='UNRUN',source_pins=ready['source_pins'])),flush=True)
