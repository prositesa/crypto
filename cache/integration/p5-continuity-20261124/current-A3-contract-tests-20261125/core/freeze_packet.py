"""Freeze only the three leased body changes and current-source contract proof."""

import ast
import hashlib
import json
import re
import subprocess
from collections import Counter
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
BASE = "9c614fce2f3dd4319f690b6e49d44a4327081050"
CLAIM = "9cb52ce135fb4ef3f90a5b0b0ef35100c5ad5c4e"
TARGETS = {
    "tests/unit/service/test_native_paper_market_delivery.py": (
        "test_terminal_delivery_full_rollback_keeps_cursor_and_operation_debt",
        "test_cancelled_market_observer_keeps_loan_until_real_child_finally",
    ),
    "tests/unit/service/test_native_paper_receiver_reads.py": (
        "test_genuine_receiver_query_uses_one_active_read_and_original_writer_budget",
    ),
}


def sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def dump(node: ast.AST) -> str:
    return ast.dump(node, include_attributes=False)


def inverse_apply(text: str, patch: str) -> str:
    lines, out, pos = text.splitlines(True), [], 0
    chunks, at = patch.splitlines(True), 2
    while at < len(chunks):
        header = re.fullmatch(r"@@ -(\d+)(?:,\d+)? \+\d+(?:,\d+)? @@\n", chunks[at])
        assert header is not None
        start = int(header[1]) - 1
        out.extend(lines[pos:start])
        pos = start
        at += 1
        while at < len(chunks) and not chunks[at].startswith("@@ "):
            action, value = chunks[at][0], chunks[at][1:]
            assert action in " +-"
            if action in " -":
                assert lines[pos] == value
                pos += 1
            if action in " +":
                out.append(value)
            at += 1
    out.extend(lines[pos:])
    return "".join(out)


def outside(text: str, names: tuple[str, ...]) -> str:
    lines = text.splitlines(True)
    tree = ast.parse(text)
    nodes = [node for node in tree.body
             if isinstance(node, ast.FunctionDef) and node.name in names]
    assert len(nodes) == len(names)
    for node in sorted(nodes, key=lambda node: node.lineno, reverse=True):
        lines[node.lineno - 1:node.end_lineno] = [f"# LEASED_BODY {node.name}\n"]
    return "".join(lines)


inverse = re.split(r"(?=--- a/)", (HERE / "inverse.patch").read_text())
assert inverse[0] == "" and len(inverse) == 3
body_proof = {}
for (path, names), patch in zip(TARGETS.items(), inverse[1:], strict=True):
    stem = Path(path).stem
    old = (HERE / f"{stem}.original.py").read_bytes()
    new = (HERE / f"{stem}.candidate.py").read_bytes()
    assert inverse_apply(new.decode(), patch).encode() == old
    assert outside(old.decode(), names) == outside(new.decode(), names)
    old_tree, new_tree = ast.parse(old), ast.parse(new)
    for name in names:
        before = next(node for node in old_tree.body
                      if isinstance(node, ast.FunctionDef) and node.name == name)
        after = next(node for node in new_tree.body
                     if isinstance(node, ast.FunctionDef) and node.name == name)
        assert dump(before.args) == dump(after.args)
        assert dump(before.returns) == dump(after.returns)
        old_asserts = Counter(ast.unparse(node) for node in ast.walk(before)
                              if isinstance(node, ast.Assert))
        new_asserts = Counter(ast.unparse(node) for node in ast.walk(after)
                              if isinstance(node, ast.Assert))
        removed = list((old_asserts - new_asserts).elements())
        expected = {
            names[0]: [],
            "test_terminal_delivery_full_rollback_keeps_cursor_and_operation_debt": [
                "assert binding.economic.issued", "assert binding.economic.failures"],
            "test_genuine_receiver_query_uses_one_active_read_and_original_writer_budget": [
                "assert terminal.state == 'HELD'"],
        }.get(name, [])
        assert sorted(removed) == sorted(expected), (name, removed)
        body_proof[name] = {
            "signatures": "AST_EXACT", "removed_assertions": removed,
            "other_original_assertions": "ALL_HELD_WITH_ORIGINAL_MULTIPLICITY",
            "added_assertions": list((new_asserts - old_asserts).elements()),
        }

