"""Format-only source continuation plus three affected source-boundary controls."""
from pathlib import Path
import ast
import hashlib
import json
import subprocess

ROOT = Path('C:/Users/NSDAA/CRYPTO')
HERE = Path(__file__).resolve().parent
sha = lambda p: hashlib.sha256(p.read_bytes()).hexdigest()
previous = HERE / 'candidate-bundle-v13-pinned.json'
assert sha(previous) == 'a58b50c955c0dea278987dc1039acb492aa33a8ba6b4886a2ed3807e525d473e'
bundle = json.loads(previous.read_text())
target_dir, out_dir = HERE / 'candidates-v14', HERE / 'statics-v14'
assert not target_dir.exists() and not out_dir.exists()
out_dir.mkdir()
appended = '''


@pytest.mark.parametrize("sibling", ["clock", "market"])
def test_real_control_sibling_keeps_original_guard_financial_positive(sibling: str) -> None:
    runtime = native_risk._runtime()
    owner, repository = _owner(runtime), runtime.clock_bundle.repository
    original = owner.capture().activation
    assert original is not None
    if sibling == "market":
        _source, hub, _streams = _same_bundle_market(runtime.clock_bundle)
        before = repository._capture_root()
        with prior._no_new_loader_or_clock_reads():
            hub.set_candle_source(None)
        after = repository._capture_root()
        _assert_only_market_changed(before, after)
    else:
        before = repository._capture_root()
        with prior._no_new_loader_or_clock_reads():
            repository.clock_source().invalidate()
        after = repository._capture_root()
        assert after is not before
        assert after.clock is not before.clock
        assert all(getattr(after, name) is getattr(before, name) for name in ("books", "receipts", "contexts", "records", "market"))
        assert after.head == before.head
    unit = _approved(runtime)
    assert owner.capture().activation == original
    with prior._no_new_loader_or_clock_reads():
        result = repository.commit(unit)
    assert isinstance(result, Committed)
    assert not result.duplicate
    assert result.receipt.cash is not None
    assert result.receipt.cash.requirement.native_amount == Decimal("100.05")
    assert len(result.receipt.ledger_after.items) == 1
    assert repository._capture_root().clock is after.clock
    assert repository._capture_root().market is after.market


def test_original_rejected_audit_stays_source_free_after_guard_close(monkeypatch: pytest.MonkeyPatch) -> None:
    runtime = native_risk._runtime()
    repository, owner = runtime.clock_bundle.repository, _owner(runtime)
    case = _bound_case(runtime)
    _approved(runtime, case)
    rejected: FamilyCase = *case[:5], replace(case[5], downward_multipliers=(Decimal(0),))
    unit = _ordinary(repository, rejected)
    assert unit.answer.verdict.decision is VerdictDecision.REJECTED
    assert not unit.answer.verdict.dry_run
    assert unit.answer.approval is None
    assert unit.answer.protection_approval is None
    assert unit.context is None
    assert unit.reservation_spec is None
    owner.close(guard.PaperGuardCloseReason.CALLER_CLOSED)
    calls: list[str] = []

    def donated(*_args: Any, **_kwargs: Any) -> Any:
        calls.append("rejected audit")
        raise AssertionError("nonexecutable audit cannot consult original guard authority")

    with monkeypatch.context() as mutation, prior._no_new_loader_or_clock_reads():
        mutation.setattr(guard.PaperGuardOwner, "_check_guard_model", donated)
        mutation.setattr(guard.PaperGuardOwner, "_guard_current", donated)
        result = repository.commit(unit)
    assert isinstance(result, Committed)
    assert not result.duplicate
    assert result.receipt.cash is None
    assert result.receipt.context is None
    assert not result.receipt.ledger_after.items
    assert calls == []
'''
checks = []
changed_paths = []
for name, row in bundle['paths'].items():
    source = Path(row['candidate'])
    assert sha(source) == row['candidate_sha256']
    if row['actual_preimage_sha256']:
        assert sha(ROOT / name) == row['actual_preimage_sha256']
    body = source.read_text()
    if name == 'src/trader/risk/paper_guard.py':
        body = body.replace('# Cache fragment to be inserted before class PaperGuardOwner in a copied module.\n', '')
    if name == 'tests/unit/ctl/test_native_guard_policy_binding.py':
        body = body.replace('from tests.unit.ctl.test_paper_guard_wiring import _on_return', 'from tests.unit.ctl.test_paper_guard_wiring import _on_return, _same_bundle_market, _assert_only_market_changed')
        body = body.replace('from tests.unit.risk.test_memory_store import _case, _unit', 'from tests.unit.risk.test_memory_store import _case, _unit, _ordinary')
        body = body.replace('from trader_domain.risk_verify import verify_approval', 'from trader_domain.risk_verify import verify_approval\nfrom trader_domain.risk_verdict import VerdictDecision')
        body += appended
    target = target_dir / name
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(body, encoding='utf-8')
    if name in ('src/trader/risk/paper_guard.py', 'tests/unit/ctl/test_native_guard_policy_binding.py'):
        changed_paths.append(name)
        for step, arguments in [('imports', ['check', '--fix', '--select', 'I001']), ('format', ['format']), ('check', ['check', '--no-cache', '--output-format', 'json']), ('format-check', ['format', '--check'])]:
            command = [str(ROOT / '.venv/Scripts/ruff.exe'), *arguments, '--config', str(ROOT / 'pyproject.toml'), '--stdin-filename', str(ROOT / name), '-']
            done = subprocess.run(command, input=target.read_bytes(), cwd=ROOT, capture_output=True, timeout=30)
            tag = name.split('/')[-1] + '-' + step
            (out_dir / (tag + '.stdout')).write_bytes(done.stdout)
            (out_dir / (tag + '.stderr')).write_bytes(done.stderr)
            if step in ('imports', 'format'):
                assert done.returncode == 0 and done.stdout
                target.write_bytes(done.stdout)
            checks.append({'file': name, 'step': step, 'exit': done.returncode, 'stdout_sha256': sha(out_dir / (tag + '.stdout')), 'stderr_sha256': sha(out_dir / (tag + '.stderr')), 'diagnostics': json.loads(done.stdout) if step == 'check' else None})
    ast.parse(target.read_bytes())
    row['candidate'], row['candidate_sha256'] = str(target), sha(target)
