"""Canonical logical paths retain real package and per-file rules for cache sources."""
import hashlib
import json
from pathlib import Path
import subprocess

root = Path('C:/Users/NSDAA/CRYPTO')
here = Path(__file__).resolve().parent/'import-runtime-v21'
candidate = json.loads((here/'candidate.json').read_bytes())
sha = lambda p: hashlib.sha256(p.read_bytes()).hexdigest()
out = here/'statics-run0001'
out.mkdir(exist_ok=False)
python = str(root/'.venv/Scripts/python.exe')
rows = []
for name, pin in candidate['paths'].items():
    source = here/'source'/name
    assert sha(source) == pin['candidate_sha256']
    for mode in ('check', 'format'):
        command = [python, '-I', '-B', '-m', 'ruff', mode, '--no-cache', '--config', 'pyproject.toml', '--stdin-filename', name]
        if mode == 'check':
            command += ['--output-format', 'json']
        else:
            command += ['--check']
        done = subprocess.run(command, cwd=root, input=source.read_bytes(), capture_output=True, timeout=120)
        label = name.replace('/', '__')+'-'+mode
        for stream in ('stdout', 'stderr'):
            (out/(label+'.'+stream)).write_bytes(getattr(done, stream))
        rows.append({'label':label, 'command':command, 'input_sha256':sha(source), 'exit':done.returncode,
                     'stdout_sha256':sha(out/(label+'.stdout')), 'stderr_sha256':sha(out/(label+'.stderr'))})
command = [python, '-I', '-B', '-m', 'mypy', '--strict', '--follow-imports=silent', '--cache-dir', str(out/'mypy-cache')]
for name in candidate['paths']:
    command += ['--shadow-file', str(root/name), str(here/'source'/name)]
command += list(candidate['paths'])
done = subprocess.run(command, cwd=root, capture_output=True, timeout=300)
for stream in ('stdout', 'stderr'):
    (out/('mypy.'+stream)).write_bytes(getattr(done, stream))
rows.append({'label':'strict3-canonical-shadow', 'command':command, 'exit':done.returncode,
             'stdout_sha256':sha(out/'mypy.stdout'), 'stderr_sha256':sha(out/'mypy.stderr')})
receipt = out/'receipt.json'
receipt.write_text(json.dumps({'checks':rows, 'candidate_sha256':sha(here/'candidate.json'),
    'all_pass': all(row['exit'] == 0 for row in rows),
    'prior_diagnostic': 'Direct .cache-path Ruff invocation reported195 namespace/per-file-context diagnostics because package markers/rules use canonical paths. That invocation was not a valid source result; no ignore/source/test change made. This check supplies original logical paths and exact candidate bytes.'}, indent=2)+'\n', encoding='utf-8')
print(json.dumps({'receipt':str(receipt),'sha256':sha(receipt),'exits':[(r['label'],r['exit']) for r in rows]}))
for row in rows:
    if row['exit']:
        stem = 'mypy' if row['label'].startswith('strict') else row['label']
        print((out/(stem+'.stdout')).read_text(encoding='utf-8')[:4500])
        print((out/(stem+'.stderr')).read_text(encoding='utf-8')[:1000])
raise SystemExit(int(any(row['exit'] for row in rows)))
