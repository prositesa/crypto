"""Read raw gate artifacts and prove the pinned tracked source stayed unchanged."""
import hashlib
import json
import subprocess
import sys
from pathlib import Path

root = Path('C:/Users/NSDAA/CRYPTO')
here = root/'.cache/p4-impl/R11/resume-20261019/mapped-economics-v1'
before = json.loads((here/sys.argv[1]).read_text())
run = root/'.cache/linux-gate/R11-MAPPED-ECONOMICS'/sys.argv[2]
out = here/sys.argv[3]
assert not out.exists()
actual_paths = subprocess.check_output(['git','-c','core.fsmonitor=false','ls-files','-z'],cwd=root).decode().split('\0')
actual_paths = set(filter(None, actual_paths)) | {'tests/unit/risk/test_mapped_economics.py'}
assert actual_paths == set(before['pins'])
changed = [p for p, sha in before['pins'].items() if hashlib.sha256((root/p).read_bytes()).hexdigest() != sha]
assert not changed, changed
summary = json.loads((run/'summary.json').read_text())
expected_verdict = sys.argv[4] if len(sys.argv) > 4 else 'GREEN'
assert summary['verdict'] == expected_verdict, summary['findings']
assert summary['head'] == before['head']
raws = {p.name: hashlib.sha256(p.read_bytes()).hexdigest() for p in run.iterdir() if p.is_file()}
reports = {}
for log in run.glob('*.log'):
    markers = [line.removeprefix('LINUX-GATE-RESULT ') for line in log.read_text(encoding='utf-8').splitlines() if line.startswith('LINUX-GATE-RESULT ')]
    assert len(markers) == 1, log.name
    reports[log.stem] = json.loads(markers[0])
if 'counts' in summary:
    assert summary['ledger_sha256'] == before['pins']['scripts/linux_ledger.json']
    for leg in ('pytest-A', 'pytest-B'):
        report = reports[leg]['steps'][leg]['report']
        assert report['outcomes'] == summary['counts'][leg]
        assert report['deselected'] == 0
        assert report['outcomes'] == {'collect':3,'failed':5,'passed':23866,'skipped':115}
receipt = {'schema':'same-r11-exact-source-run-audit-v1', 'before':sys.argv[1],
           'run':str(run), 'trackedFiles':len(actual_paths), 'allPinnedBytesUnchanged':True,
           'snapshotExtraFilesNotByteClaimed':True, 'head':before['head'],
           'rawSha256':raws, 'verdict':summary['verdict'], 'findings':summary['findings'],
           'steps':summary.get('steps'), 'reports':reports, 'counts':summary.get('counts'),
           'ledgerSha256':before['pins']['scripts/linux_ledger.json']}
out.write_text(json.dumps(receipt,indent=2)+'\n')
print(json.dumps({'receipt':str(out), 'allSourceStable':True, 'files':len(actual_paths),
                  'verdict':summary['verdict'], 'sha256':hashlib.sha256(out.read_bytes()).hexdigest(),
                  'outcomes':summary.get('counts') or {k:v.get('report',{}).get('outcomes') for k,v in summary['steps'].items()}}))
