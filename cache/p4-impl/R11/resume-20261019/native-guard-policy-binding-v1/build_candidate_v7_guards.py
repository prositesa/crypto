"""Bounded cache corrections after the v6 raw static result; no runtime transfer."""
from pathlib import Path
import ast
import hashlib
import json

ROOT = Path('C:/Users/NSDAA/CRYPTO')
HERE = Path(__file__).resolve().parent
sha = lambda p: hashlib.sha256(p.read_bytes()).hexdigest()


def once(body, old, new):
    assert body.count(old) == 1, (old[:80], body.count(old))
    return body.replace(old, new)


def main():
    previous = HERE / 'candidate-bundle-v6-formatted.json'
    assert sha(previous) == '566e2c1036c725413d333aae51e6ad547d7ebe61ca69e4987fde4499321e7112'
    bundle = json.loads(previous.read_text())
    target_dir = HERE / 'candidates-v7'
    assert not target_dir.exists()
    bodies = {}
    for name, row in bundle['paths'].items():
        path = Path(row['candidate'])
        assert sha(path) == row['candidate_sha256']
        if row['actual_preimage_sha256']:
            assert sha(ROOT / name) == row['actual_preimage_sha256']
        bodies[name] = path.read_text()
    name = 'src/trader/risk/paper_guard.py'
    body = bodies[name]
    start = body.index('def _make_guard_evidence_visitor(')
    body = body[:start] + '''def _guard_commit_require_finite(value: object) -> None:
    if not cast("Decimal", value).is_finite():
        raise TypeError("guard commit retains only original finite Decimal leaves")


def _guard_commit_cutset_shape(cutset: object, raw: object) -> bool:
    if type(cutset) is not tuple or len(cutset) != _GUARD_COMMIT_CUTSET_PARTS:
        return False
    values = cast("tuple[object, ...]", cutset)
    owner, financial = values[6], values[7]
    return (
        type(owner) is tuple and len(owner) == _GUARD_COMMIT_OWNER_VALUES
        and owner[0] is raw and type(financial) is tuple
        and len(financial) == _GUARD_COMMIT_FINANCIAL_PARTS
        and type(financial[0]) is str and type(financial[1]) is int
    )


''' + body[start:]
    body = once(body, '    valid_keys = _guard_commit_evidence_keys\n    origin_kind, proxy', '    valid_keys, finite = _guard_commit_evidence_keys, _guard_commit_require_finite\n    origin_kind, proxy')
    body = once(body, '        elif kind is Decimal and not cast("Decimal", value).is_finite():\n            raise TypeError("guard commit retains only original finite Decimal leaves")', '        elif kind is Decimal:\n            finite(value)')
    start = body.index('    @_hold_owner_core\n    def _guard_current(')
    end = body.index('    @_hold_owner_core\n    def _check_guard_model(', start)
    current = body[start:end]
    current = once(current, '        state = _state', '        state, shape = _state, _guard_commit_cutset_shape')
    begin = current.index('        descriptor = vars(type(self)).get("__dict__")')
    finish = current.index('        repository, binding, prepared', begin)
    current = current[:begin] + '''        descriptor = vars(type(self)).get("__dict__")
        raw: object = None
        if type(descriptor) is GetSetDescriptorType:
            raw = descriptor.__get__(self, type(self))
        if (
            type(raw) is not dict or any(type(name) is not str for name in raw)
            or not core(self._core_guards) or not shape(cutset, raw)
            or not source_current(cutset)
        ):
            return False
''' + current[finish:]
    begin = current.index('            or type(cutset) is not tuple')
    finish = current.index('        ):\n            return False', begin)
    current = current[:begin] + current[finish:]
    begin = current.index('        if (\n            state(virtual) is not active')
    finish = current.index('        try:', begin)
    financial = current[begin:finish]
    financial = financial.replace('        if (\n', '        financial_changed = (\n', 1)
    financial = once(financial, '        ):\n            return False\n', '        )\n')
    current = current[:begin] + financial + current[finish:]
    current = once(current, '            return source_current(cutset) and cell[1]() is cutset', '            return not financial_changed and source_current(cutset) and cell[1]() is cutset')
    body = body[:start] + current + body[end:]
    start = body.index('    @_hold_owner_core\n    def _check_guard_model(')
    end = body.index('    @_hold_owner_core\n    def close(', start)
    checker = body[start:end]
    checker = once(checker, '        current_reason, read_cell = _current_reason, _GUARD_COMMIT_READ_CELL', '        current_reason, read_cell = _current_reason, _GUARD_COMMIT_READ_CELL\n        shape, source_current = _guard_commit_cutset_shape, _GUARD_COMMIT_SOURCE_CURRENT')
    begin = checker.index('        cell = read_cell(self)')
    finish = checker.index('        header = (', begin)
    checker = checker[:begin] + '''        if association.commit_cutset is not cutset:
            raise PaperGuardUnavailable("guard commit association lost its original tuple")
''' + checker[finish:]
    before = checker.index('        book = root.books.get(self._book)')
    checker = checker[:before] + '''        cell = read_cell(self)
        cutset = cell[1]()
        if not shape(cutset, raw) or not source_current(cast("_GuardCommitCutset", cutset)):
            raise PaperGuardUnavailable("guard commit original retained source changed")
        cutset = cast("_GuardCommitCutset", cutset)
''' + checker[before:]
    checker = once(checker, '        if type(association) is not _PreparedAssociation:\n            raise PaperGuardUnavailable("guard commit has no original prepared association")\n        binding = self._binding\n        if type(binding) is not _NativeBinding:', '        binding = self._binding\n        if type(association) is not _PreparedAssociation or type(binding) is not _NativeBinding:')
    body = body[:start] + checker + body[end:]
    names = ['_guard_commit_require_finite', '_guard_commit_cutset_shape']
    insert = ''.join('            ' + repr(item) + ',\n' for item in names)
    body = once(body, '            "_make_guard_commit_cutset",\n', insert + '            "_make_guard_commit_cutset",\n')
    bodies[name] = body
    name = 'src/trader/admin/ctl/virtual_account.py'
    bodies[name] = once(bodies[name], '            "_make_guard_commit_cutset",\n', insert + '            "_make_guard_commit_cutset",\n')
    name = 'src/trader/risk/memory_store.py'
    body = bodies[name]
    offsets = []
    lines = body.splitlines(keepends=True)
    starts = [0]
    for line in lines:
        starts.append(starts[-1] + len(line))
    for node in ast.walk(ast.parse(body)):
        if not isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            continue
        annotations = [arg.annotation for arg in (*node.args.posonlyargs, *node.args.args, *node.args.kwonlyargs) if arg.annotation]
        if node.returns:
            annotations.append(node.returns)
        for annotation in annotations:
            for item in ast.walk(annotation):
                if isinstance(item, ast.Name) and item.id == 'PaperGuardOwner':
                    offsets.append((starts[item.lineno - 1] + item.col_offset, starts[item.end_lineno - 1] + item.end_col_offset))
    for a, b in sorted(set(offsets), reverse=True):
        body = body[:a] + '"PaperGuardOwner"' + body[b:]
    bodies[name] = body
    for name, body in bodies.items():
        ast.parse(body)
        target = target_dir / name
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(body, encoding='utf-8')
        bundle['paths'][name]['candidate'] = str(target)
        bundle['paths'][name]['candidate_sha256'] = sha(target)
    bundle['schema'] = 'cache-guard-association-bounded-owner-preflight-v7'
    bundle['v6_bundle_sha256'] = sha(previous)
    bundle['runtime_for_v7'] = False
    bundle['helper_sha256'] = sha(Path(__file__))
    out = HERE / 'candidate-bundle-v7-guards.json'
    assert not out.exists()
    out.write_text(json.dumps(bundle, indent=2) + '\n')
    print(json.dumps({'receipt': str(out), 'sha256': sha(out), 'runtime': False}))


if __name__ == '__main__':
    main()
