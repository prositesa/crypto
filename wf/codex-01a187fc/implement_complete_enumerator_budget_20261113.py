from pathlib import Path
import ast
import hashlib
import json
import os
import subprocess

R = Path('C:/Users/NSDAA/CRYPTO')
W = R / '.claude/worktrees/wf_716d3a0b-6d1-1'
E = R / '.cache/claude-85437152/p5-primary-receiver/r6-complete-enumerator-budget-v1'
env = dict(os.environ, GIT_OPTIONAL_LOCKS='0')
def git(*args):
    return subprocess.run(['git', '-c', 'core.fsmonitor=false', *args], cwd=W, env=env, check=True, capture_output=True).stdout
assert git('rev-parse', 'HEAD').decode().strip() == 'b41eaa684645d7ea90bd43304d449ab847323459'
assert not git('status', '--porcelain', '--', '.', ':(exclude)deploy/router/bootstrap.toml')
names = ['src/trader/store/repos/paper_risk.py', 'tests/unit/service/test_native_paper_primary_effect_receiver.py']
before = {}
for name in names:
    raw = (W / name).read_bytes()
    with (E / (name.replace('/', '__') + '.BEFORE')).open('xb') as f:
        f.write(raw)
    before[name] = raw

name = names[0]
s = before[name].decode('utf-8').replace('\r\n', '\n')
start = s.index('    def primary_effects_pending(')
end = s.index('    def complete_primary_effect_pending(', start)
segment = s[start:end]
assert segment.count('        for row in rows:\n') == 2
segment = segment.replace('        for row in rows:\n', '        for row in rows:\n            writer.check_read_budget()\n')
old = '        listed = {debt.publication_id: debt for debt in debts}\n        for publication_id, (_row, done) in completed.items():\n'
new = '        listed: dict[str, PaperPrimaryEffectDebt] = {}\n        for debt in debts:\n            writer.check_read_budget()\n            listed[debt.publication_id] = debt\n        for publication_id, (_row, done) in completed.items():\n            writer.check_read_budget()\n'
assert segment.count(old) == 1
segment = segment.replace(old, new, 1)
old_return = '        return tuple(debt for debt in debts if debt.publication_id not in completed)\n'
new_return = '        pending: list[PaperPrimaryEffectDebt] = []\n        for debt in debts:\n            writer.check_read_budget()\n            if debt.publication_id not in completed:\n                pending.append(debt)\n        return tuple(pending)\n'
assert segment.count(old_return) == 1
segment = segment.replace(old_return, new_return, 1)
new_source = s[:start] + segment + s[end:]
inverse = segment.replace(new_return, old_return, 1).replace(new, old, 1).replace('        for row in rows:\n            writer.check_read_budget()\n', '        for row in rows:\n')
assert s[:start] + inverse + s[end:] == s
assert (W / name).read_bytes() == before[name]
(W / name).write_bytes(new_source.encode('utf-8'))

