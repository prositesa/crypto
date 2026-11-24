"""Compose the finite actual-producer regression in CACHE only."""
import ast
import difflib
import hashlib
import json
from pathlib import Path

HERE = Path(__file__).resolve().parent
base = (HERE / "base_test_native_paper_protection.py").read_text(encoding="utf-8")
fragment = (HERE / "regression_fragment.py").read_text(encoding="utf-8")
fragment = fragment[fragment.index("def _retirement_contains("):]
fragment = fragment.replace("source_module.", "paper_protection_source.")
fragment = fragment.replace("                    producer = case.runtime.bind_native_protection(\n",
    "                    source = market.native_source\n"
    "                    assert isinstance(source, BinanceMarketSource)\n"
    "                    producer = case.runtime.bind_native_protection(\n")
fragment = fragment.replace("clock_bundle=case.clock, market=market.native_source", "clock_bundle=case.clock, market=source")
fragment = fragment.replace("                    original_error = RuntimeError(",
    "                    original_protection_close = type(producer).close\n"
    "                    protection_close_entered = asyncio.Event()\n"
    "                    original_error = RuntimeError(")
anchor = "                    async def external_close() -> None:\n"
wrapper = '''                    async def observed_protection_close(self: object) -> None:
                        if self is producer:
                            protection_close_entered.set()
                        await original_protection_close(self)

'''
fragment = fragment.replace(anchor, wrapper + anchor)
fragment = fragment.replace('                    monkeypatch.setattr(paper_protection_source, "read_origin", observed_read_origin)\n',
    '                    monkeypatch.setattr(type(producer), "close", observed_protection_close)\n'
    '                    monkeypatch.setattr(paper_protection_source, "read_origin", observed_read_origin)\n')
fragment = fragment.replace("                            await close_entered.wait()\n", "                            await close_entered.wait()\n                            await protection_close_entered.wait()\n")
fragment = fragment.replace("                        if not control_passed:\n", '''                        if not control_passed:
                            # This line is failure evidence, never a passing assertion.
                            print(  # noqa: T201 -- One finite original-control failure record.
                                "RUNTIME-PROTECTION-CYCLE-FAILED-CONTROL "
                                + repr({
                                    "original_writer_error_stored": case.runtime._failure is original_error,
                                    "writer_operation_calls": len(actual_writers),
                                    "publisher_physical_reaped": case.runtime._job.physical_reaped,
                                    "full_protection_close_entered": protection_close_entered.is_set(),
                                    "original_error_reached_child": error_observed.is_set(),
                                    "pending_protection_children": len(owner.pending),
                                    "runtime_retirement_done": None if case.runtime._retirement is None else case.runtime._retirement.done(),
                                    "runtime_fully_retired": case.runtime._retired,
                                }),
                                flush=True,
                            )
''')
text = base.replace("from typing import TYPE_CHECKING\n", "from typing import TYPE_CHECKING, Never\n", 1) + "\n\n" + fragment
target = HERE / "test_native_paper_protection.py"
target.write_text(text, encoding="utf-8", newline="\n")
old_tree, new_tree = ast.parse(base), ast.parse(text)
old_defs = {n.name: ast.dump(n, include_attributes=False) for n in old_tree.body if isinstance(n, ast.FunctionDef | ast.AsyncFunctionDef | ast.ClassDef)}
new_defs = {n.name: ast.dump(n, include_attributes=False) for n in new_tree.body if isinstance(n, ast.FunctionDef | ast.AsyncFunctionDef | ast.ClassDef)}
held = {name: value == new_defs[name] for name, value in old_defs.items()}
if not all(held.values()):
    raise RuntimeError("An existing protection control changed")
path = "tests/unit/service/test_native_paper_protection.py"
patch = "".join(difflib.unified_diff(base.splitlines(keepends=True), text.splitlines(keepends=True), fromfile="a/" + path, tofile="b/" + path))
(HERE / "regression.patch").write_text(patch, encoding="utf-8", newline="\n")
proof = {"status": "CACHE_ONLY_UNRUN", "base": "6cb462357fd8ccfd64699b21a01981f53e34b404", "all_original_test_definitions_ast_held": held,
         "candidate_sha256": hashlib.sha256(text.encode()).hexdigest(), "patch_sha256": hashlib.sha256(patch.encode()).hexdigest(),
         "new_node": path + "::test_runtime_error_reaps_publisher_before_joining_protection_child",
         "pass_route": "Same Writer original error reaches actual protection child only after publisher reap; full close/borrow remains held behind actual retire_stage gate; original failure/debt persists after real barrier/loan join; no Task cancellation.",
         "old_negative": "Functional error_observed wait times out while real writer failure stored, publisher reaped, actual Protection.close entered and actual pending child retained. Failure scalar line records state before cleanup.",
         "failure_cleanup": "Release all test gates first, cancel only exact producer._owner.pending child after control already failed, bounded-join original caller and external full close; preserve original TimeoutError/test RED and actual close error/debt; no flags/loans cleared by test.",
         "sequencing": "Source ACK TEST_ONLY first on old product, Root-owned one original bounded RED; product patch only afterwards by separate explicit ACK; no author runtime."}
(HERE / "regression-proof.json").write_text(json.dumps(proof, indent=2) + "\n", encoding="utf-8")
print(json.dumps({"candidate_sha256": proof["candidate_sha256"], "patch_sha256": proof["patch_sha256"]}))