# Retain actual current contract definitions, not diagnostic branch source.
definitions = {
    "src/trader/sys/service/paper_financial_source.py": (
        "_observe_market", "_run_market", "_retire_market", "_retire_primary_completion",
        "_complete_primary_observed", "_return_delivery_loan", "_delivery_permission",
        "check_protection_delivery", "require_protection_delivery_current", "quiesce_economic",
        "finish_primary_stage", "_primary_query_terminal_state", "check_economic_retirement",
    ),
    "src/trader/sys/service/paper_protection.py": (
        "receive_market", "_run_market", "close", "_retire_protection", "_join_market_retirement",
    ),
    "src/trader/sys/service/paper_protection_source.py": (
        "_market_origin", "delivery_receipt", "begin_market_stage", "finish_market_stage",
        "retire_stage", "revoke",
    ),
    "src/trader/store/repos/paper.py": (
        "_read_native_protection_delivery", "retire_economic_operation",
    ),
    "tests/unit/service/test_native_paper_market_refresh.py": ("_actual_primary", "_deadline"),
}
source_contracts = []
for path, names in definitions.items():
    data = subprocess.run(["git", "show", f"{BASE}:{path}"], cwd=ROOT,
                          capture_output=True, check=True).stdout
    tree = ast.parse(data)
    for name in names:
        # Both protection.close and its helper are selected from their actual module.
        node = next(node for node in ast.walk(tree)
                    if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) and node.name == name)
        text = ast.get_source_segment(data.decode(), node)
        assert text is not None
        source_contracts.append({"path": path, "file_sha256": sha(data), "name": name,
                                 "line": node.lineno, "ast_sha256": sha(dump(node).encode()),
                                 "source": text})
