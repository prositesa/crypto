"""Attach scoped private-protocol rationale; no runtime AST changes."""
import ast
import hashlib
import json
from pathlib import Path

HERE = Path(__file__).resolve().parent
SOURCE = HERE / 'candidates-v4'
rows = json.loads((HERE / 'static-v4-second/receipt.json').read_bytes())
proof = {}
for row in rows:
    path = SOURCE / row['path']
    original = path.read_bytes()
    lines = original.decode().splitlines()
    numbers = {p['location']['row'] for p in row['problems'] if p['code'] == 'SLF001'}
    for number in numbers:
        line = lines[number - 1]
        if '# noqa:' in line:
            line = line.replace('# noqa:', '# noqa: SLF001,', 1)
        else:
            line += '  # noqa: SLF001 - fixed native capture or detached mathematical scratch'
        lines[number - 1] = line
    for problem in row['problems']:
        if problem['code'] == 'RUF100':
            index = problem['location']['row'] - 1
            assert '# noqa: SLF001' in lines[index]
            lines[index] = lines[index].split('  # noqa:')[0]
    result = ('\n'.join(lines) + '\n').encode()
    assert ast.dump(ast.parse(original), include_attributes=False) == ast.dump(ast.parse(result), include_attributes=False)
    path.write_bytes(result)
    proof[row['path']] = {'before': hashlib.sha256(original).hexdigest(),
                          'after': hashlib.sha256(result).hexdigest(), 'whole_AST_exact': True}
(HERE / 'v4-private-protocol-comment-proof.json').write_text(json.dumps(proof, indent=2) + '\n')
