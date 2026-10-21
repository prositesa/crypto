"""Build seven cache copies; never edit tracked inputs."""
from pathlib import Path
import ast
import hashlib
import json

ROOT = Path('C:/Users/NSDAA/CRYPTO')
HERE = Path(__file__).resolve().parent
OUT = HERE / 'candidates-v1'
sha = lambda p: hashlib.sha256(p.read_bytes()).hexdigest()


def once(body, old, new):
    assert body.count(old) == 1, (old[:100], body.count(old))
    return body.replace(old, new)


def main():
    assert not OUT.exists()
    freeze = json.loads((HERE.parent / 'native-configured-binding-v1/whole-before-01a16039.json').read_text())
    assert freeze['head'] == 'a8646444535fcdfc25b311216bf69f262e2c1163'
    assert all(sha(ROOT / p) == value for p, value in freeze['pins'].items())
    source_paths = ['src/trader/risk/paper_guard.py', 'src/trader/risk/memory_store.py', 'src/trader/admin/ctl/virtual_account.py']
    test_paths = ['tests/unit/ctl/test_native_risk_policy_binding.py', 'tests/unit/ctl/test_paper_fee_wiring.py', 'tests/unit/ctl/test_stage_a_wiring.py']
    bodies = {p: (ROOT / p).read_text(encoding='utf-8') for p in source_paths + test_paths}
    p = source_paths[0]
    body = bodies[p]
    body = once(body, 'from trader.risk.memory_store import AdmissionStamp, MemoryRiskRepository, _Book, _Root', 'from trader.risk.memory_store import AdmissionStamp, MemoryRiskRepository, _BIND_GUARD_COMMIT_OPERATIONS, _Book, _Root')
    body = once(body, '    "_prepared",\n)\n', '    "_prepared",\n    "_commit_source",\n)\n')
    body = once(body, '    anchor: _FinancialAnchor\n', '    anchor: _FinancialAnchor\n    commit_cutset: _GuardCommitCutset\n')
    cutset = (HERE / 'guard_commit_fragment_v1.py').read_text()
    cutset, initialization = cutset.split('\n_CAPTURE_GUARD_COMMIT,', 1)
    initialization = '_CAPTURE_GUARD_COMMIT,' + initialization
    cell = (HERE / 'guard_cell_fragment_v1.py').read_text()
    cell, cell_initialization = cell.split('\n_GUARD_COMMIT_READ_CELL =', 1)
    cell_initialization = '_GUARD_COMMIT_READ_CELL =' + cell_initialization
    body = once(body, '\ndef _owner_storage_preflight(', '\n' + cutset + '\n\n' + cell + '\n\ndef _owner_storage_preflight(')
    body = once(body, '        self._prepared: _Prepared | None = None\n', '        self._prepared: _Prepared | None = None\n        self._commit_source = _make_guard_commit_cell()\n')
    methods = (HERE / 'guard_model_methods_fragment_v1.py').read_text()
    body = once(body, '    @_hold_owner_core\n    def close(', methods + '\n    @_hold_owner_core\n    def close(')
    body = once(body, '        binding = self._binding\n        if binding is None or not core(self._core_guards):', '        capture_commit, read_commit_cell = _CAPTURE_GUARD_COMMIT, _GUARD_COMMIT_READ_CELL\n        binding = self._binding\n        if binding is None or not core(self._core_guards):')
    body = once(body, '        public = _copy_guard_activation_payload(payload)\n        if not core', '        public = _copy_guard_activation_payload(payload)\n        commit_cutset = capture_commit(self, root, current, binding, private)\n        if not core')
    body = once(body, '        return _Prepared(\n            _PreparedAssociation(', '        commit_cell = read_commit_cell(self, binding)\n        commit_cell[0](commit_cutset)\n        return _Prepared(\n            _PreparedAssociation(')
    body = once(body, '                _financial_anchor(root, current),\n', '                _financial_anchor(root, current),\n                commit_cutset,\n')
    body = once(body, '\ndef _make_prepare_guard_activation(', '\n' + initialization + '\n' + cell_initialization + '\n\ndef _make_prepare_guard_activation(')
    body = once(body, '                    "facts",\n', '                    "facts",\n                    "_check_guard_model",\n                    "_guard_current",\n')
    body = once(body, '            "_PAPER_GUARD_SNAPSHOT",\n', '            "_PAPER_GUARD_SNAPSHOT",\n            "_make_guard_commit_cutset",\n            "_CAPTURE_GUARD_COMMIT",\n            "_GUARD_COMMIT_SOURCE_CURRENT",\n            "_GUARD_COMMIT_SLOTS",\n            "_GUARD_COMMIT_ENCODE",\n            "_make_guard_commit_cell",\n            "_make_guard_commit_cell_reader",\n            "_GUARD_COMMIT_READ_CELL",\n            "_BIND_GUARD_COMMIT_OPERATIONS",\n')
    body += '\n_BIND_GUARD_COMMIT_OPERATIONS(PaperGuardOwner, PaperGuardOwner._check_guard_model, PaperGuardOwner._guard_current)\n'
    bodies[p] = body

    p = source_paths[1]
    body = bodies[p]
    body = once(body, 'from types import MappingProxyType', 'from types import FunctionType, MappingProxyType')
    body = once(body, 'from trader_domain.risk_ports import AuditWriteError, GateAnswer, RiskStoreError', 'from trader_domain.risk_ports import AuditWriteError, GateAnswer, GuardUnavailable, RiskStoreError')
    body = once(body, 'if TYPE_CHECKING:\n    from trader.risk.paper_guard import PaperGuardOwner\n', 'if TYPE_CHECKING:\n    from trader.risk.paper_guard import PaperGuardOwner, _GuardActive, _GuardCommitCutset, _GuardCommitSlots\n    from trader_domain.guard_wire import CeilingView, GuardFacts\n    from trader_domain.risk_inputs import GuardOrigin\n')
    fragment = (HERE / 'memory_guard_metadata_fragment_v1.py').read_text()
    body = once(body, '\ntype _RiskAssociation =', '\n' + fragment + '\n\ntype _RiskAssociation =')
    body = once(body, '        _RiskAssociation,\n    ],\n    bool,', '        _RiskAssociation,\n        PaperGuardOwner,\n        _GuardAssociation,\n    ],\n    bool,')
    old_type = 'tuple[PaperConfigurationOwner, _ConfigActive, tuple[_RiskSlotSnapshot, ...], _RiskAssociation]'
    new_type = 'tuple[PaperConfigurationOwner, _ConfigActive, tuple[_RiskSlotSnapshot, ...], _RiskAssociation, PaperGuardOwner, _GuardAssociation]'
    assert body.count(old_type) == 2
    body = body.replace(old_type, new_type)
    body = once(body, '    check_risk: _RiskMatch,\n', '    check_risk: _RiskMatch,\n    read_guards: Callable[[], _GuardOperations],\n')
    body = once(body, '        active, slots = check_fees(\n', '        guard_kind, guard_check, _guard_current = read_guards()\n        guard_owner = repository._paper_guards.get(key[0])  # noqa: SLF001 - fixed actual owner\n        if type(guard_owner) is not guard_kind:\n            raise InvalidCommit("virtual risk increase needs its actual initial guard")\n        guard_association = guard_check(guard_owner, base, policy.ceiling, policy.guard, policy.guard_origin)\n        active, slots = check_fees(\n')
    body = once(body, '    except (ValueError, TypeError, RiskStoreError) as exc:\n', '    except (ValueError, TypeError, RiskStoreError, GuardUnavailable) as exc:\n')
    body = once(body, '    return owner, active, slots, risk_association\n', '    return owner, active, slots, risk_association, guard_owner, guard_association\n')
    body = once(body, '    original_association = _fee_association\n', '    original_association = _fee_association\n    read_guards = _READ_GUARD_COMMIT_OPERATIONS\n')
    body = once(body, '            PaperConfigurationOwner, _ConfigActive, tuple[_RiskSlotSnapshot, ...], _RiskAssociation\n', '            PaperConfigurationOwner, _ConfigActive, tuple[_RiskSlotSnapshot, ...], _RiskAssociation, PaperGuardOwner, _GuardAssociation\n')
    body = once(body, 'return original_association(repository, base, candidate, key, check, risk_check)', 'return original_association(repository, base, candidate, key, check, risk_check, read_guards)')
    body = once(body, '        risk: _RiskAssociation,\n', '        risk: _RiskAssociation,\n        guard_owner: PaperGuardOwner,\n        guard: _GuardAssociation,\n')
    body = once(body, '        return fee_current(owner, root, active, slots) and risk_current(owner, root, *risk)', '        guard_current = read_guards()[2]\n        return fee_current(owner, root, active, slots) and risk_current(owner, root, *risk) and guard_current(guard_owner, root, *guard)')
    body = once(body, '                        fee_association[3],\n', '                        fee_association[3],\n                        fee_association[4],\n                        fee_association[5],\n')
    bodies[p] = body

    p = source_paths[2]
    body = bodies[p]
    body = once(body, 'import trader.risk.paper_config as _paper_config_module', 'import trader.risk.memory_store as _memory_store_module\nimport trader.risk.paper_config as _paper_config_module')
    body = once(body, '            "_publish_initial",\n        ),\n    ),\n    (\n        _risk_inputs_module.GuardOrigin', '            "_publish_initial",\n            "_check_guard_model",\n            "_guard_current",\n        ),\n    ),\n    (\n        _risk_inputs_module.GuardOrigin')
    body = once(body, '            "_make_profile_builder",\n', '            "_make_profile_builder",\n            "_make_guard_commit_cutset",\n            "_CAPTURE_GUARD_COMMIT",\n            "_GUARD_COMMIT_SOURCE_CURRENT",\n            "_GUARD_COMMIT_SLOTS",\n            "_GUARD_COMMIT_ENCODE",\n            "_make_guard_commit_cell",\n            "_make_guard_commit_cell_reader",\n            "_GUARD_COMMIT_READ_CELL",\n            "_BIND_GUARD_COMMIT_OPERATIONS",\n')
    body = once(body, '_NATIVE_GLOBAL_NAMES = (\n', '_NATIVE_GLOBAL_NAMES = (\n    (_memory_store_module.__dict__, ("_make_guard_operation_binding", "_BIND_GUARD_COMMIT_OPERATIONS", "_READ_GUARD_COMMIT_OPERATIONS")),\n')
    old = '    PaperGuardOwner: (\n        "_repository",\n        "_book",\n        "_shells",\n        "_core_guards",\n        "_control_guards",\n        "_dispatch",\n    ),'
    body = once(body, old, old.replace('        "_dispatch",', '        "_dispatch",\n        "_commit_source",'))
    bodies[p] = body

    # Only the declared existing positive fixture seams gain their own native
    # guard projection. Financial proofs and original assertions are retained.
    p = test_paths[0]
    body = bodies[p]
    body = once(body, '    guard_activation = None\n    if book is RiskBook.SIMULATION:\n        guard_owner = runtime.guard\n        assert guard_owner is not None\n        guard_activation = guard_owner.capture().activation\n        assert guard_activation is not None\n        assert guard_activation.payload.origin.book is book\n', '    guard_owner = runtime.guard\n    assert guard_owner is not None\n    guard_activation = guard_owner.capture().activation\n    assert guard_activation is not None\n    assert guard_activation.payload.origin.book is book\n')
    bodies[p] = body
    for p in test_paths[1:]:
        body = bodies[p]
        anchor = '    original_t = activation.final_time.activation_utc_ns\n'
        if p.endswith('test_paper_fee_wiring.py'):
            assert body.count(anchor) == 2
            at = body.index(anchor)
        else:
            assert body.count(anchor) == 1
            at = body.index(anchor)
        insert = '    guard_owner = ' + ('runtime.guard' if p.endswith('test_paper_fee_wiring.py') else 'world.runtime.guard') + '\n    assert guard_owner is not None\n    guard_activation = guard_owner.capture().activation\n    assert guard_activation is not None\n    assert guard_activation.payload.origin.book is RiskBook.PAPER\n    guard_payload = guard_activation.payload\n'
        body = body[:at] + insert + body[at:]
        old = 'max(account.as_of_utc_ns, original_t)' if p.endswith('test_paper_fee_wiring.py') else 'max(account.as_of_utc_ns, original_t)'
        index = body.index(old, at)
        body = body[:index] + body[index:].replace(old, 'max(account.as_of_utc_ns, original_t, guard_payload.facts.as_of_ns)', 1)
        marker = '        funding_intervals=risk_selected.method.funding_intervals,\n'
        body = once(body, marker, marker + '        ceiling=guard_payload.profile.ceilings,\n        guard=guard_payload.facts,\n        guard_origin=guard_payload.origin,\n')
        bodies[p] = body
    new_test = 'tests/unit/ctl/test_native_guard_policy_binding.py'
    bodies[new_test] = '''"""Actual original initial guard source association; synthetic market math stays explicit."""
from decimal import Decimal
import pytest
from tests.unit.ctl import test_native_risk_config_source as native_risk
from tests.unit.ctl import test_paper_config_wiring as prior
from tests.unit.ctl.test_native_risk_policy_binding import _bound_case
from tests.unit.risk.test_memory_store import _unit
from trader.risk.memory_store import Committed
from trader_domain.risk_intent import RiskBook
from trader_domain.risk_verify import verify_approval


@pytest.mark.parametrize("book", [RiskBook.PAPER, RiskBook.SIMULATION])
def test_real_finalized_original_guard_publishes_exact_financial_positive(book: RiskBook) -> None:
    runtime = native_risk._runtime(book=book)
    repository, owner = runtime.clock_bundle.repository, runtime.guard
    assert owner is not None
    binding = owner._binding
    assert binding is not None
    raw = binding.descriptor.__get__(binding.producer, binding.producer_type)
    assert raw["alive"] is False
    assert raw["stage"] == "ENDED"
    original = owner.capture().activation
    assert original is not None
    case = _bound_case(runtime)
    unit = _unit(repository, case)
    assert verify_approval(*case, unit.answer)
    assert unit.answer.approval is not None
    assert unit.answer.approval.quantity == Decimal(1)
    assert unit.answer.approval.entry_price == Decimal(100)
    assert case[5].guard == original.payload.facts
    assert case[5].ceiling == original.payload.profile.ceilings
    assert case[5].guard_origin == original.payload.origin
    working = case[3].working.model_dump_json()
    with prior._no_new_loader_or_clock_reads():
        result = repository.commit(unit)
    assert isinstance(result, Committed)
    assert not result.duplicate
    assert result.receipt.cash is not None
    assert result.receipt.cash.requirement.native_amount == Decimal("100.05")
    assert result.receipt.cash.held_native == 0
    assert case[3].working.model_dump_json() == working
    assert len(result.receipt.ledger_after.items) == 1
'''
    for path, content in bodies.items():
        ast.parse(content)
        target = OUT / path
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(content, encoding='utf-8')
    bundle = {'schema': 'cache-guard-association-prototype-source-v1-positive2', 'actual_head': freeze['head'], 'actual_source_count': 968, 'source_change_scope': source_paths, 'existing_fixture_scope': test_paths, 'new_test': new_test, 'new_case_count': 2, 'paths': {p: {'candidate': str(OUT / p), 'candidate_sha256': sha(OUT / p), 'actual_preimage_sha256': freeze['pins'].get(p)} for p in bodies}, 'actual_edits_or_runtime': False, 'cell_limit': 'Protects original once-bound tuple through actual original owner/source graph and original function identities; no claim against arbitrary simultaneous closure-cell and all private graph/metadata rewrites.', 'helper_sha256': sha(Path(__file__))}
    output = HERE / 'candidate-bundle-v1-positive2.json'
    assert not output.exists()
    output.write_text(json.dumps(bundle, indent=2) + '\n')
    assert all(sha(ROOT / p) == value for p, value in freeze['pins'].items())
    assert all(sha(Path(p)) == value for p, value in freeze['shared_memory_pins'].items())
    print(json.dumps({'bundle': str(output), 'sha256': sha(output), 'candidate_paths': len(bodies), 'actual_source968_same_memory2_unchanged': True, 'runtime_claim': False}))


if __name__ == '__main__':
    main()
