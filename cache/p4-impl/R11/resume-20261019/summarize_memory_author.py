"""Assemble actual bounded author receipts; never an acceptance or test runner."""
import hashlib
import json
import pathlib
import xml.etree.ElementTree as ET

BASE = pathlib.Path(__file__).resolve().parent
ROOT = BASE.parents[3]


def pin(path):
    data = path.read_bytes()
    return {"path": str(path.relative_to(ROOT)), "bytes": len(data), "sha256": hashlib.sha256(data).hexdigest()}


def run(name):
    folder = BASE / name
    receipt = json.loads((folder / "receipt.json").read_text(encoding="utf-8"))
    result = {"receipt": pin(folder / "receipt.json"), "watched_unchanged": receipt["watched_unchanged"], "commands": [{"exit_code": c["exit_code"], "error": c.get("error")} for c in receipt["commands"]], "source_pins": receipt["sources_before"]}
    if (folder / "tests.xml").exists():
        tree = ET.parse(folder / "tests.xml")
        cases = list(tree.iter("testcase"))
        result["xml"] = pin(folder / "tests.xml")
        result["counts"] = {"tests": len(cases), "failures": sum(c.find("failure") is not None for c in cases), "errors": sum(c.find("error") is not None for c in cases), "skips": sum(c.find("skipped") is not None for c in cases)}
        result["cases"] = [{"name": c.attrib["name"], "outcome": "FAIL" if c.find("failure") is not None else "ERROR" if c.find("error") is not None else "SKIP" if c.find("skipped") is not None else "PASS"} for c in cases]
    if (folder / "runtime.json").exists():
        result["runtime"] = pin(folder / "runtime.json")
        result["runtime_values"] = json.loads((folder / "runtime.json").read_text(encoding="utf-8"))
    return result


