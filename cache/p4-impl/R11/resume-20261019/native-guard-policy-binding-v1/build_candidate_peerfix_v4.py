"""Preserve positive2 and Ruff REDs; repair three independently found callback gaps."""
from pathlib import Path
import ast
import hashlib
import json

ROOT = Path('C:/Users/NSDAA/CRYPTO')
HERE = Path(__file__).resolve().parent
sha = lambda p: hashlib.sha256(p.read_bytes()).hexdigest()


def once(body, old, new):
    assert body.count(old) == 1, (old[:90], body.count(old))
    return body.replace(old, new)


def main():
    previous = HERE / 'candidate-bundle-v3-positive2.json'
    assert sha(previous) == '11f9b17ce95766bde9aab55626e0d12a599ad98aaba3e0b16cdd5570744285cc'
    bundle = json.loads(previous.read_text())
    target_dir = HERE / 'candidates-v4'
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
    body = once(body, 'type _GuardCommitSlot =', '_GUARD_COMMIT_CELL_PARTS = 2\n_GUARD_COMMIT_CUTSET_PARTS = 9\n_GUARD_COMMIT_FINANCIAL_PARTS = 5\n_GUARD_COMMIT_OWNER_VALUES = len(_GUARD_OWNER_FIELDS)\n\n\ntype _GuardCommitSlot =')
    body = once(body, 'Callable[[PaperGuardOwner, _NativeBinding], _GuardCommitCell]', 'Callable[[PaperGuardOwner], _GuardCommitCell]')
    start = body.index('    def read(owner: PaperGuardOwner, binding: _NativeBinding) -> _GuardCommitCell:')
    end = body.index('        cell = cast("_GuardCommitCell", found)', start)
    new = '''    def read(owner: PaperGuardOwner) -> _GuardCommitCell:
        kind = owner_kind
        descriptor = vars(kind).get("__dict__")
        if type(owner) is not kind or type(descriptor) is not GetSetDescriptorType:
            raise PaperGuardUnavailable("guard commit owner storage is not original")
        raw: object = descriptor.__get__(owner, kind)
        if type(raw) is not dict or any(type(name) is not str for name in raw):
            raise PaperGuardUnavailable("guard commit owner storage keys changed")
        found = cast("dict[str, object]", raw).get("_commit_source", absent)
        if type(found) is not tuple or len(found) != _GUARD_COMMIT_CELL_PARTS:
            raise PaperGuardUnavailable("guard commit original cell was replaced")
'''
    body = body[:start] + new + body[end:]
    body = once(body, '    absent, proxy = _NATIVE_ABSENT, MappingProxyType', '    absent = _NATIVE_ABSENT')
    start = body.index('    @_hold_owner_core\n    def _guard_current(')
    end = body.index('    @_hold_owner_core\n    def _check_guard_model(', start)
    body = body[:start] + (HERE / 'guard_current_peerfix_fragment_v4.py').read_text() + '\n' + body[end:]
    body = body.replace('read_cell(self, binding)', 'read_cell(self)')
    body = once(body, 'read_commit_cell(self, binding)', 'read_commit_cell(self)')
    body = once(body, '            *slots(\n                association,\n', '            *slots(self._prepared, _Prepared, ("association", "private_payload", "token")),\n            *slots(\n                association,\n')
    body = once(body, '        if cutset is None or association.commit_cutset is not cutset:', '        if (type(cutset) is not tuple or len(cutset) != _GUARD_COMMIT_CUTSET_PARTS or type(cutset[6]) is not tuple or len(cutset[6]) != _GUARD_COMMIT_OWNER_VALUES or cutset[6][0] is not raw or association.commit_cutset is not cutset):')
    body = once(body, '            PaperGuardOwner._guard_current,\n', '            vars(type(self)).get("_guard_current"),\n')
    # Add every new finite schema constant to existing native guard inventories.
    body = once(body, '            "_make_guard_commit_cutset",\n', '            "_GUARD_COMMIT_CELL_PARTS",\n            "_GUARD_COMMIT_CUTSET_PARTS",\n            "_GUARD_COMMIT_FINANCIAL_PARTS",\n            "_GUARD_COMMIT_OWNER_VALUES",\n            "_make_guard_commit_cutset",\n')
    bodies[name] = body
    name = 'src/trader/admin/ctl/virtual_account.py'
    bodies[name] = once(bodies[name], '            "_make_guard_commit_cutset",\n', '            "_GUARD_COMMIT_CELL_PARTS",\n            "_GUARD_COMMIT_CUTSET_PARTS",\n            "_GUARD_COMMIT_FINANCIAL_PARTS",\n            "_GUARD_COMMIT_OWNER_VALUES",\n            "_make_guard_commit_cutset",\n')
    for name, body in bodies.items():
        ast.parse(body)
        target = target_dir / name
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(body, encoding='utf-8')
        bundle['paths'][name]['candidate'] = str(target)
        bundle['paths'][name]['candidate_sha256'] = sha(target)
    bundle['schema'] = 'cache-guard-association-peerfix-source-v4-positive2-tests-only-not-rerun'
    bundle['v3_formatted_bundle_sha256'] = sha(previous)
    bundle['peerfindings'] = ['No CURRENT binding.links iteration before original cutset identity; reader uses exact native owner dict plus held original cell code.', 'Final held header and exact association/activation/payload checks precede changed-object field dereference; includes original Prepared slots.', 'Foreign genuine original-code cell cutset rejects owner storage identity before source mapping traversal.', 'Guard-current method is read from raw class namespace without descriptor invocation, and original core identity is checked before calling the retained local reference.']
    bundle['runtime_for_v4'] = False
    bundle['helper_sha256'] = sha(Path(__file__))
    out = HERE / 'candidate-bundle-v4-peerfix.json'
    assert not out.exists()
    out.write_text(json.dumps(bundle, indent=2) + '\n')
    print(json.dumps({'receipt': str(out), 'sha256': sha(out), 'source_only_peerfix': True, 'runtime': False}))


if __name__ == '__main__':
    main()
