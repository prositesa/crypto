"""Apply only the P14-owned approved quarantine/budget cleanup on its private carrier."""
import ast
from pathlib import Path

ROOT = Path('C:/Users/NSDAA/CRYPTO/.cache/integration/p14-policy-simplification-e4de-20261202')


def remove_definitions(text, names):
    lines = text.splitlines(keepends=True)
    spans = []
    for node in ast.parse(text).body:
        if isinstance(node, (ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef)) and node.name in names:
            start = min([node.lineno, *(item.lineno for item in node.decorator_list)])
            spans.append((start - 1, node.end_lineno))
    assert len(spans) == len(names), names
    for start, end in reversed(spans):
        del lines[start:end]
    return ''.join(lines)


def replace(text, old, new=''):
    assert old in text, old
    return text.replace(old, new)


path = ROOT / 'src/trader_domain/learn_admission.py'
text = remove_definitions(path.read_text(encoding='utf-8'), {'_quarantined', '_rebuilt_budget'})
text = replace(text, 'from trader_domain.learn_rollback import (\n    QUARANTINE_ROLLBACKS,\n    QUARANTINE_WINDOW_NS,\n    QuarantineVerdict,\n)\n')
text = replace(text, '    VECTOR_QUARANTINED = "VECTOR_QUARANTINED"\n')
text = replace(text, '    """One recorded rollback or demotion."""', '    """One OFF, ROLLBACK or DEMOTE strike in the single retirement history."""')
text = replace(text, '    kind: Literal["ROLLBACK", "DEMOTE"]', '    kind: Literal["OFF", "ROLLBACK", "DEMOTE"]')
text = replace(text, '    """Rollbacks and demotions of the lineage in the trailing window, both ends inclusive."""', '    """All three strike kinds in the lineage window, both ends inclusive."""')
text = replace(text, '    rebuilt = _rebuilt_budget(budget)\n    if not _own_budget(rebuilt, gate):', '    if not _own_budget(budget, gate):')
text = replace(text, '    return rebuilt\n', '    return budget\n')
text = replace(text, '    quarantine: QuarantineVerdict | None,\n')
text = replace(text, '        AdmissionRefusal.VECTOR_QUARANTINED: _quarantined(\n            quarantine, candidate.vector_hash, facts.now_ns\n        ),\n')
text = replace(text, '            quarantine=quarantine,\n')
text = replace(text, 'doubled evidence of an ESTIMATE-carried LOOSEN), 5.7 (quarantine by vector hash) and 3.3 G4', 'doubled sample floors for ESTIMATE-labelled features) and 3.3 G4')
text = replace(text, 'only rebuilds the budget it is given, so the ELondBudget invariants hold for the state it reads.', 'reads the constructed budget without changing or rebuilding its immutable DATA.')
text = replace(text, '  book drawdown at or above the hold level) and a LOOSEN of a quarantined vector hash;', '  book drawdown at or above the hold level);')
text = replace(text, '  it count; 3 rollbacks or demotions of the lineage in 90 days retire the lineage;', '  it count; 3 OFF, ROLLBACK or DEMOTE strikes in 90 days retire the lineage;')
text = replace(text, "  candidate's variant (above). The budget is rebuilt through its constructor\n  first, so a budget mutated past its invariants (more discoveries than tests) is refused,\n  never read. An inconsistent verdict is a DATA error.\n* the quarantine verdict is re-derived from its measured rollback count; a flag that disagrees\n  with the count is refused as an inconsistent verdict, never trusted.", "  candidate's variant (above). External budget construction and actual journal epoch custody\n  remain required; an inconsistent evidence verdict is refused.")
text = replace(text, '    quarantine key of PLAN 5.7).', '    immutable vector identity).')
text = replace(text, '    from; it is rebuilt through its constructor and only read, never advanced) and\n    ``quarantine`` the learn_rollback verdict of the candidate\'s vector hash at now (required\n    for a LOOSEN).', '    from; it is only read, never advanced).')
compile(text, str(path), 'exec')
path.write_text(text, encoding='utf-8')

path = ROOT / 'src/trader_domain/learn_rollback.py'
text = remove_definitions(path.read_text(encoding='utf-8'), {'QuarantineVerdict', 'quarantine_after_rollbacks'})
text = replace(text, 'LE10 probation rollback triggers RB1-RB10 and the rollback quarantine (pure L0).', 'LE10 probation rollback triggers RB1-RB10 (pure L0).')
text = replace(text, 'QUARANTINE_WINDOW_NS: Final = 30 * DAY_NS\n"""PLAN 5.7: a parameter vector rolled back twice within 30 days is quarantined by hash."""\nQUARANTINE_ROLLBACKS: Final = 2\n')
compile(text, str(path), 'exec')
path.write_text(text, encoding='utf-8')

path = ROOT / 'src/trader_domain/learn_report.py'
text = remove_definitions(path.read_text(encoding='utf-8'), {'QuarantineRow'})
text = replace(text, '    QUARANTINE_ROLLBACKS,\n')
text = replace(text, '    quarantine_after_rollbacks,\n')
text = replace(text, '    quarantine: Annotated[tuple[QuarantineRow, ...], Field(max_length=MAX_REPORT_ROWS)]\n')
text = replace(text, '            [(row.vector_hash,) for row in self.quarantine],\n')
start = text.index('    last_ns = window.end_ns - 1\n', text.index('def _rollback_section('))
end = text.index('    evaluated = sorted(\n', start)
text = text[:start] + text[end:]
text = replace(text, '        quarantine=quarantine,\n')
text = replace(text, '    clear. The quarantine rows use the full history up to the window\'s last nanosecond.', '    clear. Approved rollback cooldown, fresh evidence and strike history remain separate.')
compile(text, str(path), 'exec')
path.write_text(text, encoding='utf-8')
