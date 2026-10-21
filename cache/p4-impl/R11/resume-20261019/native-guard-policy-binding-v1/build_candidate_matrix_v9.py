"""Cache-only matrix and two remaining bounded static repairs."""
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
    previous = HERE / 'candidate-bundle-v8-formatted.json'
    assert sha(previous) == '354b481057a0025561988ce2a414b1927d815dd56f19bbb529737cd9e5a6e52c'
    bundle = json.loads(previous.read_text())
    target_dir = HERE / 'candidates-v9'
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
    offset = body.index('def _make_guard_evidence_visitor(')
    body = body[:offset] + '''def _guard_commit_evidence_entry(value: object) -> _GuardCommitEvidenceMap:
    evidence = cast("MappingProxyType[object, object]", value)
    keys = tuple(evidence)
    if not _guard_commit_evidence_keys(keys):
        raise TypeError("guard commit mapping key has no original native type")
    return evidence, keys, tuple(evidence[key] for key in keys)


''' + body[offset:]
    body = once(body, '    valid_keys, finite = _guard_commit_evidence_keys, _guard_commit_require_finite', '    entry, finite = _guard_commit_evidence_entry, _guard_commit_require_finite')
    body = once(body, '''            evidence = cast("MappingProxyType[object, object]", value)
            keys = tuple(evidence)
            if not valid_keys(keys):
                raise TypeError("guard commit mapping key has no original native type")
            values = tuple(evidence[key] for key in keys)
            evidence_maps.append((evidence, keys, values))''', '''            evidence, keys, values = entry(value)
            evidence_maps.append((evidence, keys, values))''')
    start = body.index('    @_hold_owner_core\n    def _check_guard_model(')
    end = body.index('    @_hold_owner_core\n    def close(', start)
    checker = body[start:end]
    checker = once(checker, '''        if type(raw) is not dict or any(type(name) is not str for name in raw):
            raise PaperGuardUnavailable("guard commit owner native keys changed")
        if not core(self._core_guards):
            raise PaperGuardUnavailable("guard commit original source functions changed")''', '''        if (
            type(raw) is not dict or any(type(name) is not str for name in raw)
            or not core(self._core_guards)
        ):
            raise PaperGuardUnavailable("guard commit original source functions or native keys changed")''')
    body = body[:start] + checker + body[end:]
    body = once(body, '            "_make_guard_commit_cutset",\n', '            "_guard_commit_evidence_entry",\n            "_make_guard_commit_cutset",\n')
    bodies[name] = body
    name = 'src/trader/admin/ctl/virtual_account.py'
    bodies[name] = once(bodies[name], '            "_make_guard_commit_cutset",\n', '            "_guard_commit_evidence_entry",\n            "_make_guard_commit_cutset",\n')
    name = 'tests/unit/ctl/test_native_guard_policy_binding.py'
    body = (HERE / 'guard_test_matrix_v9.py').read_text()
    body = once(body, '    assert view.activation is original', '    assert view.activation == original')
    body = once(body, '    assert duplicate.receipt is first.receipt', '    assert duplicate.receipt == first.receipt')
    bodies[name] = body
    for name, body in bodies.items():
        ast.parse(body)
        target = target_dir / name
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(body, encoding='utf-8')
        bundle['paths'][name]['candidate'] = str(target)
        bundle['paths'][name]['candidate_sha256'] = sha(target)
    bundle['schema'] = 'cache-guard-association-source-and-negative-matrix-v9'
    bundle['v8_bundle_sha256'] = sha(previous)
    bundle['runtime_for_v9'] = False
    bundle['helper_sha256'] = sha(Path(__file__))
    out = HERE / 'candidate-bundle-v9-matrix.json'
    assert not out.exists()
    out.write_text(json.dumps(bundle, indent=2) + '\n')
    print(json.dumps({'receipt': str(out), 'sha256': sha(out), 'runtime': False}))


if __name__ == '__main__':
    main()
