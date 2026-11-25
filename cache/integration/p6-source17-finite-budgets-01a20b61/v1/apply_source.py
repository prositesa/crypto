from pathlib import Path
import hashlib
import json

A = Path(__file__).resolve().parent
before = json.loads((A / 'BEFORE.json').read_text())
W = Path(before['worktree'])
terminal = json.loads((A / 'CLAIM-SYNC-TERMINAL.json').read_text())
assert terminal['claim'] == '759e7f98253fddab50bf2351434c5b2676628367'
if terminal['exit'] != 0:
    assert 'LOCK' in ((A / 'CLAIM-SYNC.stdout.txt').read_text(errors='replace') + (A / 'CLAIM-SYNC.stderr.txt').read_text(errors='replace')).upper()
for f, digest in before['files'].items():
    assert hashlib.sha256((W / f).read_bytes()).hexdigest() == digest, f

def change(f, pairs):
    p = W / f
    s = p.read_text(encoding='utf-8')
    for old, new, count in pairs:
        assert s.count(old) == count, (f, old, s.count(old))
        s = s.replace(old, new)
    p.write_text(s, encoding='utf-8', newline='\n')

change('deploy/router/portal_tls.py', [(
    'OPERATION_TIMEOUT_NS: Final[int | None] = None\nRETIREMENT_TIMEOUT_NS: Final[int | None] = None',
    '# Fail-closed engineering margins informed by native observations, not measured\n'
    '# maxima, SLOs or renewal-calendar intervals; explicit None still holds.\n'
    'OPERATION_TIMEOUT_NS: Final[int | None] = 5_000_000_000\n'
    'RETIREMENT_TIMEOUT_NS: Final[int | None] = 1_000_000_000', 1)])
change('tests/unit/deploy/test_portal_tls.py', [(
    'def test_default_unmeasured_root_owner_holds_without_file_network_or_fork_effects()',
    'def test_explicit_none_root_owner_holds_without_file_network_or_fork_effects()', 1), (
    'cast("tls.NativeKernel", NoEffects()), cast("kernel.Supervisor", MetadataSupervisor())\n',
    'cast("tls.NativeKernel", NoEffects()),\n'
    '        cast("kernel.Supervisor", MetadataSupervisor()),\n'
    '        operation_timeout_ns=None,\n'
    '        retirement_timeout_ns=None,\n', 1), (
    'def test_original_30day_renewal_boundary_does_not_supply_an_operation_budget()',
    'def test_original_30day_renewal_boundary_is_independent_of_finite_operation_policy()', 1), (
    'assert tls.OPERATION_TIMEOUT_NS is None\n    assert tls.RETIREMENT_TIMEOUT_NS is None',
    'assert tls.OPERATION_TIMEOUT_NS == 5_000_000_000\n'
    '    assert tls.RETIREMENT_TIMEOUT_NS == 1_000_000_000\n'
    '    assert tls.RENEW_BEFORE_NS > tls.OPERATION_TIMEOUT_NS > tls.RETIREMENT_TIMEOUT_NS', 1)])

change('tests/unit/service/default_ca_native_controls.py', [(
    'def _save_cancel_report(\n',
    'def _production_budgets(owner: tls.Owner) -> dict[str, int | None]:\n'
    '    """Actual configured policy, independent of measurement/acceptance claims."""\n'
    '    return {\n'
    '        "operation_timeout_ns": owner.operation_ns,\n'
    '        "retirement_timeout_ns": owner.retirement_ns,\n'
    '    }\n\n\n'
    'def _save_cancel_report(\n', 1), (
    '    observations: dict[str, object],\n) -> None:',
    '    observations: dict[str, object],\n    owner: tls.Owner,\n) -> None:', 1), (
    '"production_budgets": None,', '"production_budgets": _production_budgets(owner),', 3), (
    'unqualified = tls.Owner(kernel, supervisor)',
    'unqualified = tls.Owner(\n'
    '            kernel, supervisor, operation_timeout_ns=None, retirement_timeout_ns=None\n'
    '        )', 1), (
    '"DEFAULT_NONE_MUST_HOLD_BEFORE_EFFECTS"', '"EXPLICIT_NONE_MUST_HOLD_BEFORE_EFFECTS"', 1), (
    '            operation_timeout_ns=WAIT_NS,\n            retirement_timeout_ns=WAIT_NS,\n', '', 1), (
    '_save_cancel_report(cancelling, socket_facts, _timing_report(owner, observations))',
    '_save_cancel_report(cancelling, socket_facts, _timing_report(owner, observations), owner)', 1), (
    '"default_none_held": True', '"explicit_none_held": True', 1)])