test = ast.parse((target_dir / 'tests/unit/ctl/test_native_guard_policy_binding.py').read_text())
cases = {}
for node in test.body:
    if not isinstance(node, ast.FunctionDef) or not node.name.startswith('test_'):
        continue
    count = 1
    for decorator in node.decorator_list:
        if isinstance(decorator, ast.Call) and isinstance(decorator.func, ast.Attribute) and decorator.func.attr == 'parametrize':
            assert isinstance(decorator.args[1], (ast.List, ast.Tuple))
            count *= len(decorator.args[1].elts)
    cases[node.name] = count
bundle['new_case_count'], bundle['new_static_case_inventory'] = sum(cases.values()), cases
bundle['schema'] = 'cache-guard-association-source-matrix-v14-pinned'
bundle['v13_bundle_sha256'] = sha(previous)
bundle['runtime_for_v14'] = False
bundle['helper_sha256'] = sha(Path(__file__))
out = HERE / 'candidate-bundle-v14-pinned.json'
assert not out.exists()
out.write_text(json.dumps(bundle, indent=2) + '\n')
receipt = out_dir / 'receipt.json'
receipt.write_text(json.dumps({'schema': 'guard-cache-v14-affected-static-delta', 'bundle_sha256': sha(out), 'checks': checks, 'all_ruff_pass': all(row['exit'] == 0 for row in checks), 'reused_other5_exact_v12': True, 'new_test_case_count_static': sum(cases.values()), 'helper_sha256': sha(Path(__file__))}, indent=2) + '\n')
print(json.dumps({'receipt': str(receipt), 'sha256': sha(receipt), 'bundle_sha256': sha(out), 'case_count': sum(cases.values()), 'all_ruff_pass': all(row['exit'] == 0 for row in checks)}))
