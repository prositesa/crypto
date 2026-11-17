"""AST-only check for self-derived expected values in tests; never imports product code.

Fail closed on added direct subject-constant or private numeric-helper uses in fixture,
parametrize and comparison positions unless an independent equality pin exists. Class/enum
member identities and ordinary calls to the subject are not value oracles. This narrow guard
supplements review; it does not claim to prove every dynamically constructed oracle.
"""
import ast
import re
from pathlib import Path

PROJECT_ROOTS = {"scripts", "deploy", "trader", "trader_domain", "trader_harness", "trader_safebox"}
UPPER = re.compile(r"^[A-Z][A-Z0-9_]*$")
WRAPPERS = {"bytes", "bytearray", "range"}


def findings(source, path, added=None, read_module=None):
    tree = ast.parse(source)
    aliases = {}
    definitions = {}
    for node in tree.body:
        if isinstance(node, (ast.Assign, ast.AnnAssign)):
            targets = node.targets if isinstance(node, ast.Assign) else [node.target]
            for target in targets:
                if isinstance(target, ast.Name):
                    definitions[target.id] = node.value
        if isinstance(node, ast.Import):
            for item in node.names:
                if item.name.split('.')[0] in PROJECT_ROOTS:
                    aliases[item.asname or item.name.split('.')[0]] = (item.name, None)
        elif isinstance(node, ast.ImportFrom) and not node.level and node.module:
            if node.module.split('.')[0] in PROJECT_ROOTS:
                for item in node.names:
                    aliases[item.asname or item.name] = (node.module, item.name)
    classes = set()
    modules = set()
    for alias, (module, member) in aliases.items():
        if member is None:
            modules.add(alias)
            continue
        if read_module:
            direct = read_module(module)
            if direct:
                parsed = ast.parse(direct)
                if any(isinstance(n, ast.ClassDef) and n.name == member for n in parsed.body):
                    classes.add(alias)
            if read_module(module + '.' + member):
                modules.add(alias)
        elif not UPPER.fullmatch(member):
            modules.add(alias)
    parents = {child: parent for parent in ast.walk(tree) for child in ast.iter_child_nodes(parent)}

    def key(node):
        if isinstance(node, ast.Name) and node.id in aliases:
            _, member = aliases[node.id]
            if member and UPPER.fullmatch(member) and node.id not in classes:
                return node.id
        if isinstance(node, ast.Attribute) and isinstance(node.value, ast.Name):
            if node.value.id in modules and UPPER.fullmatch(node.attr):
                return node.value.id + '.' + node.attr
        return None

    def independent(node, seen=frozenset()):
        if isinstance(node, ast.Constant):
            return True
        if isinstance(node, ast.Name):
            return node.id in definitions and node.id not in seen and independent(definitions[node.id], seen | {node.id})
        if isinstance(node, (ast.List, ast.Tuple, ast.Set)):
            return all(independent(x, seen) for x in node.elts)
        if isinstance(node, ast.Dict):
            return all(x is not None and independent(x, seen) for x in [*node.keys, *node.values])
        if isinstance(node, (ast.UnaryOp, ast.BinOp)):
            return all(independent(x, seen) for x in ast.iter_child_nodes(node) if isinstance(x, ast.expr))
        return False

    def paired(a, b):
        found = set()
        ka = key(a)
        if ka and independent(b):
            found.add(ka)
        if isinstance(a, (ast.List, ast.Tuple)) and isinstance(b, (ast.List, ast.Tuple)) and len(a.elts) == len(b.elts):
            for x, y in zip(a.elts, b.elts):
                found.update(paired(x, y))
        return found

    pinned = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Assert) and isinstance(node.test, ast.Compare):
            cmp = node.test
            if all(isinstance(op, ast.Eq) for op in cmp.ops):
                operands = [cmp.left, *cmp.comparators]
                for a in operands:
                    for b in operands:
                        if a is not b:
                            pinned.update(paired(a, b))
    results = []
    for node in ast.walk(tree):
        line = getattr(node, 'lineno', 0)
        if added is not None and line not in added:
            continue
        current = node
        ancestors = []
        while current in parents:
            current = parents[current]
            ancestors.append(current)
        if not any(isinstance(a, (ast.Assign, ast.AnnAssign, ast.Compare)) for a in ancestors):
            continue
        k = key(node)
        if k and k not in pinned:
            # Supplying a spec/constant as an actual subject input or a monkeypatch value is
            # not an expected-value comparison. Bare fixture/row assignments stay guarded.
            calls = [a for a in ancestors if isinstance(a, ast.Call)]
            if calls and not any(isinstance(a, ast.Compare) for a in ancestors):
                continue
            results.append(f'{path}:{line}: unpinned subject constant {k} in fixture/row/oracle')
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id in WRAPPERS:
            for child in node.args:
                if not isinstance(child, ast.Call) or not isinstance(child.func, ast.Attribute):
                    continue
                f = child.func
                if isinstance(f.value, ast.Name) and f.value.id in modules and f.attr.startswith('_'):
                    results.append(f'{path}:{line}: fixture size derives from subject helper {ast.unparse(f)}')
    return sorted(set(results))


def selfcheck():
    prefix = 'from scripts.deploy import example as subject\n'
    checks = {
        'direct': (prefix + 'rows = [subject.LIMIT]\n', True),
        'literal_pin': (prefix + 'assert subject.LIMIT == 3\nrows = [subject.LIMIT]\n', False),
        'wrapped_pin': (prefix + 'assert [subject.LIMIT] == [3]\nrows = [subject.LIMIT]\n', False),
        'chained_pin': (prefix + 'EXPECTED = 3\nassert subject.LIMIT == EXPECTED == 3\nrows = [subject.LIMIT]\n', False),
        'self_alias': (prefix + 'EXPECTED = subject.LIMIT\nassert subject.LIMIT == EXPECTED\n', True),
        'bare': ('from scripts.deploy.example import LIMIT\nrows = [LIMIT]\n', True),
        'function_size': (prefix + 'fixture = bytes(subject._bundle_limit())\n', True),
        'subject_call': (prefix + 'actual = subject.verify(path)\n', False),
        'added_only': (prefix + 'rows = [subject.LIMIT]\n', False),
        'class_identity': ('from trader_domain.codes import Reason\nassert actual is Reason.ERROR\n', False),
    }
    for name, (source, expected) in checks.items():
        got = findings(source, name, {1} if name == 'added_only' else None)
        if bool(got) != expected:
            raise AssertionError((name, got, expected))
    return len(checks)


if __name__ == '__main__':
    import sys
    if sys.argv[1:] == ['--selfcheck']:
        print('SELF-ORACLE STATIC SELFCHECK PASS', selfcheck())
    else:
        issues = [i for name in sys.argv[1:] for i in findings(Path(name).read_text(encoding='utf-8'), name)]
        print('\n'.join(issues))
        raise SystemExit(bool(issues))
