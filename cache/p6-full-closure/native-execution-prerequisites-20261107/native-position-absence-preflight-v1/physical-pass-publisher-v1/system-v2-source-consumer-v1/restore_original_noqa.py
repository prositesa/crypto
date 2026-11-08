from __future__ import annotations

import ast
import hashlib
import io
import json
import tokenize
from pathlib import Path

WT = Path('C:/Users/NSDAA/CRYPTO/.claude/worktrees/p5-native-reconciliation-runtime')
Q = Path(__file__).parent
before = Q / 'b2-source-before-92'
evidence = Q / 'b2-checks/selected-ruf100-correction'
evidence.mkdir(exist_ok=True)


def scopes(tree: ast.AST) -> dict[tuple[str, ...], ast.AST]:
    result = {}

    def visit(node: ast.AST, path: tuple[str, ...]) -> None:
        for child in ast.iter_child_nodes(node):
            next_path = path
            if isinstance(child, (ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef)):
                next_path = (*path, child.name)
                result[next_path] = child
            visit(child, next_path)

    visit(tree, ())
    return result


reports = []
for relative in ['src/trader/store/repos/recon_runtime.py', 'src/trader/sys/service/recon_runtime.py']:
    path = WT / relative
    old = (before / relative).read_text(encoding='utf-8')
    current = path.read_text(encoding='utf-8')
    backup = evidence / ('store.py' if '/store/' in relative else 'source.py')
    assert not backup.exists(), 'Preserve original preparation failure once, never overwrite it'
    backup.write_bytes(path.read_bytes())
    old_scopes, current_scopes = scopes(ast.parse(old)), scopes(ast.parse(current))
    lines, original_lines = current.splitlines(), old.splitlines()
    restored, unresolved = 0, []
    for token in tokenize.generate_tokens(io.StringIO(old).readline):
        if token.type != tokenize.COMMENT or 'noqa' not in token.string:
            continue
        old_line, column = token.start
        code = original_lines[old_line - 1][:column].rstrip()
        if not code.strip():
            if token.string not in current:
                assert token.string.startswith('# ruff: noqa:'), token.string
                at = next(i for i, line in enumerate(lines) if line.startswith('from __future__ import'))
                lines.insert(at, token.string)
                restored += 1
            continue
        containing = [(name, node) for name, node in old_scopes.items()
                      if node.lineno <= old_line <= node.end_lineno]
        scope = max(containing, key=lambda item: len(item[0]))[0] if containing else ()
        candidates = [i for i, line in enumerate(lines) if line.rstrip() == code]
        if scope and scope in current_scopes:
            # Reparse because inserted/restored lines can shift the original positions.
            current_node = scopes(ast.parse('\n'.join(lines) + '\n'))[scope]
            candidates = [i for i in candidates if current_node.lineno <= i + 1 <= current_node.end_lineno]
        if len(candidates) != 1:
            if not any(token.string in line and line.split('#', 1)[0].rstrip() == code for line in lines):
                unresolved.append({'old_line': old_line, 'scope': scope, 'code': code, 'comment': token.string, 'matches': len(candidates)})
            continue
        at = candidates[0]
        lines[at] = code + '  ' + token.string
        restored += 1
    corrected = '\n'.join(lines) + '\n'
    assert ast.dump(ast.parse(corrected), include_attributes=False) == ast.dump(ast.parse(current), include_attributes=False), 'Only comments may change'
    path.write_text(corrected, encoding='utf-8', newline='\n')
    reports.append({'path': relative, 'restored_comments': restored, 'unresolved': unresolved,
                    'failed_preparation_sha256': hashlib.sha256(backup.read_bytes()).hexdigest(),
                    'whole_current_product_ast_exact_during_comment_restore': True})
target = evidence / 'RESTORE_PROOF.json'
target.write_text(json.dumps(reports, indent=2) + '\n', encoding='utf-8')
print(json.dumps(reports, indent=2))
raise SystemExit(any(report['unresolved'] for report in reports))