data = {
    "scope": "R11 reserve-only nondurable MemoryRiskRepository author evidence; not complete R11/engine/Phase5 or authoritative Linux acceptance",
    "frozen": [pin(ROOT / "src/trader/risk/memory_store.py"), pin(ROOT / "tests/unit/risk/test_memory_store.py")],
    "runs": {name: run(name) for name in (
        "memory-store-pytest-0acb01213e2d44778c9cee5b4462c19e",
        "memory-store-pytest-1ccb1bfce47c422298b972e207d5ce99",
        "memory-store-diagnostic-8da36b8597fa4cd88a87183f32a95344",
        "memory-store-pytest-b201c8fa41f54222bad124e61bdbd7fc",
        "memory-store-pytest-3e5ba18ec8e247bcb048a5376ddf20f9",
        "memory-store-statics-c51171db2fa346fc9536b4053aad45fd",
    )},
    "historical_timeout": pin(BASE / "memory-store-pytest-2b57eeb84bc24c809c5a9b62e4c044af/timeout-evidence.json"),
    "history": {
        "source_read_2de": "Exact original preserved at memory-store-history/read-review-2de00; plain_object was already wrapped at that freeze. Other source-read findings were not executed RED claims.",
        "initial_actual_red": "42 FAIL/1 PASS on initial Windows run. The dominant TradeIntent PriceText copy bug, CLOSE fixture shape and nonterminating projection assumption were repaired without domain edits.",
        "timeout_gap": "180s repair attempt has candidate snapshots and exact timeout evidence but no captured partial pipes/XML/runtime. Kept INCOMPLETE; no coverage credit. Root separately checked exact command UUID cessation.",
        "second_actual_red": "8 FAIL/39 PASS on 80eb source; legacy verdict wire projection, serializer warning rejection and same-key hold fixture corrected. All 8 failed IDs plus independent foreign-verdict negative pass in the final targeted9 run. No full final Windows rerun claimed.",
    },
    "windows_async_infra": {
        "case": "test_actual_minimal_exit_bypasses_entry_lease_and_nonterminating_hold_projection",
        "cause_observed": "Faulthandler20: socket.accept -> _fallback_socketpair -> ProactorEventLoop._make_self_pipe -> asyncio.run initialization, before coroutine starts",
        "outcome": "UNVERIFIED on Windows; diagnostic timed out at60s, not source failure or GREEN",
        "genuine_approved_fixture": "The explicit APPROVED assertion runs in _close before asyncio.run; the lease/commit coroutine still needs Linux completion",
    },
    "reviewed_guards": [
        "Original canonical intent retry before CAS returns original detached receipt/TTL; conflicting content cannot overwrite",
        "All original H1 native Fraction/work-bound graph validation precedes reconstruction; no rounding/pickle/private validators",
        "Scoped state-record/update bijection and sealed final check use existing verdict.to_record wire semantics",
        "Executable fullv2 binds actual merged local scope state, complete base reservation projection, answer and full installed producer spec",
        "Pure preparation/public-return copying before tiny lock; explicit root/book/head/duplicate recheck and one private-root assignment",
        "Minimal valid reductions require neither full analytical context nor entry admission lease/projection",
        "Explicit nondurable/UNRESTORED status; no fabricated durable RESTORED history",
    ],
    "remaining": [
        "Root authoritative joint Linux run incl unchanged real async path and factory module pending",
        "Root architecture checks and independent final read review pending",
        "Full engine collection/budgets/source value tokens/state transition authorization/recheck replacement/lifecycle/durable persistence/opening cash+fee holds remain out of this slice",
        "All8 watched author files were stable in each completed/diagnostic invocation; this is not the whole canonical inventory proof, which belongs to root Linux helper",
    ],
}
target = BASE / "memory-store-author-final.json"
target.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")
md = """# Memory repository author evidence

Frozen source `5e4913a826765000510d12e9e718f00abbec0522c25a8a17721e4f8422a31ecd`; test `93039af14792f3103dc105b4b50c5c89a0213df63271e3c522a095431e96347d`.

This is the first reserve-only nondurable repository slice. It reconstructs the actual H1 reserve transition and compares the full installed spec with the verified pure producer, binds the full-v2 answer/local scope/base reservations, preserves scoped audit updates, and publishes one private root after the root/book/head/idempotency CAS. Exact retries return the original receipt before CAS. Minimal safety reductions retain the no-entry-lease/no-analytical-context path. The store never grants durable restoration or dispatch/source authority.

Actual author Windows history is retained, including initial **42 FAIL/1 PASS**, the incomplete180s repair attempt with its partial-pipe evidence gap, and later **8 FAIL/39 PASS**. All eight latter failures plus the independent foreign-verdict negative pass in the final targeted **9 PASS/2.37s** invocation. The earlier targeted genuine-entry diagnostic passed **1/0.95s**. Ruff/format and strict mypy for both files pass at final pins. These are separate scoped runs; no final whole-module Windows GREEN is claimed.

The real async safety case is **Windows INFRA/unverified**: the faulthandler trace stops in socket.accept/_fallback_socketpair/Proactor loop initialization before its coroutine starts. Its complete partial logs are retained in `memory-store-diagnostic-8da36b8597fa4cd88a87183f32a95344`; root verified the exact owned command ended. The source/test async path remains unchanged for Linux. The initial actual failed fixture/copy candidates and all raw XML/logs remain at their original paths.

Each bounded author invocation watches eight named source/test inputs, and its completed receipt reports stable bytes and actual gate500/import paths. This does not claim the all-canonical inventory proof. Root owns the authoritative joint Linux run, independent review, architecture checks and phase acceptance. Engine composition, collector budgets/source tokens, transition authority, recheck replacement, lifecycle, cash/fee holds and durable P5 remain outside this slice.
"""
(BASE / "memory-store-author-final.md").write_text(md, encoding="utf-8")
print(json.dumps({"json": pin(target), "md": pin(BASE / "memory-store-author-final.md")}, indent=2))
