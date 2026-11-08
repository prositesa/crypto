import ast
import hashlib
import json
from pathlib import Path

ROOT = Path('C:/Users/NSDAA/CRYPTO')
P = Path(__file__).parent.parent
path = ROOT / '.claude/worktrees/p5-native-reconciliation-runtime/src/trader/sys/service/recon_runtime.py'
current = path.read_text(encoding='utf-8')
(P / 'ABSENCE_NOQA_PREP_BROKEN.txt').write_bytes(path.read_bytes())
old = (P / 'ABSENCE_RETIRE_PREP_BROKEN.txt').read_text(encoding='utf-8')

def scopes(tree):
    found = []
    def visit(node, parent):
        if isinstance(node, ast.ClassDef | ast.FunctionDef | ast.AsyncFunctionDef):
            parent = (*parent, node.name)
            found.append((node.lineno, node.end_lineno, parent))
        for child in ast.iter_child_nodes(node):
            visit(child, parent)
    visit(tree, ())
    return found

oldscopes, newscopes = scopes(ast.parse(old)), scopes(ast.parse(current))
def owner(rows, line):
    matching = [row for row in rows if row[0] <= line <= row[1]]
    return max(matching, key=lambda row: len(row[2]))[2] if matching else ()

lines = current.splitlines()
restored, unmatched = [], []
for line_number, line in enumerate(old.splitlines(), 1):
    if '# noqa:' not in line:
        continue
    code, directive = line.split('# noqa:', 1)
    scope = owner(oldscopes, line_number)
    matches = [i for i, text in enumerate(lines) if text.split('# noqa:', 1)[0].rstrip() == code.rstrip() and owner(newscopes, i + 1) == scope]
    if len(matches) != 1:
        unmatched.append({'line': line_number, 'scope': scope, 'code': code.rstrip(), 'matches': len(matches)})
        continue
    at = matches[0]
    if '# noqa:' not in lines[at]:
        lines[at] = lines[at].rstrip() + '  # noqa:' + directive
        restored.append({'line': at + 1, 'scope': scope})
header = next(line for line in old.splitlines() if line.startswith('# ruff: noqa: SLF001'))
text = '\n'.join(lines) + '\n'
if header not in text:
    text = text.replace('from __future__ import annotations', header + '\nfrom __future__ import annotations', 1)
assert ast.dump(ast.parse(current), include_attributes=False) == ast.dump(ast.parse(text), include_attributes=False)
path.write_text(text, encoding='utf-8', newline='\n')
report = {'grade': 'STATIC_TOOL_SELECTION_PREPARATION_ERROR_NOT_PRODUCT_OR_NATIVE_FAILURE', 'broken_sha256': hashlib.sha256((P / 'ABSENCE_NOQA_PREP_BROKEN.txt').read_bytes()).hexdigest(), 'cause': 'Ruff --select I,F401,RUF100 --fix judged all other-code existing suppressions unused and removed67 directives. Restore original scoped directives/header from saved author preformat bytes before full validation. Future format-only import fixes must not run narrowed RUF100.', 'restored': restored, 'unmatched': unmatched, 'restoration_code_AST_exact': True}
(P / 'ABSENCE_NOQA_PREP.json').write_text(json.dumps(report, indent=2) + '\n', encoding='utf-8', newline='\n')
print('restored', len(restored), 'unmatched', len(unmatched))
print(json.dumps(unmatched))