# The outer collector has the actual parsed Owner report, not the Owner instance.
p = W / 'tests/unit/service/default_ca_native_controls.py'
s = p.read_text()
start = s.index('def run_controls(')
prefix, collector = s[:start], s[start:]
assert collector.count('"production_budgets": _production_budgets(owner),') == 1
collector = collector.replace('"production_budgets": _production_budgets(owner),', '"production_budgets": owner_report["production_budgets"],')
p.write_text(prefix + collector, encoding='utf-8', newline='\n')

change('scripts/linux_default_ca_control.py', [(
    'def _valid_cancel(value: object) -> bool:',
    'def _valid_budgets(value: object) -> bool:\n'
    '    policy = _shape(value, "operation_timeout_ns retirement_timeout_ns")\n'
    '    return policy is not None and all(\n'
    '        type(policy[name]) is int and policy[name] == expected\n'
    '        for name, expected in (\n'
    '            ("operation_timeout_ns", 5_000_000_000),\n'
    '            ("retirement_timeout_ns", 1_000_000_000),\n'
    '        )\n'
    '    )\n\n\n'
    'def _valid_cancel(value: object) -> bool:', 1), (
    '            ("production_budgets", None),\n', '', 3), (
    'if cancelled is None or any(',
    'if cancelled is None or not _valid_budgets(cancelled["production_budgets"]) or any(', 1), (
    'if report is None or any(',
    'if report is None or not _valid_budgets(report["production_budgets"]) or any(', 1), (
    'if owner is None or any(',
    'if owner is None or not _valid_budgets(owner["production_budgets"]) or any(', 1), (
    'default_none_held', 'explicit_none_held', 2)])

p = W / 'tests/unit/service/test_default_ca_native_controls.py'
with p.open('a', encoding='utf-8', newline='\n') as f:
    f.write('''


def test_actual_owner_budget_report_roundtrip_and_closed_policy_rejection() -> None:
    """Metadata only: actual Owner defaults/producer through the host wire grammar."""
    from scripts import linux_default_ca_control as grammar

    class MetadataSupervisor:
        clock = kernel.NativeClock()

    owner = tls.Owner(
        cast("tls.NativeKernel", kernel), cast("kernel.Supervisor", MetadataSupervisor())
    )
    assert not owner.owns_job()
    policy = control._production_budgets(owner)
    assert policy["operation_timeout_ns"] == owner.operation_ns == tls.OPERATION_TIMEOUT_NS
    assert policy["retirement_timeout_ns"] == owner.retirement_ns == tls.RETIREMENT_TIMEOUT_NS
    decoded = json.loads(json.dumps(policy))
    assert grammar._valid_budgets(decoded)
    for malformed in (
        None,
        {**decoded, "operation_timeout_ns": None},
        {**decoded, "retirement_timeout_ns": True},
        {**decoded, "operation_timeout_ns": control.WAIT_NS},
        {**decoded, "unapproved": 1},
    ):
        assert not grammar._valid_budgets(malformed)
    explicit_none = tls.Owner(
        cast("tls.NativeKernel", kernel),
        cast("kernel.Supervisor", MetadataSupervisor()),
        operation_timeout_ns=None,
        retirement_timeout_ns=None,
    )
    assert not grammar._valid_budgets(control._production_budgets(explicit_none))
    assert not owner.owns_job() and not explicit_none.owns_job()
''')

note = '- 2026-11-25 / P6 finite Source17 policy: actual native observations inform fail-closed engineering operation5s/retirement1s margins; they do not measure maxima, SLO/p99 or acceptance. Keep renewal/calendar and functional waits separate, explicit None refusal tested, native positives use actual defaults and public reports read the configured Owner values. Closed host grammar rejects None, booleans, borrowed functional deadlines and foreign fields. Historical7244 None/WAIT reports stay immutable; no lifecycle, FD, clock or acceptance waiver.\n\n'
for fn in ['docs/spec/lessons.md', 'docs/spec/mistakes-ledger.md']:
    p = W / fn
    s = p.read_text(encoding='utf-8')
    p.write_text(note + s, encoding='utf-8', newline='\n')
p = W / 'docs/HANDOFF.md'
s = p.read_text(encoding='utf-8')
p.write_text('- **P6 finite Source17 SOURCE5 implemented / runtime UNRUN, 2026-11-25:** Claim759e7f9 and ONE terminal official sync preceded source. Only constants5_000_000_000ns/1_000_000_000ns and explanatory policy comment, explicit-None negative/renewal independence, actual-default native Owner+actual configured policy report, matching closed host grammar and one genuine producer-to-grammar regression changed. Operation/lifecycle bodies, original deadlines, cancellation, real FD/UID security and bootstrap pins held; historical7244 running source/report immutable. Values are authorized engineering margins, not observed maxima/SLO or accepted-image timing. Static/original full PG and ONE changed Linux boundary DIAG follow; no known-HYG broad B or target/native/build.\n\n'+s,encoding='utf-8',newline='\n')
print('APPLIED', W)
