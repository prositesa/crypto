"""Promote the byte-matched parent and connect six independently locked workers."""
import hashlib
from pathlib import Path
import subprocess

root=Path(__file__).resolve().parents[2]
repo=root/'.cache/market-data-recorder-20261124'
source=Path('C:/Users/NSDAA/CRYPTO/.cache/recorder/start-recorder.sh')
body=source.read_bytes()
assert hashlib.sha256(body).hexdigest()=='10c11650d449c2c45570f05c20aa7766dd6ada3d33fbd0ab317e98024e4cf12a'
target=repo/'deploy/router/start-recorder.sh'
assert not target.exists()
target.write_bytes(body+b'\n# Public streams, ratios, nightly archives and reconciliation have independent owners.\nif [ -f /data/recorder/start-public-market.sh ]; then\n  sh /data/recorder/start-public-market.sh || echo "public-market startup FAILED; see /data/recorder/public-market-run/startup.log"\nfi\n')
path=repo/'docs/HANDOFF.md'
before=path.read_bytes()
lines=before.decode().splitlines(keepends=True)
for i,line in enumerate(lines):
    if line.startswith('| DATA-QUICK-SOURCE-20261124 |'):
        lines[i]=line.replace('Native regression/fullqualification pending;', 'Exact5ec native78/78GREEN, including32physical foreignrewrites andlegacyreceipt/boundedSTOP controls; finalintegratedqualification pending;')
    elif line.startswith('| PUBLIC-MARKET-STARTUP-20261124 |'):
        lines[i]='| PUBLIC-MARKET-STARTUP-20261124 | Root Codex01a20925 / win-naji | Four-mode source delivered602f/x86DIAG11GREEN; Root added actual reconcile+Deribit CLI branches with six-mode real-session controls. Promoted parent is byte-matched to actualprod10c11650 plus one public-start hook; legacylaunchbytes retained. Source review initialstartup0; finaldelta/qualifying/native/deploy remain. No RouterOS act or new upload needed. |\n'
assert path.read_bytes()==before
path.write_text(''.join(lines),encoding='utf-8',newline='')
path=repo/'docs/spec/mistakes-ledger.md'
text=path.read_text(encoding='utf-8')
text+='\n\n### New data workers must be joined to the actually deployed parent (Root,2026-11-24)\n\nReadonly production SHA confirmed start-recorder.sh10c11650 matches the canonical cache bytes. The exact parent is promoted to tracked deploy/router/start-recorder.sh with only one additive public-supervisor call; deploy manifest adoption will point to this tracked source after finalgates. The public launcher now covers the actual installed reconcile loop and Deribit CLI as two additional independently locked modes, with real subprocess/argv/root/idempotence/signal controls extended to all six. No legacy tape/xv/mirror command is rewritten or stopped, and the already adopted image calls this same stable parent path. Initialstartup11GREEN and historynative78GREEN remain bounded; final coherent source and startupdelta still require review/qualification before officialdeploy.\n'
path.write_text(text,encoding='utf-8',newline='')
def git(*args):
    return subprocess.run(['git','-C',str(repo),*args],capture_output=True,text=True,check=True).stdout.strip()
git('add','deploy/router/start-recorder.sh','deploy/router/start-public-market.sh','tests/unit/scaffold/test_public_market_startup.py','docs/HANDOFF.md','docs/spec/mistakes-ledger.md')
git('diff','--cached','--check')
git('commit','-m','feat(data): join six public workers to the production startup parent')
print(git('rev-parse','HEAD'),flush=True)
git('push','origin','codex/market-data-recorder-20261124')
raise SystemExit(subprocess.run(['C:/Python314/python.exe','-I','-X','utf8','C:/Users/NSDAA/CRYPTO/_wf/claude-85437152/qualify.py',str(repo),'DIAG-DATA-STARTUP-SIX-B','--leg','B','--diagnostic','--','tests/unit/scaffold/test_public_market_startup.py'],cwd=repo).returncode)
