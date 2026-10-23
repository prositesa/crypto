"""Wrap only long seed literals, proving their AST values do not change."""

import ast
from pathlib import Path

path = Path('C:/Users/NSDAA/CRYPTO/.claude/worktrees/codex-kr1-risk/tests/architecture/test_risk_static.py')
original = path.read_text(encoding='utf-8')
result = []
for line in original.splitlines(keepends=True):
    if len(line.rstrip('\n')) > 100 and line.startswith('        "') and line.rstrip().endswith('",'):
        value = ast.literal_eval(line.strip().removesuffix(','))
        assert isinstance(value, str)
        result.append('        (\n')
        result.extend('            ' + repr(piece) + '\n' for piece in value.splitlines(keepends=True))
        result.append('        ),\n')
    else:
        result.append(line)
updated = ''.join(result)
assert ast.dump(ast.parse(original)) == ast.dump(ast.parse(updated))
path.write_text(updated, encoding='utf-8', newline='')
print('Seed AST unchanged; only literal wrapping changed.')
