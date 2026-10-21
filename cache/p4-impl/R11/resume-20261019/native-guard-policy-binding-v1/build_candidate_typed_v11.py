"""Preserve v10 strict RED; narrow original values and spell fixed callback types."""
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
    previous = HERE / 'candidate-bundle-v10-formatted.json'
    assert sha(previous) == 'b7792e5ec157f50a2b30f0b5f17093980bff83c9a1f6af5831751c12680e143a'
    bundle = json.loads(previous.read_text())
    target_dir = HERE / 'candidates-v11'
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
    body = once(body, '''    for row, storage, _name, _expected in binding.links:
        rows.extend(record(row))
        remember(storage)
    for row in binding.profile_slots:
        rows.extend(record(row))''', '''    for link_row, link_storage, _name, _expected in binding.links:
        rows.extend(record(link_row))
        remember(link_storage)
    for profile_row in binding.profile_slots:
        rows.extend(record(profile_row))''')
    start = body.index('    @_hold_owner_core\n    def _check_guard_model(')
    end = body.index('    @_hold_owner_core\n    def close(', start)
    checker = body[start:end]
    before = checker.index('        if (\n            type(ceiling) is not CeilingView')
    checker = checker[:before] + '''        current = cast(
            "Callable[[PaperGuardOwner, _Root, _GuardActive, _GuardCommitCutset, _GuardCommitSlots], bool]",
            current,
        )
''' + checker[before:]
    body = body[:start] + checker + body[end:]
    bodies[name] = body
    name = 'tests/unit/ctl/test_native_risk_policy_binding.py'
    bodies[name] = once(bodies[name], '    guard_t = 0 if guard_activation is None else guard_activation.payload.facts.as_of_ns', '    guard_t = guard_activation.payload.facts.as_of_ns')
    name = 'tests/unit/ctl/test_native_guard_policy_binding.py'
    body = bodies[name]
    body = once(body, 'from typing import Any', 'from typing import Any, cast')
    body = once(body, 'from trader.risk.memory_store import Committed, InvalidCommit, PreparedDecision, Stale', 'from trader.risk.memory_store import Committed, InvalidCommit, PreparedDecision, Stale\nfrom trader.risk.virtual_account import _OwnedVirtual')
    begin = body.index('    policy = case[5]\n', body.index('def test_valid_math_cannot_donate_a_different_guard_operand'))
    finish = body.index('    chosen: FamilyCase =', begin)
    changed = body[begin:finish]
    changed = once(changed, '    assert policy.guard is not None\n    assert policy.ceiling is not None\n    assert policy.guard_origin is not None', '    facts, ceiling, origin = policy.guard, policy.ceiling, policy.guard_origin\n    assert facts is not None\n    assert ceiling is not None\n    assert origin is not None')
    changed = changed.replace('replace(policy.guard,', 'replace(facts,').replace('policy.guard.headroom_total_usd', 'facts.headroom_total_usd').replace('policy.guard.open_count_max', 'facts.open_count_max').replace('policy.guard.facts_seq', 'facts.facts_seq').replace('replace(policy.ceiling,', 'replace(ceiling,').replace('policy.ceiling.version', 'ceiling.version').replace('policy.guard_origin.model_copy(', 'origin.model_copy(')
    body = body[:begin] + changed + body[finish:]
    # Wrapped calls that Ruff split over lines have the same semantic local narrowing.
    begin = body.index('    policy = case[5]\n', body.index('def test_valid_math_cannot_donate_a_different_guard_operand'))
    finish = body.index('    chosen: FamilyCase =', begin)
    changed = body[begin:finish].replace('policy.guard,', 'facts,').replace('policy.ceiling,', 'ceiling,')
    # Do not change the tuple of original optional operands itself.
    changed = changed.replace('facts, ceiling, origin = facts, ceiling, policy.guard_origin', 'facts, ceiling, origin = policy.guard, policy.ceiling, policy.guard_origin')
    body = body[:begin] + changed + body[finish:]
    body = once(body, 'commit_cutset=tuple(item for item in association.commit_cutset)', 'commit_cutset=cast("guard._GuardCommitCutset", tuple(item for item in association.commit_cutset))')
    body = once(body, '        cell[0](tuple(item for item in original))', '        cell[0](cast("guard._GuardCommitCutset", tuple(item for item in original)))')
    marker = '\n\ndef _set_slot('
    assert body.count(marker) == 1
    helper = '''

def _active(owner: guard.PaperGuardOwner) -> guard._GuardActive:
    root = owner._repository._capture_root()
    virtual = root.books[owner._book].virtual
    assert type(virtual) is _OwnedVirtual
    active = virtual.guard
    assert type(active) is guard._GuardActive
    return active
'''
    body = body.replace(marker, helper + marker)
    body = once(body, '        root = owner._repository._capture_root()\n        active = root.books[owner._book].virtual.guard', '        active = _active(owner)')
    body = once(body, '    root = owner._repository._capture_root()\n    active = root.books[owner._book].virtual.guard', '    active = _active(owner)')
    bodies[name] = body
    for name, body in bodies.items():
        ast.parse(body)
        target = target_dir / name
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(body, encoding='utf-8')
        bundle['paths'][name]['candidate'] = str(target)
        bundle['paths'][name]['candidate_sha256'] = sha(target)
    bundle['schema'] = 'cache-guard-association-strict-typing-v11'
    bundle['v10_bundle_sha256'] = sha(previous)
    bundle['runtime_for_v11'] = False
    bundle['helper_sha256'] = sha(Path(__file__))
    out = HERE / 'candidate-bundle-v11-typed.json'
    assert not out.exists()
    out.write_text(json.dumps(bundle, indent=2) + '\n')
    print(json.dumps({'receipt': str(out), 'sha256': sha(out), 'runtime': False}))


if __name__ == '__main__':
    main()
