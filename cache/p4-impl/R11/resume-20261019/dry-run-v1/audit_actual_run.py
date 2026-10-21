"""Audit an actual preview run and all original source bytes before docs edits."""
import hashlib
import json
import subprocess
import sys
from pathlib import Path

root = Path('C:/Users/NSDAA/CRYPTO')
here = Path(__file__).resolve().parent
before = json.loads((here/sys.argv[1]).read_text())
run = root/'.cache/linux-gate/R11-DRY-RUN'/sys.argv[2]
out = here/sys.argv[3]
assert not out.exists()
paths = set(filter(None,subprocess.check_output(
    ['git','-c','core.fsmonitor=false','ls-files','-z'],cwd=root).decode().split('\0')))
paths |= {'src/trader/risk/engine.py','tests/unit/risk/test_engine_app.py'}
assert paths == set(before['pins'])
changed = [p for p,h in before['pins'].items() if hashlib.sha256((root/p).read_bytes()).hexdigest()!=h]
assert not changed, changed
summary = json.loads((run/'summary.json').read_text())
assert summary['head'] == before['head']
assert summary['verdict'] == 'GREEN', summary['findings']
reports = {}
for log in run.glob('*.log'):
    markers = [line.removeprefix('LINUX-GATE-RESULT ') for line in log.read_text(encoding='utf-8').splitlines()
               if line.startswith('LINUX-GATE-RESULT ')]
    assert len(markers)==1,log.name
    reports[log.stem] = json.loads(markers[0])
    for name,step in reports[log.stem]['steps'].items():
        if name.startswith('pytest-'):
            assert step['report']['deselected']==0
if 'counts' in summary:
    assert summary['ledger_sha256'] == before['pins']['scripts/linux_ledger.json']
    for leg in ('pytest-A','pytest-B'):
        assert reports[leg]['steps'][leg]['report']['outcomes'] == summary['counts'][leg]
        assert summary['counts'][leg] == {'collect':3,'failed':5,'passed':23904,'skipped':115}
else:
    assert all(step['exit']==0 for step in summary['steps'].values())
    assert all(set(step['report']['outcomes'])=={'passed'}
               for name,step in summary['steps'].items() if name.startswith('pytest-'))
receipt = {
    'schema':'same-r11-actual-preview-source-raw-audit-v1','source_freeze':sys.argv[1],
    'allPinnedBytesUnchanged':True,'sourceFiles':len(paths),'head':before['head'],
    'run':str(run),'verdict':summary['verdict'],'findings':summary['findings'],
    'rawSha256':{p.name:hashlib.sha256(p.read_bytes()).hexdigest() for p in run.iterdir() if p.is_file()},
    'reports':reports,'counts':summary.get('counts'),
    'extraIgnoredSnapshotBytesNotClaimed':True,
}
out.write_text(json.dumps(receipt,indent=2)+'\n')
print(json.dumps({'receipt':str(out),'sha256':hashlib.sha256(out.read_bytes()).hexdigest(),
                  'sourceFiles':len(paths),'verdict':summary['verdict'],
                  'outcomes':summary.get('counts') or {
                      n:s['report']['outcomes'] for n,s in summary['steps'].items()
                      if n.startswith('pytest-')}}))
