"""Static preparation only: no product import, test execution or container."""
from __future__ import annotations

import hashlib
import json
import subprocess
import sys
from pathlib import Path

W = Path('C:/Users/NSDAA/CRYPTO/.claude/worktrees/p5-native-paper-protection')
E = Path(__file__).parent
PY = 'C:/Users/NSDAA/CRYPTO/.venv/Scripts/python.exe'
OWNED = (
    'src/trader/store/repos/paper_protection.py',
    'src/trader/sys/service/paper_protection_records.py',
    'src/trader/risk/paper_protection.py',
    'src/trader/sys/service/paper_protection_source.py',
    'src/trader_domain/paper_protection.py',
    'src/trader/sys/service/paper_protection.py',
    'src/trader/adapters/paper/venue.py',
    'tests/unit/service/test_native_paper_protection.py',
    'src/trader/store/connection.py',
    'src/trader/store/runtime.py',
    'src/trader/admin/ctl/market_wiring.py',
    'src/trader/admin/ctl/market_real_wiring.py',
    'tests/unit/store/test_single_writer.py',
)
LEASED = (
    'src/trader/risk/native_paper.py',
    'src/trader/store/repos/paper.py',
    'src/trader/store/repos/paper_risk.py',
    'src/trader/sys/service/paper_financial_source.py',
    'src/trader/sys/service/paper_runtime.py',
    'src/trader/sys/service/paper_service.py',
)

def main() -> int:
    tool, label = sys.argv[1:]
    shadows = [E / 'integration-shadows' / p for p in LEASED]
    files = [W / p for p in OWNED] + shadows
    before = {str(p): hashlib.sha256(p.read_bytes()).hexdigest() for p in files}
    if tool == 'mypy':
        command = [PY, '-I', '-B', '-m', 'mypy']
        for path, shadow in zip(LEASED, shadows, strict=True):
            command += ['--shadow-file', path, str(shadow)]
        command += list(OWNED) + list(LEASED)
    elif tool in ('ruff', 'format', 'imports'):
        commands = []
        output = bytearray()
        status = 0
        for logical, physical in zip(OWNED + LEASED, files, strict=True):
            command = [PY, '-I', '-B', '-m', 'ruff',
                       'format' if tool == 'format' else 'check',
                       '--config', str(W / 'pyproject.toml'),
                       '--stdin-filename', logical]
            if tool == 'imports':
                command += ['--select', 'I,F401', '--fix']
            command += ['-']
            commands.append(command)
            result = subprocess.run(command, cwd=W, input=physical.read_bytes(), capture_output=True)
            status = status or result.returncode
            if tool in ('imports', 'format') and result.returncode == 0:
                physical.write_bytes(result.stdout)
                output.extend(result.stderr)
            else:
                output.extend(result.stdout + result.stderr)
        after = {str(p): hashlib.sha256(p.read_bytes()).hexdigest() for p in files}
        (E / f'PREP_{label}_{tool}.txt').write_bytes(output)
        (E / f'PREP_{label}_{tool}.json').write_text(json.dumps({
            'commands': commands, 'exit': status, 'before': before, 'after': after,
            'unchanged': before == after, 'qualification': 'STATIC_PREPARATION_ONLY',
        }, indent=2)+'\n', encoding='utf-8')
        print(output.decode('utf-8'))
        return status or (0 if before == after or tool in ('format', 'imports') else 1)
    else:
        raise ValueError(tool)
    result = subprocess.run(command, cwd=W, capture_output=True)
    (E / f'PREP_{label}_{tool}.txt').write_bytes(result.stdout + result.stderr)
    after = {str(p): hashlib.sha256(p.read_bytes()).hexdigest() for p in files}
    proof = {'tool': tool, 'command': command, 'exit': result.returncode,
             'before': before, 'after': after, 'unchanged': before == after,
             'qualification': 'STATIC_PREPARATION_ONLY'}
    (E / f'PREP_{label}_{tool}.json').write_text(json.dumps(proof, indent=2)+'\n', encoding='utf-8')
    print((result.stdout + result.stderr).decode('utf-8'))
    return result.returncode or (0 if before == after or tool in ('format', 'imports') else 1)

if __name__ == '__main__':
    raise SystemExit(main())
