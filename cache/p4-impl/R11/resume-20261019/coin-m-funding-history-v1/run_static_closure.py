"""Private byte-pinned original import closure for static analysis, without product execution."""
import ast
from collections import deque
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys

ROOT = Path('C:/Users/NSDAA/CRYPTO')
HERE = Path(__file__).resolve().parent
CANDIDATE = HERE / sys.argv[1]
OUT = HERE / sys.argv[2]
assert not OUT.exists()
OUT.mkdir()
WORK = OUT / 'closure'
sha = lambda raw: hashlib.sha256(raw).hexdigest()
targets = sorted(p.relative_to(CANDIDATE).as_posix() for p in CANDIDATE.rglob('*.py'))
queue = deque(targets)
pins = {}
candidate_pins = {}

def module_paths(module):
    base = 'src/' if module.split('.')[0].startswith('trader') else ''
    name = base + module.replace('.', '/')
    return (name + '.py', name + '/__init__.py')

while queue:
    relative = queue.popleft()
    if relative in pins:
        continue
    offered = CANDIDATE / relative
    original = ROOT / relative
    if offered.is_file():
        raw = offered.read_bytes()
        candidate_pins[relative] = sha(raw)
    elif original.is_file():
        raw = original.read_bytes()
    else:
        continue
    pins[relative] = {'sha256': sha(raw), 'candidate': offered.is_file(),
                      'actual_preimage': sha(original.read_bytes()) if original.is_file() else None}
    dest = WORK / relative
    dest.parent.mkdir(parents=True, exist_ok=True)
    dest.write_bytes(raw)
    parts = Path(relative).parts
    for index in range(1, len(parts)):
        parent = Path(*parts[:index]) / '__init__.py'
        if (ROOT / parent).is_file():
            queue.append(parent.as_posix())
    tree = ast.parse(raw, filename=relative)
    modules = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            modules.extend(alias.name for alias in node.names)
        elif isinstance(node, ast.ImportFrom) and node.level == 0 and node.module:
            modules.append(node.module)
            modules.extend(node.module + '.' + alias.name for alias in node.names)
    for module in modules:
        if module.split('.')[0] == 'tests' or module.split('.')[0].startswith('trader'):
            queue.extend(module_paths(module))

raw_config = (ROOT / 'pyproject.toml').read_bytes()
(WORK / 'pyproject.toml').write_bytes(raw_config)
command = [str(ROOT / '.venv/Scripts/python.exe'), '-I', '-B', '-m', 'mypy', '--strict',
           '--follow-imports=silent', '--cache-dir', str(OUT / 'mypy-cache'), *targets]
done = subprocess.run(command, cwd=WORK, capture_output=True, timeout=300,
                      env={**os.environ, 'PYTHONDONTWRITEBYTECODE': '1'})
(OUT / 'stdout.txt').write_bytes(done.stdout)
(OUT / 'stderr.txt').write_bytes(done.stderr)
assert not any(p.suffix == '.pyc' for p in WORK.rglob('*'))
for relative, record in pins.items():
    assert sha((WORK / relative).read_bytes()) == record['sha256']
    if record['actual_preimage'] is not None:
        assert sha((ROOT / relative).read_bytes()) == record['actual_preimage']
for relative, expected in candidate_pins.items():
    assert sha((CANDIDATE / relative).read_bytes()) == expected
receipt = {'kind': 'strict9_private_original_import_closure_no_product_import', 'command': command,
           'cwd': str(WORK), 'exit': done.returncode, 'pins': pins,
           'candidate': candidate_pins, 'pyproject_sha256': sha(raw_config),
           'stdout_sha256': sha(done.stdout), 'stderr_sha256': sha(done.stderr),
           'helper_sha256': sha(Path(__file__).read_bytes()), 'functional_runtime': False}
(OUT / 'receipt.json').write_bytes((json.dumps(receipt, indent=2) + '\n').encode())
print(done.stdout.decode('utf-8', errors='backslashreplace'))
print(done.stderr.decode('utf-8', errors='backslashreplace'))
print(json.dumps({'exit': done.returncode, 'closure_files': len(pins), 'receipt': str(OUT/'receipt.json')}))
