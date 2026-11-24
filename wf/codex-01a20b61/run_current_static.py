"""Capture the original full static pre-gate on one exact clean attached source."""
import argparse
import hashlib
import json
from pathlib import Path
import subprocess
import sys

C = Path('C:/Users/NSDAA/CRYPTO')
p = argparse.ArgumentParser()
p.add_argument('--source', type=Path, required=True)
p.add_argument('--head', required=True)
p.add_argument('--base', required=True)
p.add_argument('--area', type=Path, required=True)
a = p.parse_args()
def git(*args):
    return subprocess.check_output(['git', '-C', str(a.source), *args]).strip()
assert git('rev-parse', 'HEAD').decode() == a.head and not git('status', '--porcelain')
tool = C / '_wf/claude-85437152/pregate.py'
sha = hashlib.sha256(tool.read_bytes()).hexdigest()
assert sha == '15fdb4338dc02e17cba0b00d64136e00f155c1128cb9985a9556f00923d093cc'
a.area.mkdir(parents=True, exist_ok=False)
argv = [sys.executable, '-I', str(tool), str(a.source), '--base', a.base]
main_head = git('rev-parse', 'origin/main').decode()
normal_base = git('merge-base', a.head, main_head).decode()
record = {'head':a.head, 'base':a.base, 'argv':argv, 'tool_sha256':sha, 'static_only':True, 'runtime_launched':False,
          'origin_main_at_start':main_head, 'normal_main_merge_base':normal_base,
          'scope_kind':'NORMAL_MAIN_BASE' if a.base == normal_base else 'EXPLICIT_REPAIR_DELTA'}
(a.area/'command.json').write_text(json.dumps(record, indent=2)+'\n',encoding='utf-8')
with (a.area/'stdout.txt').open('xb') as out, (a.area/'stderr.txt').open('xb') as err:
    child = subprocess.Popen(argv, cwd=C, stdout=out, stderr=err)
    code = child.wait()
held = git('rev-parse','HEAD').decode() == a.head and not git('status','--porcelain')
held = bool(held and hashlib.sha256(tool.read_bytes()).hexdigest() == sha)
record.update(exit=code, source_and_tool_held=held, terminal=True)
(a.area/'process.json').write_text(json.dumps(record, indent=2)+'\n',encoding='utf-8')
text = (a.area/'stdout.txt').read_text(encoding='utf-8')
for line in text.splitlines():
    if line.startswith(('PREGATE GREEN', 'PREGATE RED', 'PREGATE-LEG-A ', 'PREGATE-AFFECTED ', 'OWN-CODE-FENCE')):
        print(line)
if code:
    print(text[-7000:])
    print((a.area/'stderr.txt').read_text(encoding='utf-8')[-2500:])
print(json.dumps(record))
raise SystemExit(code if held else 3)
