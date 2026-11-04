from pathlib import Path
import ast
import hashlib
import json
import subprocess

root = Path('C:/Users/NSDAA/CRYPTO')
work = Path('C:/Users/NSDAA/.codex/worktrees/p5-audit-close/CRYPTO')
packet = root / '.cache/p6-full-closure/p5-native-ej-existing-20261104/baseline-v4'
def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()
def git(*args):
    return subprocess.check_output(['git', *args], cwd=work, encoding='utf-8').strip()
assert git('rev-parse', 'HEAD') == '34e2689d995c060984514900015e2f48960bfec7' and not git('status', '--porcelain')
ready = json.loads((packet / 'SOURCE_READY.json').read_text(encoding='utf-8'))
assert sha(packet / 'SOURCE_READY.json') == '1095339ce656f29b1a6f28a3832cbb37fc6f5b3db7efd7dc27f6cc016be0ddd1'
for name, expected in ready['pins'].items():
    assert sha(work / name) == expected, name
candidate = packet / 'test_safety_existing_race.py'
assert sha(candidate) == ready['sha256']
subprocess.run(['git', 'switch', '-c', 'codex/p5-safety-existing-race-baseline'], cwd=work, check=True)
name = 'tests/unit/service/test_safety_existing_race.py'
assert not (work / name).exists()
raw = candidate.read_bytes()
formatted = subprocess.run(['C:/Users/NSDAA/CRYPTO/.venv/Scripts/python.exe', '-I', '-m', 'ruff', 'format', '--no-cache', '--stdin-filename', name, '-'], cwd=work, input=raw, capture_output=True, check=True)
assert ast.dump(ast.parse(raw.decode('utf-8'))) == ast.dump(ast.parse(formatted.stdout.decode('utf-8')))
(work / name).write_bytes(formatted.stdout)
for base in (root, work):
    path = base / 'docs/HANDOFF.md'
    old = path.read_bytes()
    lines = old.decode('utf-8').splitlines()
    entry = '- **P5 E5 existing-only EJ race CAUSAL BASELINE (ROOT01a187fc / win-naji):** SAMEreview staticMAJORpreflight→normalEJcreation; actualnormal4ae/Safety34e unchanged. Added immutablev4/26d7 one realfile loss immediatelyafterpreflight/realclassconstructor; actualreturnedowners closed even expectedDIDNOTRAISE. RootnativebaselineNEXT (x86actualkernel qualifies; no ARMmask). Candidateexisting-onlyrepairdb10/201diff/staticGREEN cachedONLY, not adopted beforeactualRED. No sourceguard/oracle weakening; wholephaseOPEN.'
    found = False
    for index, line in enumerate(lines):
        if line.startswith('- **P5 E5 existing-only native EJ owner CLAIM'):
            lines[index] = entry
            found = True
    if not found:
        anchor = next(index for index, line in enumerate(lines) if line.startswith('## Now'))
        lines[anchor + 2:anchor + 2] = [entry, '']
    assert path.read_bytes() == old
    path.write_bytes(('\n'.join(lines) + '\n').encode('utf-8'))
    names = ['docs/HANDOFF.md'] + ([name] if base == work else [])
    subprocess.run(['git', 'add', *names], cwd=base, check=True)
    subprocess.run(['git', 'commit', '-m', 'test: preserve real current journal disappearance baseline' if base == work else 'docs: record actual journal race causal control scope'], cwd=base, check=True)
head = git('rev-parse', 'HEAD')
(packet / 'ROOT-COMMITTED.json').write_text(json.dumps({'head': head, 'original_kernel_and_EJ_held': True, 'test': sha(work / name), 'native': 'NEXT', 'ready': False}, indent=2) + '\n', encoding='utf-8')
print(head)