(HERE / "source-contracts.json").write_text(json.dumps(source_contracts, indent=2) + "\n")
static = json.loads((HERE / "static02/results.json").read_text())
assert static["mypy"] == 0 and static["owned_fresh_cache_removed"]
assert all(row["ruff"] == row["format"] == 0 for row in static["files"].values())
proof = {
    "status": "CACHE_THREE_GENUINE_REGRESSION_BODIES_NO_PRODUCT_CHANGE_NO_RUNTIME",
    "base": BASE, "claim": CLAIM,
    "original_failure": {
        "scope": "P5-REPAIRS-9c614f-A actual276PASS3FAIL/557.82s; all terminal/archive/owned cleanup",
        "archive": "C:/Users/NSDAA/CRYPTO/.cache/integration/run-logs/P5-REPAIRS-9c614f-A.zip",
        "archive_sha256": "84a5240aad7ebc8662dae83ce7a30fed3414fa42dcd9516dd09b7574d9c40e93",
        "rollback_actual_repr": "operations={}, issued={}, failures=[], primary_results={}, market_pending={}; previous assertion failed on issued before later stale debt assertions ran",
        "cancellation": "DID NOT RAISE outer UNRETIRED_OPERATION_DEBT after real child/loan finally joined",
        "receiver": "actualREADY versus hardcodedHELD after independent predebt/Q completion checks already passed",
    },
    "whole_file_inverse": "Both inverse patches recover exact original9c bytes. Outside the three named function definitions, all source bytes (imports/fixtures/helpers/other tests) are EXACT. All three function argument/return ASTs held; comments only explain measured long single-case lint allowance.",
    "assertion_delta": body_proof,
    "rollback_classification": {
        "obsolete": "Economic issued/failures truthiness and outer UNRETIRED expected closure authenticated stale resource/debt location; current actual loan is physically retired even when terminal delivery FULL rolls back.",
        "real_contract": "_run_market retains original outcome.error, always calls _retire_market; actual Writer barrier/reaped+installed proof precede Store retirement, resources close, operations/issued/market_pending and primary-results cleanup. Protection._run_market retains original failure then joins stage/barrier before pending removal. _quiesce refuses actual unresolved physical maps/failures, not merely historical protection errors.",
        "new_behavioral_oracles": "Original actual SQLite ABORT trigger/error unchanged; original cursor/no receipt assertions held; exact original error remains in protection._owner.failures, all actual resource maps/children empty. Trigger removal is the only reset. New real refresh must retry the still-unacknowledged delivery and produce actual durable receipt/cursor advancement; no seeded data/force/fallback acceptance. An actual retry refusal still fails rather than being suppressed.",
        "retry_contract": "receive_market rejects closed/pending but not historical owner.failures; delivery_receipt reads the durable checkpoint receipt; rollback leaves none, so the original stage lifecycle runs again. New task is not the prior revoked borrower. All original Stage/current/FULL/hash/parent/budget checks remain product-owned and unchanged.",
    },
    "cancellation_classification": {
        "obsolete": "Outer context-close UNRETIRED expectation after the very finally/loan-return the test deliberately releases and joins; actual completed child is not live resource debt.",
        "real_contract": "_observe_market shields retained MARKET task, outer cancellation only revokes phase. receive_market shields exact protection child and joins its finally before lender can return loan. Test holds existing _market_origin only; after releasing, original Source delivery permission refuses revoked operation with PAPER_DELIVERY_REVOKED_OR_EXPIRED; actual child records/rethrows same error and retained market outcome keeps it.",
        "new_behavioral_oracles": "Capture actual current child at same held callback; require actual pending borrower equals retained market Task, neither done while loan held/cursor unchanged/no receipt. Release gate FIRST in finally, join captured exact market tasks plus any still-present same owned map task, then observer. Original typed child error is asserted, SAME error is in retained outcome+protection failure custody. Child/loan/resource/stage maps then retired, while cursor/no receipt remains unchanged. No child cancellation, clearing/fake flags, swallow-to-pass, fresh Clock/deadline or fake authority.",
        "limits": "Same FUNCTIONAL_JOURNAL_WAIT_MS entered wait and original product5s/6s. Actual original observer.cancel exactly once; no new task/timer/worker/Clock/query in original held child wrapper.",
    },
    "receiver_classification": {
        "obsolete": "HardcodedHELD despite empty independently derived expected_pending and original verified fresh census; READY is now the correct successful all-effects result.",
        "real_contract": "expected_pending is calculated from BEFORE-write debt rows minus actual committed V2 completions independently derived using original own-H1/Q math and physical audit/outbox rows. finish_primary_stage performs original actual final census, verified state and physical/lifetime checks; READY iff fresh+verified+no remaining+no unknown-working.",
        "new_oracle": "Require actual census_fresh and no reasons; conditional HELD iff independently computed expected_pending nonempty, else READY; original exact terminal.remaining == expected_pending retained. No after-pending set/completed-index verdict supplies expected IDs. All original active-read exclusivity, actual Writer read budget, strict query/Saved/machine/money/invalid-input and physical cleanup assertions elsewhere byte-held.",
    },
    "static": "static02 GREEN2 AST/Ruff --no-cache stdin/format/strict mypy against read-only exact9c context; fresh owned canonical cache removed. Frozen-v1/static01 retain actual4Ruff+2typing preparation errors. No product import/runtime/pytest/Docker/native/whole gate by author.",
    "pending": "Root contextual adoption and changed official tool scope/runtime. Test/text-only source needs no extra independent review per AGENTS; existing productC042391 held, no runtime/phase credit claimed.",
}
(HERE / "source-proof.json").write_text(json.dumps(proof, indent=2) + "\n")
(HERE / "lesson.txt").write_text(
    "Separate durable unconsumed delivery from live physical loans: after a real rollback/cancellation, preserve cursor/no-receipt and original error custody, then assert the actual retained-child/barrier/loan joins rather than requiring stale issued maps or a close error after all resources retired. Derive READY/HELD from independent pre-write debts and genuine committed evidence with a fresh final census, never a hardcoded historical terminal.\n"
)
files = {}
for path in sorted(HERE.rglob("*")):
    if path.is_file() and path.name != "final-delivery.json":
        files[str(path.resolve())] = {"sha256": sha(path.read_bytes()), "bytes": path.stat().st_size}
manifest = {
    "status": "FROZEN_CACHE_TEST_ONLY_STATIC_GREEN_NO_RUNTIME", "base": BASE, "claim": CLAIM,
    "proposed_paths": list(TARGETS), "proposed_bodies": [name for names in TARGETS.values() for name in names],
    "files": files, "proof_sha256": sha((HERE / "source-proof.json").read_bytes()),
    "patch_sha256": sha((HERE / "candidate.patch").read_bytes()),
    "inverse_sha256": sha((HERE / "inverse.patch").read_bytes()),
    "pending": "Root official changed tool-selected gates and actual genuine regressions; no product change or native/phase acceptance.",
}
(HERE / "final-delivery.json").write_text(json.dumps(manifest, indent=2) + "\n")
print(json.dumps({"path": str(HERE / "final-delivery.json"),
                  "sha256": sha((HERE / "final-delivery.json").read_bytes()),
                  "proof_sha256": manifest["proof_sha256"]}, indent=2))