name = names[1]
s = before[name].decode('utf-8').replace('\r\n', '\n')
s = s.replace('import sqlite3\n', 'import sqlite3\nimport sys\n', 1)
s = s.replace('    from collections.abc import Callable\n', '    from collections.abc import Callable\n    from typing import Literal\n', 1)
anchor = '\ndef _product_refuses_real_debts(\n'
helper = '''
class _EnumeratorBudgetCutError(Exception):
    """Interrupt only an explicit checkpoint in the original enumerator."""


def _assert_enumerator_budget_cut(
    paper: PaperRepository,
    writer: WriterConnection,
    expected: _Debts,
    phase: Literal["event_rows", "listed", "completed", "remaining", "completion_rows"],
) -> None:
    """Cut one original loop, then require the full same result without any writes.

    The event-row call uses genuine debts. The other calls use the existing,
    explicitly SYNTHETIC completion DATA and do not qualify a discharge rule.
    Removing the named loop's checkpoint must make its expected cut fail: SQL
    budget callbacks have a different immediate caller and cannot satisfy it.
    """
    journal, publication = _current(paper, writer)
    assert journal.primary_effects_pending(writer, publication) == expected
    before = paper._fingerprint(writer)
    error = _EnumeratorBudgetCutError(phase)
    fired = False

    def budget() -> None:
        nonlocal fired
        frame = sys._getframe(2)
        local = frame.f_locals
        hit = False
        if frame.f_code is type(journal).primary_effects_pending.__code__:
            if phase == "event_rows":
                hit = "row" in local and "completed" not in local
            elif phase == "listed":
                hit = "listed" in local and "publication_id" not in local
            elif phase == "completed":
                hit = "publication_id" in local and "pending" not in local
            elif phase == "remaining":
                hit = "pending" in local
        elif frame.f_code is type(journal)._primary_effect_completions.__code__:
            hit = phase == "completion_rows" and "row" in local
        if hit:
            fired = True
            raise error

    with pytest.raises(_EnumeratorBudgetCutError) as caught, writer.read_budget(budget):
        journal.primary_effects_pending(writer, publication)
    assert fired and caught.value is error
    assert journal.primary_effects_pending(writer, publication) == expected
    assert journal._publication is publication
    assert paper._fingerprint(writer) == before

'''
assert s.count(anchor) == 1
s = s.replace(anchor, '\n' + helper + anchor, 1)
original = '''    """PRODUCT part. Mutant: discharge VERIFY_ORDER in the table -> every assert here RED."""
    journal, publication = _current(paper, writer)
    assert journal.primary_effects_pending(writer, publication) == debts
'''
changed = original + '    _assert_enumerator_budget_cut(paper, writer, debts, "event_rows")\n'
assert s.count(original) == 1
s = s.replace(original, changed, 1)
old_call = '''        last = journal.complete_primary_effect_pending(writer, publication, **_identity(debts[-1]))
        assert journal.primary_effects_pending(writer, publication) == debts[:-1]
'''
new_call = old_call + '''        _assert_enumerator_budget_cut(paper, writer, debts[:-1], "listed")
        _assert_enumerator_budget_cut(paper, writer, debts[:-1], "completed")
        _assert_enumerator_budget_cut(paper, writer, debts[:-1], "remaining")
        _assert_enumerator_budget_cut(paper, writer, debts[:-1], "completion_rows")
'''
assert s.count(old_call) == 1
s = s.replace(old_call, new_call, 1)
ast.parse(s)
assert (W / name).read_bytes() == before[name]
(W / name).write_bytes(s.encode('utf-8'))
rule = '2026-11-13 COMPLETE journal enumeration: Bound the original event/debt/completion loops, including in-memory dictionary and final debt filtering. A causal checkpoint control must select the immediate original caller, so a later SQL callback cannot falsely prove a missing loop checkpoint. Retain complete-row verification, order, current-publication checks and strict original retry equality; existing synthetic completion DATA never becomes real discharge acceptance.'
for name in ('AGENTS.md', 'docs/spec/mistakes-ledger.md'):
    p = W / name
    raw = p.read_bytes()
    text = raw.decode('utf-8').replace('\r\n', '\n')
    assert rule not in text and p.read_bytes() == raw
    p.write_bytes((text + '\n\n' + rule + '\n').encode('utf-8'))
p = W / 'docs/HANDOFF.md'
raw = p.read_bytes()
text = raw.decode('utf-8').replace('\r\n', '\n')
text = text.replace('COMPLETE enumerator budget source IN PROGRESS.', 'COMPLETE enumerator source adds five original loop checkpoints, with five causal controls on existing genuine/synthetic DATA paths; static/runtime UNRUN.', 1)
assert p.read_bytes() == raw
p.write_bytes(text.encode('utf-8'))
(E / 'SOURCE_REPAIR.json').write_text(json.dumps({'base': 'b41eaa684645d7ea90bd43304d449ab847323459', 'product_exact_inverse': True, 'source_scope': 'Two original methods, five loop checkpoints; no original predicate/debt ordering/discharge rule changed', 'controls': 'One changed existing receiver scenario, five causal cuts/retries; completion DATA remains synthetic, not positive acceptance', 'files': {n: hashlib.sha256((W / n).read_bytes()).hexdigest() for n in names}, 'status': 'SOURCE_ONLY_STATIC_RUNTIME_UNRUN'}, indent=2) + '\n', encoding='utf-8')
print('SOURCE_READY_FOR_STATIC_CHECKS', flush=True)
