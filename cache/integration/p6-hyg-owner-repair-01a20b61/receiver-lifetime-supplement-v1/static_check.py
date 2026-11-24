"""Read/parse/lint/type-check CACHE bytes only; no product imports or tests."""
from pathlib import Path
import ast
import hashlib
import json
import subprocess

area = Path(__file__).resolve().parent
base = area.parent / 'assembly-v1'
relative = 'tests/unit/service/test_native_paper_receiver_reads.py'
target = area / 'tree' / relative
record = json.loads((base / 'STATIC-v1.json').read_text())
ruff = 'C:/Users/NSDAA/CRYPTO/.venv/Scripts/ruff.exe'
context = Path(record['root']['context'])
if __import__('sys').argv[1:] == ['format']:
    result = subprocess.run([ruff, 'check', '--fix', '--stdin-filename', str(context/relative), '-'], cwd=context, input=target.read_bytes(), capture_output=True)
    (area/'initial-ruff-stderr.txt').write_bytes(result.stderr)
    (area/'initial-ruff-stdout.txt').write_bytes(result.stdout)
    print(json.dumps({'ruff_fix_exit': result.returncode, 'stderr': result.stderr.decode(errors='replace')[:1800]}))
    if result.returncode == 0:
        target.write_bytes(result.stdout)
    result = subprocess.run([ruff, 'format', '--stdin-filename', str(context/relative), '-'], cwd=context, input=target.read_bytes(), capture_output=True)
    assert result.returncode == 0, result.stderr
    target.write_bytes(result.stdout)
    ast.parse(target.read_bytes(), filename=relative)
else:
    outcomes = {}
    for label in ('root', 'p5'):
        entry = record[label]
        ctx = Path(entry['context'])
        checks = []
        for kind, args in [('ruff', ['check']), ('format', ['format', '--check'])]:
            command = [ruff, *args, '--stdin-filename', str(ctx/relative), '-']
            result = subprocess.run(command, cwd=ctx, input=target.read_bytes(), capture_output=True)
            log = area/f'{label}-{kind}.txt'
            log.write_bytes(result.stdout+result.stderr)
            checks.append({'tool': kind, 'exit': result.returncode, 'log': str(log), 'command': command})
        command = entry['mypy']['command'][:]
        command[command.index('--cache-dir')+1] = str(area/f'{label}-mypy-cache')
        old = str(base/label/'tree'/relative)
        assert old in command, (label, old)
        command[command.index(old)] = str(target)
        result = subprocess.run(command, cwd=ctx, capture_output=True)
        log = area/f'{label}-mypy.txt'
        log.write_bytes(result.stdout+result.stderr)
        checks.append({'tool': 'normal-strict-mypy8-with-supplement1', 'exit': result.returncode, 'log': str(log), 'command': command})
        head = subprocess.check_output(['git', 'rev-parse', 'HEAD'], cwd=ctx).decode().strip()
        outcomes[label] = {'context': str(ctx), 'actual_context_head': head, 'checks': checks}
    result = {'runtime': 'UNRUN', 'AST1': 'GREEN', 'after_sha256': hashlib.sha256(target.read_bytes()).hexdigest(), 'contexts': outcomes}
    (area/'STATIC.json').write_text(json.dumps(result, indent=2, sort_keys=True)+'\n', encoding='utf-8')
    print(json.dumps({label: [(x['tool'],x['exit']) for x in v['checks']] for label,v in outcomes.items()}))
