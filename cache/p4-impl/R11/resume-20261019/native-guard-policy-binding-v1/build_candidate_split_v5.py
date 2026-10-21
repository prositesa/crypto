"""Cache-only finite-reader refactor, preserving the peer-fix candidate."""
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
    previous = HERE / 'candidate-bundle-v4-peerfix.json'
    assert sha(previous) == 'd537bd3a7b1e74d66808fb0f556038bf23df0e6c39d1d0b4e8f47d074b0fc798'
    bundle = json.loads(previous.read_text())
    target_dir = HERE / 'candidates-v5'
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
    start = body.index('def _make_guard_commit_cutset(')
    end = body.index('type _GuardCommitCell =', start)
    fragment = (HERE / 'guard_commit_split_fragment_v5.py').read_text()
    body = body[:start] + fragment + '\n\n\n' + body[end:]
    body = once(body, 'PaperGuardOwner, PaperGuardOwner._check_guard_model, PaperGuardOwner._guard_current', 'PaperGuardOwner, vars(PaperGuardOwner)["_check_guard_model"], vars(PaperGuardOwner)["_guard_current"]')
    new_helpers = [node.name for node in ast.parse(fragment).body if isinstance(node, ast.FunctionDef) and node.name != '_make_guard_commit_cutset']
    insert = ''.join('            ' + repr(item) + ',\n' for item in new_helpers)
    body = once(body, '            "_make_guard_commit_cutset",\n', insert + '            "_make_guard_commit_cutset",\n')
    bodies[name] = body
    name = 'src/trader/admin/ctl/virtual_account.py'
    bodies[name] = once(bodies[name], '            "_make_guard_commit_cutset",\n', insert + '            "_make_guard_commit_cutset",\n')
    name = 'src/trader/risk/memory_store.py'
    body = bodies[name]
    body = once(body, '    Callable[[type[PaperGuardOwner], _GuardMatch, _GuardCurrent], None],', '    Callable[[type["PaperGuardOwner"], _GuardMatch, _GuardCurrent], None],')
    body = once(body, '    def bind(kind: type[PaperGuardOwner], check: _GuardMatch, current: _GuardCurrent) -> None:', '    def bind(kind: type["PaperGuardOwner"], check: _GuardMatch, current: _GuardCurrent) -> None:')
    bodies[name] = body
    for name, body in bodies.items():
        ast.parse(body)
        target = target_dir / name
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(body, encoding='utf-8')
        bundle['paths'][name]['candidate'] = str(target)
        bundle['paths'][name]['candidate_sha256'] = sha(target)
    bundle['schema'] = 'cache-guard-association-finite-reader-refactor-v5'
    bundle['v4_bundle_sha256'] = sha(previous)
    bundle['new_fixed_helper_inventory'] = new_helpers
    bundle['runtime_for_v5'] = False
    bundle['helper_sha256'] = sha(Path(__file__))
    out = HERE / 'candidate-bundle-v5-split.json'
    assert not out.exists()
    out.write_text(json.dumps(bundle, indent=2) + '\n')
    print(json.dumps({'receipt': str(out), 'sha256': sha(out), 'runtime': False}))


if __name__ == '__main__':
    main()
