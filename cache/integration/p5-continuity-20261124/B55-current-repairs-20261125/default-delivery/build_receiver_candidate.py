from pathlib import Path
import ast
import json

R = Path('C:/Users/NSDAA/.codex/worktrees/d4ff/CRYPTO')
OUT = R / '.cache/p5-default-contract-repairs-20261125'
name = 'tests/unit/service/test_native_paper_primary_effect_receiver.py'
path = OUT / 'candidate' / name
before = (OUT / 'before' / name).read_text(encoding='utf-8')
assert path.read_text(encoding='utf-8') == before
s = (OUT / 'dependency-v1/candidate.py').read_text(encoding='utf-8')

def locate(value, name):
    node, = [n for n in ast.parse(value).body if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef)) and n.name == name]
    lines = value.splitlines(keepends=True)
    start = min([node.lineno] + [n.lineno for n in node.decorator_list]) - 1
    return node, start, ''.join(lines[start:node.end_lineno])

node, start, body = locate(s, '_receiver_scenario')
body = body.replace('        system_cases._actual_setting_chain(active, initial_inputs) as actual,\n', '        system_cases._actual_setting_chain(active, initial_inputs) as actual,\n        system_cases._live_setting_peer(actual),\n', 1)
body = body.replace('        original, case = actual.original, active.case\n', '        case = active.case\n', 1)
old = '''        # The original producers, in the order of ``_actual_primary_scenario``.
        intake = await original.intake.evaluate(
            original.intent,
            actor_cases._ActualPaperOccupancy(actual.records).occupied(original.intent),
        )
        assert intake.answer is not None, ("BEFORE_PRIMARY_P4", intake.refusal)
        approval = intake.answer.approval
        assert approval is not None, ("BEFORE_PRIMARY_APPROVAL", intake.answer.verdict)
        approval.verify()
        await primary_cases._complete_original_setting_with_identity_oracles(actual, deadline())
        report = await actual.engine.submit(original.intent, deadline_ns=deadline())
'''
new = '''        # Reuse the real setting/intake observations, then a separate production submit.
        # These helpers retain the original approval/setting identity and FULL assertions.
        await primary_cases._prepare_original_primary_for_source_error(actual)
        report, _submit_deadline = await primary_cases._submit_primary_after_setting_as_production(
            actual
        )
'''
assert body.count(old) == 1
body = body.replace(old, new)
assert body.count('case.owner.machine_snapshot() is machine') == 3
body = body.replace('case.owner.machine_snapshot() is machine', 'case.owner.machine_snapshot() == machine')
lines = s.splitlines(keepends=True)
lines[start:node.end_lineno] = [body]
s = ''.join(lines)

node, start, body = locate(s, 'test_actual_primary_debts_are_refused_and_synthetic_completion_is_durable_and_reverified')
needle = ') -> None:\n    with ('
assert body.count(needle) == 1
body = body.replace(needle, ') -> None:\n    initial_inputs = system_cases._functional_system_source_error_inputs(initial_inputs)\n    with (', 1)
lines = s.splitlines(keepends=True)
lines[start:node.end_lineno] = [body]
s = ''.join(lines)

node, start, body = locate(s, 'test_genuine_volatile_publication_before_full_is_judged_by_content')
needle = '    async def scenario() -> None:\n'
assert body.count(needle) == 1
body = body.replace(needle, '    initial_inputs = system_cases._functional_system_source_error_inputs(initial_inputs)\n\n' + needle, 1)
fragment = ast.parse(body)
fresh, = [n for n in ast.walk(fragment) if isinstance(n, ast.Await) and isinstance(n.value, ast.Call) and isinstance(n.value.func, ast.Name) and n.value.func.id == '_fresh_actual_manual_funding']
targets = [n for n in ast.walk(fragment) if isinstance(n, ast.With) and n.lineno > fresh.lineno]
target = min(targets, key=lambda n:n.lineno)
lines = body.splitlines(keepends=True)
indent = len(lines[target.lineno - 1]) - len(lines[target.lineno - 1].lstrip())
block = lines[target.lineno - 1:target.end_lineno]
lines[target.lineno - 1:target.end_lineno] = [' ' * indent + 'async with system_cases._live_setting_peer(actual):\n'] + ['    ' + line if line.strip() else line for line in block]
body = ''.join(lines)
lines = s.splitlines(keepends=True)
lines[start:node.end_lineno] = [body]
s = ''.join(lines)
ast.parse(s)
path.write_text(s, encoding='utf-8', newline='\n')
plan_path = OUT / 'change-plan.json'
plan = json.loads(plan_path.read_text())
plan['changes'].extend([
    {'definition':'_synthetic_rollback_then_completion','reason':'Earlier immutable helper packet: retrieve actual replay-current publication after four budget-cut sync controls; whole DATA equality and every original assertion held.'},
    {'definition':'_receiver_scenario','reason':'Actual stale precondition: reuse existing genuine setting/approval observations, live external peer and separate production submit helper. Retain all real debt/rollback/synthetic/V1/strict replay assertions; compare machine contents after actual replay rather than allocation identity.'},
    {'definition':'test_actual_primary_debts_are_refused_and_synthetic_completion_is_durable_and_reverified','reason':'Offloop existing audited READ/WRITE functional wait setup; original product limits and actual underlying subject retained.'},
    {'definition':'test_genuine_volatile_publication_before_full_is_judged_by_content','reason':'After the original refresh helper intentionally quiets its fake external peer, keep that real peer live during held DECISION and actual clock-retry. No clock/quality metadata fabricated or limits extended; all original stale/no-effect/FULL/receipt/count assertions held.'},
])
plan_path.write_text(json.dumps(plan,indent=2)+'\n',encoding='utf-8')
print('Receiver candidate combines exact helper dependency and live genuine peer setup')
