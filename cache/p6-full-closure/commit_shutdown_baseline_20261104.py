from pathlib import Path
import ast
import hashlib
import json
import subprocess

root = Path('C:/Users/NSDAA/CRYPTO')
work = Path('C:/Users/NSDAA/.codex/worktrees/p5-admin-composition/CRYPTO')
packet = root / '.cache/p6-full-closure/p5-safety-admin-binding-20261104'
baseline = packet / 'shutdown-deadline-baseline-v1'
def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()
assert sha(baseline / 'SOURCE_READY.json') == '71942909891f9f2fd18204e0670c0432dc0909ef482cb375859c3d9487282bb7'
assert sha(work / 'src/trader/sys/service/server.py') == 'f89d7efe3fbc658b8937f396c105075f81d71aaaf6ed9dcde9d7ad04c78f6484'
static = json.loads((packet / 'ROOT-ACTUAL-STATIC.json').read_text(encoding='utf-8'))
assert static['all_green']
for name, expected in static['files'].items():
    assert sha(work / name) == expected
ready = json.loads((baseline / 'SOURCE_READY.json').read_text(encoding='utf-8'))
name = ready['file']
candidate = baseline / 'files' / name
assert sha(candidate) == ready['source_sha256'] and not (work / name).exists()
before = candidate.read_bytes()
formatted = subprocess.run(['C:/Users/NSDAA/CRYPTO/.venv/Scripts/python.exe', '-I', '-m', 'ruff', 'format', '--no-cache', '--stdin-filename', name, '-'], cwd=work, input=before, capture_output=True, check=True)
assert ast.dump(ast.parse(before.decode('utf-8'))) == ast.dump(ast.parse(formatted.stdout.decode('utf-8')))
(work / name).write_bytes(formatted.stdout)
for base in (root, work):
    path = base / 'docs/HANDOFF.md'
    old = path.read_bytes()
    lines = old.decode('utf-8').splitlines()
    entry = '- **P5 E17 actual safety/Admin binding CURRENT RED REVIEW (ROOT01a187fc / win-naji):** Adoptedf1c/5actualfiles/static3GREEN; sameStore+settings/fixedopenexisting/actualAuthorityread/serverownedclose. SAMEreviewMAJOR: unboundedshieldloop suppresses existing shutdown_timeout_s; NOTREADY. Addedimmutable719429 ONE actualconfigureddeadline control preservingall8oldnewcases/oracles; nativecausalbaselineNEXT. Rootwillseparate genuine CoreServer shutdownowner goal from Adminbinding beforefinalCORE400, no testcuts. Safety34eARMparentrefusal and existing-onlyEJrace remainseparateOPEN dependencies; wholephaseOPEN.'
    found = False
    for index, line in enumerate(lines):
        if line.startswith('- **P5 E17 actual safety/Admin service binding CLAIM'):
            lines[index] = entry
            found = True
    if not found:
        anchor = next(index for index, line in enumerate(lines) if line.startswith('## Now'))
        lines[anchor + 2:anchor + 2] = [entry, '']
    assert path.read_bytes() == old
    path.write_bytes(('\n'.join(lines) + '\n').encode('utf-8'))
    names = ['docs/HANDOFF.md'] + ([*static['files'], name] if base == work else [])
    subprocess.run(['git', 'add', *names], cwd=base, check=True)
    subprocess.run(['git', 'commit', '-m', 'wip: preserve actual admin binding and shutdown deadline control' if base == work else 'docs: record blocking shutdown review and causal control'], cwd=base, check=True)
head = subprocess.check_output(['git', 'rev-parse', 'HEAD'], cwd=work, text=True).strip()
(baseline / 'ROOT-COMMITTED.json').write_text(json.dumps({'head': head, 'source_server': sha(work / 'src/trader/sys/service/server.py'), 'test': sha(work / name), 'review': 'MAJOR_OPEN', 'native': 'NEXT', 'ready': False}, indent=2) + '\n', encoding='utf-8')
print(head)
