"""Only two claimed existing function bodies; unchanged module bytes outside them."""
from pathlib import Path
import ast
import hashlib
import json
import textwrap

e = Path(__file__).parent
specs = {
    "tests/unit/service/test_native_paper_query_lifecycle.py": "test_genuine_query_failure_uses_actual_rollback_or_committed_receipt",
    "tests/unit/service/test_native_paper_receiver_reads.py": "test_genuine_receiver_query_uses_one_active_read_and_original_writer_budget",
}
oracle = textwrap.indent((e / "oracle_fragment.py").read_text(encoding="utf-8"), "            ")
imports = textwrap.indent((e / "imports_fragment.py").read_text(encoding="utf-8"), "    ")
result = {}
for name, subject in specs.items():
    raw = (e / "original" / name).read_bytes()
    original = raw.decode("utf-8")
    tree = ast.parse(original)
    function = next(node for node in tree.body if isinstance(node, ast.FunctionDef) and node.name == subject)
    assert function.end_lineno is not None
    lines = original.splitlines(keepends=True)
    body = "".join(lines[function.lineno-1:function.end_lineno])
    anchor = "    async def scenario() -> None:\n"
    assert body.count(anchor) == 1
    body = body.replace(anchor, imports + "\n" + anchor, 1)
    body = body.replace(f"def {subject}(\n", f"def {subject}(  # noqa: PLR0915 -- Exact leased genuine Source/FULL/accounting lifecycle.\n", 1)
    body = body.replace("    async def scenario() -> None:\n", "    async def scenario() -> None:  # noqa: PLR0915 -- Keep original cause/receipt/census and one real lifecycle together.\n", 1)
    if "query_lifecycle" in name:
        anchor = "    type DebtRows = "
        at = body.index(anchor)
        body = body[:at] + "    if TYPE_CHECKING:\n        from trader.store.connection import WriterConnection  # noqa: PLC0415 -- Exact two-function lease.\n\n" + body[at:]
        body = body.replace("    EffectKind, OrderRecord, OrderState,\n", "    EffectKind,\n")
        anchor = "            before = await physical_census(query.case)\n"
        assert body.count(anchor) == 1
        body = body.replace(anchor, "            case, key, deadline = query.case, query.key, query.deadline_ns\n" + oracle + "\n            pre_rows, pre_financial, pre_tail = await case.paper.owner.run(read_pre_query)\n" + anchor, 1)
        old = "                assert len(after[1]) == len(before[1]) + 1\n"
        assert body.count(old) == 1
        body = body.replace(old, "                completed = await case.paper.owner.run(check_committed_effects)\n                assert after[1][:len(before[1])] == before[1]\n                assert len(after[1]) == len(before[1]) + 1 + len(completed)\n", 1)
    else:
        body = body.replace("    EffectKind, OrderRecord, OrderState,\n", "    OrderRecord,\n")
        anchor = "            source = active.case.financial\n"
        assert body.count(anchor) == 1
        body = body.replace(anchor, "            case = active.case\n" + anchor, 1)
        anchor = "            receiver = source_module.NativePaperPrimaryReceiver(active.case.runtime)\n"
        assert body.count(anchor) == 1
        body = body.replace(anchor, oracle + "\n            pre_rows, pre_financial, pre_tail = await case.paper.owner.run(read_pre_query)\n            assert tuple(debt for debt, _event in pre_rows) == debts\n" + anchor, 1)
        old = "            assert await actual.records.pending_primary_effects(deadline_ns=deadline) == debts\n"
        assert body.count(old) == 1
        body = body.replace(old, "            completed = await case.paper.owner.run(check_committed_effects)\n            expected_pending = tuple(debt for debt in debts if debt.publication_id not in completed)\n            assert await actual.records.pending_primary_effects(deadline_ns=deadline) == expected_pending\n", 1)
        old = "            assert terminal.remaining == debts\n"
        assert body.count(old) == 1
        body = body.replace(old, "            assert terminal.remaining == expected_pending\n", 1)
    candidate = "".join(lines[:function.lineno-1]) + body + "".join(lines[function.end_lineno:])
    compile(ast.parse(candidate), name, "exec")
    p = e / "candidate" / name
    p.write_text(candidate, encoding="utf-8", newline="\n")
    result[name] = {"before": hashlib.sha256(raw).hexdigest(), "after": hashlib.sha256(p.read_bytes()).hexdigest(), "leased_function": subject}
(e / "ASSEMBLY_WIP.json").write_text(json.dumps({"status": "CACHE_ONLY_STATIC_REVIEW_PENDING", "files": result, "runtime": "UNRUN_PENDING_LINUX", "physical_changes": False}, indent=2) + "\n", encoding="utf-8")
print(json.dumps(result))
