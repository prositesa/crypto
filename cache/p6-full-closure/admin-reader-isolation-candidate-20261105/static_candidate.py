from pathlib import Path
import ast
import json
import os
import subprocess

root = Path('C:/Users/NSDAA/CRYPTO')
out = Path(__file__).parent
python = str(root / '.venv/Scripts/python.exe')
names = ['src/trader/store/reader_thread.py', 'src/trader/store/writer_thread.py', 'src/trader/store/connection.py', 'src/trader/store/audit_db.py', 'src/trader/store/repos/admin.py', 'src/trader/sys/service/admin_reads.py', 'tests/unit/service/test_admin_read_isolation.py']
results = []
for name in names:
    path = out / 'files' / name
    raw = path.read_bytes()
    saved = out / 'before-format' / name
    saved.parent.mkdir(parents=True, exist_ok=True)
    saved.write_bytes(raw)
    argv = [python, '-I', '-m', 'ruff', 'format', '--no-cache', '--config',
            str(root / 'pyproject.toml'), '--stdin-filename', str(root / name), '-']
    done = subprocess.run(argv, input=raw, capture_output=True, check=True)
    assert ast.dump(ast.parse(raw.decode('utf-8'))) == ast.dump(ast.parse(done.stdout.decode('utf-8')))
    path.write_bytes(done.stdout)
    for mode in [('check',), ('format', '--check')]:
        argv = [python, '-I', '-m', 'ruff', *mode, '--no-cache', '--config',
                str(root / 'pyproject.toml'), '--stdin-filename', str(root / name), '-']
        done = subprocess.run(argv, input=path.read_bytes(), capture_output=True, check=False)
        results.append({'file': name, 'mode': mode, 'exit': done.returncode,
                        'stdout': done.stdout.decode('utf-8'), 'stderr': done.stderr.decode('utf-8')})
(out / 'ruff-final.json').write_bytes((json.dumps(results, indent=2) + '\n').encode('utf-8'))
print(json.dumps(results))
if any(row['exit'] for row in results):
    raise SystemExit(1)
env = dict(os.environ)
env['MYPYPATH'] = ';'.join(str(x) for x in (out / 'files/src', out / 'files', root / 'src', root))
argv = [python, '-I', '-B', '-m', 'mypy', '--strict', '--explicit-package-bases',
        '--no-incremental', '--config-file', str(root / 'pyproject.toml'),
        '--cache-dir', str(out / 'mypy-cache-first')]
for name in names[:-1]:
    argv += ['--shadow-file', str(root / name), str(out / 'files' / name)]
argv += [str(out / 'files' / name) for name in names]
done = subprocess.run(argv, cwd=root, env=env, capture_output=True, text=True, encoding='utf-8', check=False)
(out / 'mypy-final.log').write_bytes((done.stdout + done.stderr).encode('utf-8'))
(out / 'mypy-final.json').write_bytes((json.dumps({'argv': argv, 'MYPYPATH': env['MYPYPATH'],
                                              'exit': done.returncode}, indent=2) + '\n').encode('utf-8'))
print(json.dumps({'mypy_exit': done.returncode, 'output': done.stdout + done.stderr}))
raise SystemExit(done.returncode)
