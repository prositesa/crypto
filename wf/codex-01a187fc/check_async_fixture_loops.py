"""Cheap AST check: async scope calling a synchronous asyncio.run fixture.

No test/product imports, Docker or native work. Resolve direct imported helpers
against the explicit task tree, not the canonical editable development package.
"""
from pathlib import Path
import argparse
import ast
import subprocess


def scoped_calls(node):
    for child in ast.iter_child_nodes(node):
        if isinstance(child, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef, ast.Lambda)):
            continue
        if isinstance(child, ast.Call):
            yield child
        yield from scoped_calls(child)


def helpers(tree):
    return {node.name: node for node in tree.body if isinstance(node, ast.FunctionDef)}


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('worktree')
    parser.add_argument('files', nargs='+')
    parser.add_argument('--revision')
    args = parser.parse_args()
    root = Path(args.worktree).resolve()
    failed = []
    for relative in args.files:
        if args.revision:
            body = subprocess.check_output(['git', 'show', args.revision + ':' + relative], cwd=root).decode('utf-8')
        else:
            body = (root / relative).read_text(encoding='utf-8')
        tree = ast.parse(body)
        known = helpers(tree)
        for imported in tree.body:
            if isinstance(imported, ast.ImportFrom) and imported.module and imported.level == 0:
                module = Path(*imported.module.split('.')).with_suffix('.py')
                candidates = (root / module, root / 'src' / module)
                existing = next((path for path in candidates if path.is_file()), None)
                if existing is not None:
                    definitions = helpers(ast.parse(existing.read_text(encoding='utf-8')))
                    for alias in imported.names:
                        if alias.name in definitions:
                            known[alias.asname or alias.name] = definitions[alias.name]
        for scope in ast.walk(tree):
            if not isinstance(scope, ast.AsyncFunctionDef):
                continue
            for call in scoped_calls(scope):
                helper = known.get(call.func.id) if isinstance(call.func, ast.Name) else None
                run_calls = scoped_calls(helper) if helper is not None else (call,)
                if any(isinstance(item.func, ast.Attribute) and item.func.attr == 'run'
                    and isinstance(item.func.value, ast.Name) and item.func.value.id == 'asyncio'
                    for item in run_calls):
                    failed.append(f'{relative}:{call.lineno}: async {scope.name} calls synchronous asyncio.run helper')
    if failed:
        print('\n'.join(failed))
        return 1
    print('Async fixture loop AST check GREEN (no test/product imports or native execution)')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
