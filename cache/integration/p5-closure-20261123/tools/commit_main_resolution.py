from datetime import datetime,timezone
import os
from pathlib import Path
import subprocess

repo=Path('C:/Users/NSDAA/.codex/worktrees/d4ff/CRYPTO')
canonical=Path('C:/Users/NSDAA/CRYPTO')
env={**os.environ,'GIT_OPTIONAL_LOCKS':'0'}
def git(*args):
    return subprocess.run(['git','-C',str(repo),*args],check=True,env=env,capture_output=True,text=True,encoding='utf-8').stdout.strip()
assert git('branch','--show-current')=='claude/p5-path-merge'
main=git('rev-parse','MERGE_HEAD')
for name in ('tests/unit/scaffold/test_linux_gate.py','tests/unit/scaffold/test_linux_si9_root_control.py','tests/unit/service/test_app.py'):
    path=repo/name
    result=subprocess.run([str(canonical/'.venv/Scripts/ruff.exe'),'format','--no-cache','--stdin-filename',name,'-'],input=path.read_text(encoding='utf-8'),capture_output=True,text=True,encoding='utf-8',check=True)
    path.write_text(result.stdout,encoding='utf-8',newline='')
path=repo/'docs/HANDOFF.md'
before=path.read_bytes()
lines=before.decode('utf-8').splitlines(keepends=True)
idx=next(i for i,line in enumerate(lines) if line.startswith('- **ROOT CODEX') and 'P5-FULL-CLOSURE-SOLE-CODEX-20261123' in line)
stamp=datetime.now(timezone.utc).strftime('%Y-%m-%d %H:%M UTC')
lines[idx]=lines[idx].rstrip('\r\n')+(
    f' UPDATE {stamp}: ordinary current-main integration from {main[:12]} resolved all22 measured conflicts '
    'BEFORE qualifying the P5 candidate. Canonical main AGENTS/current HANDOFF retained; decisions unioned; '
    'entire main ledger retained with missing carrier paragraphs brought forward under the supersede table. '
    'Main native proc PPID/birth ownership census combined with P5 UTF8-name/ASCII-Uid and boot-id validation, '
    'main closed router target selector and full-B/A-subset rules retained, short traceback retained. '
    'Main fallback codec measured optimization/zero-padding controls retained; P5 bootstrap/AI-health/actual '
    'resource lifetime retained. Main real STATUS fixture supersedes only the extra fixture directory constructor; '
    'other account_context fixture consumers remain. Four identical duplicated test AST declarations collapsed '
    'without removing test subjects. Image/script pins recomputed from actual merged bytes. Source AST and '
    'Ruff static preparation GREEN after caught fixture import correction; no Linux/full acceptance yet. '
    'Original conflict inputs/decisions saved in .cache/integration/p5-closure-20261123/main-merge. '
    'READCLOCK diagnostic6e99d5569b proves SYSTEM RECORDED/ACCEPTED after final-read clock correction; '
    'case subsequently RED at recovery original-machine/lifetime self-fence, not a full positive. Receipt '
    'PROVEN_CLEAN_AND_UNCHANGED, logs archived and frozen copy removed. Root now implements measured '
    'clock fix on this current-main carrier, integrates CORE/INPUTS/STORE, then qualifies coherent source.\n')
assert path.read_bytes()==before
path.write_text(''.join(lines),encoding='utf-8',newline='')
path=repo/'docs/evidence/phase-5/report.md'
text=path.read_text(encoding='utf-8')
lines=text.splitlines(keepends=True)
idx=next(i for i,line in enumerate(lines) if line.startswith('Current checkpoint'))
lines[idx]=('Current checkpoint (2026-11-23): Phase5 OPEN. Root Codex01a20925 owns full closure without Claude dependency. '
            'Current-main conflicts resolved before qualification; waveB S08/S13/S14 delivered with static preparation only, '
            'S09/S10/S11 in progress. Actual diagnostic separates paused-peer funding expiry (4.7s > configured4s) '
            'from pre-await operation-clock chronology. Re-capture at the synchronous read yields SYSTEM ACCEPTED, '
            'then an old recovery self-fence still fails. No phase exit upgraded. Native start/order TX1/TX2/restart/recovery8-pass '
            'evidence remains on6c383c937c; final integrated x86/router gates/review/mutations/release/deploy remain pending.\n')
path.write_text(''.join(lines),encoding='utf-8',newline='')
path=repo/'docs/spec/mistakes-ledger.md'
text=path.read_text(encoding='utf-8').rstrip()+('\n\n### Current-main source identity and conflict preservation (Root,2026-11-23)\n\n'
    'A focused check on an older PR head does not certify its later integrated source. Resolve dependency/main conflicts '
    'first, preserve both source inputs and all existing main lessons, freeze the resulting clean tree and attach receipts '
    'to that exact head. During this integration AST preparation caught four duplicated identical test declarations; '
    'collapse identical copies while keeping every distinct real control and verify imported fixtures still have their consumers. '
    'The current-main merge preserves the native process ownership census, actual clock/input validation, image pins and '
    'P5 execution lifetimes; it does not restore canceled SELF_TAMPER guards. Runtime remains unqualified until the frozen Linux legs.\n')
path.write_text(text,encoding='utf-8',newline='')
path=repo/'docs/spec/readme-answers.md'
path.write_text(path.read_text(encoding='utf-8').rstrip()+'\n',encoding='utf-8',newline='')
git('add','--all')
assert not git('diff','--name-only','--diff-filter=U')
git('diff','--cached','--check')
git('commit','-m','Merge current main into P5 carrier before qualification; preserve real process and runtime contracts')
git('push','origin','claude/p5-path-merge')
print(git('log','-1','--format=%h %s'))
