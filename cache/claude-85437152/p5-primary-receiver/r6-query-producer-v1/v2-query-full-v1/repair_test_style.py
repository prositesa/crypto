"""Finite test-only style corrections; preserved first static result remains RED."""
from pathlib import Path
import ast

p = Path(__file__).parent / "candidate/tests/unit/store/test_paper_primary_effect_completion_v2_full.py"
s = p.read_text(encoding="utf-8")
s = s.replace("_OriginalFullAbort", "_OriginalFullAbortError")
s = s.replace("from trader_domain.exec_ids import DispatchKey\n", "")
s = s.replace("from trader.store.audit_db import AuditIntegrityError, AuditLog\n", "from trader.store.audit_db import AuditIntegrityError, AuditLog\nfrom trader.store.connection import WriterConnection\n")
s = s.replace("    from trader.store.connection import WriterConnection\n", "")
s = s.replace("    from trader.risk.native_paper import NativePaperMachineSnapshot\n", "    from trader.risk.native_paper import NativePaperMachineSnapshot, PaperPrimaryEffectDebt\n    from trader_domain.exec_ids import DispatchKey\n")
# The raises oracle owns one actual helper call; the helper owns the FULL.
start = s.index("    with pytest.raises(_OriginalFullAbortError) as caught:")
end = s.index("    assert caught.value is abort", start)
body = s[start:end]
inner = body.index("        with writer.transaction():")
original = body[inner:]
helper = "\n\ndef _insert_duplicate(\n    case: InitialCase, writer: WriterConnection, row: OutboxEvent, deadline: int, abort: _OriginalFullAbortError\n) -> None:\n    journal = case.paper._risk\n    assert journal is not None and journal._publication is not None\n" + "\n".join(line[4:] for line in original.rstrip().splitlines()) + "\n"
s = s[:start] + "    with pytest.raises(_OriginalFullAbortError) as caught:\n        _insert_duplicate(case, writer, row, deadline, abort)\n" + s[end:]
anchor = s.index("\n\n@pytest.mark.parametrize(\"mode\"")
s = s[:anchor] + helper + s[anchor:]
# Ruff's multiple-assert rule: retain short-circuit evaluation and each predicate.
tree = ast.parse(s)
lines = s.splitlines(keepends=True)
for node in sorted(ast.walk(tree), key=lambda item: getattr(item, "lineno", -1), reverse=True):
    if isinstance(node, ast.Assert) and isinstance(node.test, ast.BoolOp) and isinstance(node.test.op, ast.And):
        assert node.msg is None
        prefix = " " * node.col_offset
        replacement = "\n".join(prefix + "assert " + ast.get_source_segment(s, value) for value in node.test.values) + "\n"
        lines[node.lineno - 1:node.end_lineno] = [replacement]
s = "".join(lines)
compile(ast.parse(s), str(p), "exec")
p.write_text(s, encoding="utf-8")
