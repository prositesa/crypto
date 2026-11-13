"""Correct recorded static errors without running or importing product code."""
from pathlib import Path

E=Path(__file__).parent
p=E/'query_store_methods.py.txt'
t=p.read_text(encoding='utf-8')
end=t.index('    def _read_native_primary_stage(')
t=t[end:]
p.write_text(t,encoding='utf-8')
p=E/'query_source_methods.py.txt'
t=p.read_text(encoding='utf-8')
t=t.replace('if life.revoked or life.clock.monotonic_ns() >= life.deadline_ns:', 'if cast("object", life.revoked) is not False or life.clock.monotonic_ns() >= life.deadline_ns:')
t=t.replace('loan.role != "RECEIVER" or loan.method != "order_by_client_id"', 'cast("object", loan.role) != "RECEIVER" or cast("object", loan.method) != "order_by_client_id"')
t=t.replace('        state = "READY" if fresh and verified and not remaining else "HELD"', '        state: Literal["READY", "HELD"] = "READY" if fresh and verified and not remaining else "HELD"')
p.write_text(t,encoding='utf-8')
p=E/'assemble_runtime_source.py'
t=p.read_text(encoding='utf-8')
t=t.replace('captured = _check_native_paper_query(loan, caller=False, current=False)\\n        del _QUERY_INPUTS[captured]', 'query_captured = _check_native_paper_query(loan, caller=False, current=False)\\n        del _QUERY_INPUTS[query_captured]')
t=t.replace('source = once(source, "        NativePaperRiskRepository,\\n", "        NativePaperRiskRepository,\\n        NativePaperSourceV2,\\n")', 'source = once(source, "    from trader.risk.paper_prepared import _RuntimeMetadata\\n", "    from trader.risk.paper_prepared import _RuntimeMetadata\\n    from trader_domain.risk_inputs import NativePaperSourceV2\\n")')
p.write_text(t,encoding='utf-8')
p=E/'assemble_boot_custody.py'
t=p.read_text(encoding='utf-8')
t=t.replace('        value = query_slot.__get__(metadata, metadata_kind)', '        value = cast("tuple[FunctionType, FunctionType, FunctionType]", query_slot.__get__(metadata, metadata_kind))')
p.write_text(t,encoding='utf-8')
print('recorded own Mypy errors corrected in cache templates; original read-check reused')
