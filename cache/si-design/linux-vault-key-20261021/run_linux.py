"""Snapshot own prototype and run the existing immutable development image offline."""

import hashlib
import json
from pathlib import Path
import shutil
import subprocess
import sys
import time
import uuid

here = Path(__file__).resolve().parent
repo = here.parents[2]
source = here / 'source'
image = 'sha256:b04f04597a1f5fc35beac8ef4b61a2d8080135fdaf3740d476cf50b22d3c70ba'
support = {'src/trader_safebox/__init__.py': repo / 'src/trader_safebox/__init__.py',
           'pyproject.toml': repo / 'pyproject.toml'}
for relative, origin in support.items():
    target = source / relative
    if not target.exists():
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(origin.read_bytes())
    assert target.read_bytes() == origin.read_bytes()
runs = here / 'runs'
runs.mkdir(exist_ok=True)
run = runs / ('run' + str(len(list(runs.iterdir())) + 1).zfill(4))
run.mkdir()
snapshot = run / 'source'
shutil.copytree(source, snapshot)
pins = {p.relative_to(snapshot).as_posix(): hashlib.sha256(p.read_bytes()).hexdigest()
        for p in sorted(snapshot.rglob('*')) if p.is_file()}
(run / 'pins.json').write_text(json.dumps(pins, indent=2) + '\n')
shutil.copyfile(here / 'run_inner.py', run / 'run_inner.py')
shutil.copyfile(here / 'pytest.ini', run / 'pytest.ini')
results = []
jobs = [('statics', ['statics'], '1'),
        ('pytest-B', ['pytest', 'B'], '1'),
        ('pytest-A', ['pytest', 'A'], '0')]
if sys.argv[1:] == ['--statics-only']:
    jobs = jobs[:1]
for label, arguments, utf8 in jobs:
    name = 'si3-key-prototype-' + uuid.uuid4().hex[:12]
    argv = ['docker', 'run', '--rm', '--pull=never', '--name', name,
            '--label', 'codex.task=si3-key-prototype-01a16039',
            '--platform', 'linux/amd64', '--network', 'none', '--read-only',
            '--memory', '512m', '--user', '1000:1000', '--cap-drop', 'ALL',
            '--security-opt', 'no-new-privileges',
            '--tmpfs', '/tmp:rw,exec,mode=1777,size=268435456',
            '--mount', 'type=bind,source=' + str(snapshot) + ',target=/prototype,readonly',
            '--mount', 'type=bind,source=' + str(run) + ',target=/control,readonly',
            '--workdir', '/prototype', '--env', 'LC_ALL=' + ('C' if utf8 == '0' else 'C.UTF-8'),
            '--entrypoint', '/opt/venv/bin/python', image,
            '-I', '-B', '-X', 'utf8=' + utf8, '/control/run_inner.py', *arguments]
    started = time.monotonic()
    try:
        done = subprocess.run(argv, capture_output=True, text=True, encoding='utf-8',
                              errors='backslashreplace', timeout=120, check=False)
    except subprocess.TimeoutExpired:
        owned = json.loads(subprocess.check_output(['docker', 'inspect', name]))[0]
        assert owned['Config']['Labels']['codex.task'] == 'si3-key-prototype-01a16039'
        assert owned['Image'] == image
        subprocess.run(['docker', 'rm', '-f', owned['Id']], capture_output=True,
                       check=True, timeout=15)
        raise
    (run / (label + '.stdout.txt')).write_text(done.stdout, encoding='utf-8')
    (run / (label + '.stderr.txt')).write_text(done.stderr, encoding='utf-8')
    row = {'label': label, 'command': argv, 'exit': done.returncode,
           'seconds': round(time.monotonic() - started, 3),
           'stdout_sha256': hashlib.sha256(done.stdout.encode()).hexdigest(),
           'stderr_sha256': hashlib.sha256(done.stderr.encode()).hexdigest()}
    for line in done.stdout.splitlines():
        if line.startswith('SI3-KEY-PROTOTYPE-RESULT '):
            row['proof'] = json.loads(line.split(' ', 1)[1])
    results.append(row)
    print(label, done.returncode, row['seconds'])
after = {p.relative_to(snapshot).as_posix(): hashlib.sha256(p.read_bytes()).hexdigest()
         for p in sorted(snapshot.rglob('*')) if p.is_file()}
assert pins == after
receipt = {'image': image, 'source_before': pins, 'source_after': after,
           'network': 'none', 'account_mounts': False, 'root_repo_mount': False,
           'scope': 'CACHE ONLY tvk1 key-envelope, not full SI3/L6/mail acceptance',
           'results': results}
(run / 'receipt.json').write_text(json.dumps(receipt, indent=2) + '\n')
print('receipt', str(run / 'receipt.json'))
raise SystemExit(int(any(row['exit'] != 0 for row in results)))
