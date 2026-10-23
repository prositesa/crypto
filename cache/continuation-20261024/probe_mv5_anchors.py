from pathlib import Path
import hashlib
import json
import os
import shutil
import subprocess
import xml.etree.ElementTree as ET

root = Path('C:/Users/NSDAA/CRYPTO')
out = root / '.cache/continuation-20261024/mv5-reanchor-probes'
out.mkdir(exist_ok=False)
src = out / 'src'
shutil.copytree(root / 'src', src)
rows = json.loads((root / '.cache/claude-85437152/mut/MV5/mutations.json').read_text(encoding='utf-8'))
rows = [r for r in rows if r['id'] in {'M5-X5', 'M5-X13'}]
environment = dict(os.environ)
environment.update(PYTHONPATH=str(src), PYTHONUTF8='1', HYPOTHESIS_PROFILE='gate',
                   HYPOTHESIS_STORAGE_DIRECTORY=str(out / 'hypothesis'))
nodes = sorted({node for row in rows for node in row['tests']})
source = src / 'trader_domain/stream_seam.py'
original = source.read_bytes()
pins = {str(p.relative_to(root)): hashlib.sha256(p.read_bytes()).hexdigest()
        for p in [root / 'src/trader_domain/stream_seam.py', *[root / n.split('::')[0] for n in nodes]]}

def run(label, selected):
    report = out / f'{label}.xml'
    command = [str(root / '.venv/Scripts/python.exe'), '-m', 'pytest', '-q', '-p', 'no:cacheprovider',
               '--basetemp', str(out / f'pt-{label}'), '--junitxml', str(report), *selected]
    with (out / f'{label}.log').open('wb') as stream:
        done = subprocess.run(command, cwd=root, env=environment, stdout=stream, stderr=subprocess.STDOUT, timeout=180)
    suites = ET.parse(report).getroot()
    cases = suites.findall('.//testcase')
    result = {'id': label, 'returncode': done.returncode, 'cases': len(cases),
              'failed': len(suites.findall('.//failure')), 'errors': len(suites.findall('.//error'))}
    print(json.dumps(result), flush=True)
    return result

baseline = run('baseline', nodes)
assert baseline['returncode'] == 0 and baseline['cases'] and not baseline['errors']
results = []
for row in rows:
    text = original.decode('utf-8')
    assert text.count(row['old']) == 1
    source.write_bytes(text.replace(row['old'], row['new'], 1).encode('utf-8'))
    try:
        result = run(row['id'], row['tests'])
        assert result['returncode'] == 1 and result['failed'] > 0 and result['errors'] == 0, result
        result['status'] = 'KILLED'
        results.append(result)
    finally:
        source.write_bytes(original)
assert all(hashlib.sha256((root / p).read_bytes()).hexdigest() == h for p, h in pins.items())
packet = {'baseline': baseline, 'mutants': results, 'source_and_tests_sha256': pins,
          'original_working_source_unchanged': True, 'scope': 'only two changed MV5 anchors'}
(out / 'results.json').write_text(json.dumps(packet, indent=2) + '\n', encoding='utf-8')
print('Changed-anchor probes complete; original source and tests unchanged.', flush=True)
