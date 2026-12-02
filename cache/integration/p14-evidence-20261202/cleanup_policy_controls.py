"""Reconcile only controls for explicitly removed P14 quarantine/native-budget fences."""
import ast
from pathlib import Path

ROOT = Path('C:/Users/NSDAA/CRYPTO/.cache/integration/p14-policy-simplification-e4de-20261202')


def drop_functions(text, names):
    lines = text.splitlines(keepends=True)
    spans = []
    for node in ast.parse(text).body:
        if isinstance(node, (ast.ClassDef, ast.FunctionDef)) and node.name in names:
            start = min([node.lineno, *(item.lineno for item in node.decorator_list)])
            spans.append((start - 1, node.end_lineno))
    assert len(spans) == len(names)
    for start, end in reversed(spans):
        del lines[start:end]
    return ''.join(lines)


def drop_cases(text, names):
    lines = text.splitlines(keepends=True)
    spans = []
    for node in ast.walk(ast.parse(text)):
        if not isinstance(node, ast.Call):
            continue
        label = node.args[0].value if node.args and isinstance(node.args[0], ast.Constant) else None
        ids = [item.value.value for item in node.keywords if item.arg == 'id' and isinstance(item.value, ast.Constant)]
        if label in names or any(item in names for item in ids):
            spans.append((node.lineno - 1, node.end_lineno))
    assert len(spans) == len(names), (names, spans)
    for start, end in sorted(spans, reverse=True):
        del lines[start:end]
    return ''.join(lines)


path = ROOT / 'tests/unit/learn/test_learn_admission.py'
text = drop_functions(path.read_text(encoding='utf-8'), {
    '_overspent_budget', 'test_a_forged_quarantine_verdict_is_refused',
    'test_a_quarantine_verdict_with_a_foreign_count_type_is_refused',
})
text = drop_cases(text, {'quarantined_vector', 'quarantine_unknown', 'quarantine_unknown_read_as_clear', 'budget_mutated_past_its_invariant'})
for line in (
    '    QUARANTINE_WINDOW_NS,\n', '    QuarantineVerdict,\n',
    '    RollbackEvent,\n', '    quarantine_after_rollbacks,\n',
    'FORGED_BUDGET: Final = _overspent_budget()\n',
    'QUARANTINE_CLEAR: Final = quarantine_after_rollbacks((), VECTOR, NOW)\n',
    '    quarantine: Any = _ABSENT,\n',
    '        quarantine=QUARANTINE_CLEAR if quarantine is _ABSENT else quarantine,\n',
):
    assert line in text, line
    text = text.replace(line, '')
text = text.replace(', quarantine=None', '').replace('        quarantine=None,\n', '')
text = text.replace('from trader_domain.learn_rollback import (\n)\n', '')
start = text.index('    with pytest.raises(ValueError, match=r"another vector or time"):\n', text.index('def test_a_foreign_quarantine_study_or_budget_is_refused'))
end = text.index('    with pytest.raises(ValueError, match=r"another gate policy"):', start)
text = text[:start] + text[end:]
text = text.replace('test_a_foreign_quarantine_study_or_budget_is_refused', 'test_a_foreign_study_or_budget_is_refused')
start = text.index('    assert (FORGED_BUDGET.alpha,')
end = text.index('\n\ndef _forged(', start)
text = text[:start] + text[end:]
start = text.index('FORGED_QUARANTINES: Final = [')
end = text.index('\ndef test_the_scope_overlap_is_symmetric_with_wildcards()', start)
text = text[:start] + text[end:]
text = text.replace('test_retirement_is_reported_and_counts_both_setback_kinds', 'test_retirement_is_reported_and_counts_all_three_strike_kinds')
text = text.replace('        setback("DEMOTE", "chg-1", NOW - 90 * DAY_NS),', '        setback("OFF", "chg-1", NOW - 90 * DAY_NS),')
text += '''\n\ndef test_two_old_rollbacks_do_not_add_a_cancelled_vector_hold() -> None:
    history = (
        setback("ROLLBACK", "chg-old", NOW - 25 * DAY_NS),
        setback("ROLLBACK", "chg-new", NOW - 15 * DAY_NS),
    )
    result = admit(setbacks=history, s1=study_with(**LATER_STUDY))
    assert (result.admitted, result.setbacks_in_window) == (True, 2)
    assert (result.refusals, result.unknown) == ((), ())
'''
compile(text, str(path), 'exec')
path.write_text(text, encoding='utf-8')

path = ROOT / 'tests/unit/learn/test_learn_rollback.py'
text = path.read_text(encoding='utf-8')
start = text.index('# --- quarantine ')
end = text.index('# --- seeded paired-CUSUM world', start)
text = text[:start] + text[end:]
text = text.replace('    QUARANTINE_WINDOW_NS,\n', '').replace('    quarantine_after_rollbacks,\n', '').replace('    RollbackEvent,\n', '')
text = text.replace('LE10 rollback triggers RB1-RB10 and the rollback quarantine', 'LE10 rollback triggers RB1-RB10')
compile(text, str(path), 'exec')
path.write_text(text, encoding='utf-8')

path = ROOT / 'tests/unit/learn/test_learn_report.py'
text = drop_functions(path.read_text(encoding='utf-8'), {
    'check_quarantine_follows_the_rollback_count', 'test_quarantine_follows_the_rollback_count',
    'test_a_wrong_quarantine_limit_is_caught',
})
text = text.replace('    QuarantineRow,\n', '')
start = text.index('def expected_rollback_rows()')
end = text.index('\n\ndef expected_daily()', start)
text = text[:start] + '''def expected_rollback_rows() -> list[dict[str, object]]:
    """Actual events in the report window; historical vectors impose no extra hold."""
    return [
        {"vector_hash": VEC_1, "at_ns": DAY_START + 3 * HOUR},
        {"vector_hash": VEC_2, "at_ns": DAY_START + 4 * HOUR},
    ]
''' + text[end:]
text = text.replace('    events_rows, quarantine_rows = expected_rollback_rows()', '    events_rows = expected_rollback_rows()')
text = text.replace('            "quarantine": quarantine_rows,\n', '')
text = text.replace(', quarantine=()', '')
compile(text, str(path), 'exec')
path.write_text(text, encoding='utf-8')
