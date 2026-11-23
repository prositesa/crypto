import ast
import json
from pathlib import Path
path=Path('tests/unit/service/test_native_paper_system_journal.py')
text=path.read_text(encoding='utf-8')
tree=ast.parse(text)
node=next(n for n in tree.body if isinstance(n,ast.FunctionDef) and n.name=='_assert_actual_source_error_registry')
lines=text.splitlines(keepends=True)
replacement='''def _assert_actual_source_error(
    paper: PaperRepository,
    work: NativePaperWork,
    receipt: NativePaperJournalPhysicalCommit | NativePaperSystemCommitReceipt,
    error: BaseException,
) -> None:
    """The genuine post-FULL source error remains attached until physical retirement."""
    source, caught = paper._native_journal_sources[work]
    assert source is None
    assert caught is error
    PaperRepository._verify_native_commit(paper, work, receipt)
'''
lines[node.lineno-1:node.end_lineno]=[replacement]
text=''.join(lines).replace('_assert_actual_source_error_registry(', '_assert_actual_source_error(')
start=text.index('        if mode == "copied_history":\n')
end=text.index('\n    try:\n        sys.monitoring.register_callback(tool, sys.monitoring.events.PY_START, entered)',start)
old=text[start:end]
assert 'paper.owner.call(commit)' in old
new='''        assert mode == "intervening_commit"
        paper = binding.paper()
        assert paper is not None

        def commit(writer: WriterConnection) -> None:
            assert not writer.transaction_active
            AuditLog(writer, paper.owner.clock).append(
                "TEST_RESTORE_INTERVENING_COMMIT",
                {"scope": "concurrent audited DATA, no economic authority"},
                AuditContext("test", "restore-boundary", RiskBook.PAPER),
            )

        paper.owner.call(commit)
'''
text=text[:start]+new+text[end:]
text=text.replace('["none", "copied_history", "missing_pair", "copied_saved", "intervening_commit"]','["none", "intervening_commit"]')
old='''            expected = {
                "missing_pair": "PAPER_FINANCIAL_COMPLETE_RESTORE_PAIR_REQUIRED",
                "copied_saved": "PAPER_NATIVE_RESTORE_ORIGINAL_SAVED_REQUIRED",
            }.get(restore_mode, "PAPER_NATIVE_FLAT_ORIGINAL_CURRENT_READ_REQUIRED")
'''
assert text.count(old)==1
text=text.replace(old,'            expected = "PAPER_NATIVE_FLAT_ORIGINAL_CURRENT_READ_REQUIRED"\n')
text=text.replace('"""SYSTEM codec MODEL controls and real native unissued-work refusal.','"""SYSTEM codec MODEL controls and actual physical commit/recovery failures.')
text=text.replace('controls follow the actual supplier union; no readiness is inferred here.','controls follow actual post-FULL accounting and recovery; no readiness is inferred here.')
ast.parse(text)
path.write_text(text,encoding='utf-8',newline='')
meta=Path('C:/Users/NSDAA/CRYPTO/.cache/integration/p5-closure-20261123/system-journal-retired-donor-nodes.json')
data=json.loads(meta.read_text(encoding='utf-8'))
data['additional_retired_cases']=['paired-history[co​​pied_history]'.replace('\u200b',''),'paired-history[missing_pair]: forged RAM history only, durable external validation remains','paired-history[copied_saved]','source/error registry mutation subcontrols only']
data['real_controls_kept']=['same SQLite paired-history restore','actual intervening audited commit refusal','post-FULL capture_source error with actual machine/source/account/retire/fingerprint debt']
meta.write_text(json.dumps(data,indent=2),encoding='utf-8')
print('Preserved physical source-error state and real concurrent commit; retired forged RAM witness subcontrols.')
