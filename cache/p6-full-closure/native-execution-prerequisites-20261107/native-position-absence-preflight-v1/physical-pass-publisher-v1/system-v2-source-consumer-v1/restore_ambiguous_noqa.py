from __future__ import annotations

import ast
import hashlib
import json
from pathlib import Path

Q = Path(__file__).parent
WT = Path('C:/Users/NSDAA/CRYPTO/.claude/worktrees/p5-native-reconciliation-runtime')
proof_path = Q / 'b2-checks/selected-ruf100-correction/RESTORE_PROOF.json'
reports = json.loads(proof_path.read_text(encoding='utf-8'))
report = reports[1]
path = WT / report['path']
old = (Q / 'b2-source-before-92' / report['path']).read_text(encoding='utf-8')
current = path.read_text(encoding='utf-8')
old_tree, current_tree = ast.parse(old), ast.parse(current)
old_class = next(n for n in old_tree.body if isinstance(n, ast.ClassDef) and n.name == 'NativeLocalStateSource')
new_class = next(n for n in current_tree.body if isinstance(n, ast.ClassDef) and n.name == 'NativeLocalStateSource')
original_lines, lines = old.splitlines(), current.splitlines()
restored = []
for finding in report['unresolved']:
    name = finding['scope'][-1]
    before = next(n for n in old_class.body if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef)) and n.name == name)
    after = next(n for n in new_class.body if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef)) and n.name == name)
    assert ast.dump(before, include_attributes=False) == ast.dump(after, include_attributes=False), name
    code = finding['code']
    old_matches = [i for i in range(before.lineno - 1, before.end_lineno) if original_lines[i].split('#', 1)[0].rstrip() == code]
    new_matches = [i for i in range(after.lineno - 1, after.end_lineno) if lines[i].split('#', 1)[0].rstrip() == code]
    assert len(old_matches) == len(new_matches), name
    ordinal = old_matches.index(finding['old_line'] - 1)
    at = new_matches[ordinal]
    assert lines[at].rstrip() == code
    lines[at] = code + '  ' + finding['comment']
    restored.append({'method': name, 'original_line': finding['old_line'], 'identical_AST_occurrence': ordinal})
corrected = '\n'.join(lines) + '\n'
assert ast.dump(ast.parse(current), include_attributes=False) == ast.dump(ast.parse(corrected), include_attributes=False)
path.write_text(corrected, encoding='utf-8', newline='\n')
target = proof_path.parent / 'AMBIGUOUS_COMMENT_PROOF.json'
target.write_text(json.dumps({'whole_current_AST_held': True, 'exact_original_method_AST_anchors': restored}, indent=2) + '\n', encoding='utf-8')
print('Restored5 exact occurrence comments under independently identical original method ASTs; current wholeAST held.')
print('SHA256', hashlib.sha256(target.read_bytes()).hexdigest())
