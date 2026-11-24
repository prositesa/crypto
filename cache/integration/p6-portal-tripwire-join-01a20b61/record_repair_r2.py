"""Record first actual failure groups, exact narrow repairs and held-source proof."""

import ast
import hashlib
import json
from pathlib import Path
import re

CANON = Path("C:/Users/NSDAA/CRYPTO")
REPO = CANON / ".claude/worktrees/p6-portal-01a20b61"
ROOT = CANON / ".cache/integration/p6-portal-tripwire-join-01a20b61"
static = json.loads((ROOT / "static-repair/proof.json").read_text(encoding="utf-8"))
if any(row["exit"] for row in static["reports"]):
    raise RuntimeError("Actual static repair is not GREEN")
for name, digest in static["files"].items():
    if hashlib.sha256((REPO / name).read_bytes()).hexdigest() != digest:
        raise RuntimeError("Source changed after actual static checks")

def declarations(raw):
    source = raw.decode("utf-8")
    lines = source.splitlines(keepends=True)
    return {
        node.name: "".join(lines[min([node.lineno, *(row.lineno for row in getattr(node, 'decorator_list', []))]) - 1:node.end_lineno])
        for node in ast.parse(source).body
        if isinstance(node, ast.FunctionDef | ast.AsyncFunctionDef | ast.ClassDef)
    }

old = declarations((ROOT / "before/tests/architecture/test_tripwires.py").read_bytes())
new = declarations((REPO / "tests/architecture/test_tripwires.py").read_bytes())
allowed = set(json.loads((ROOT / "adoption/proof.json").read_text(encoding="utf-8"))["modified_declarations"]) | {"_assert_portal_market_context", "test_portal_disable_same_raw_method_rows_refuse_changed_consumption", "test_portal_market_fourth_channel_refuses_same_raw_mutants"}
held = [name for name in old if name not in allowed]
if any(old[name] != new.get(name) for name in held):
    raise RuntimeError("A held declaration changed bytes")
p5 = json.loads((ROOT / "preflight/proof.json").read_text(encoding="utf-8"))["p5_to_portal_preexisting_changed_declarations"]
if any(old.get(name) != new.get(name) for name in p5) or old["_portal_core_function"] != new["_portal_core_function"]:
    raise RuntimeError("P5 prefix or generic function selector changed")
scope = REPO / "tests/architecture/rules/scope_portal.py"
if hashlib.sha256(scope.read_bytes()).hexdigest() != "415a6806171582cdbacc8424472128ed146f34d0b3bcee918b315d2056d14616":
    raise RuntimeError("Unleased scope source changed")
log = (ROOT / "first-runtime-red/pytest-B.log").read_text(encoding="utf-8")
summary = [line for line in log.splitlines() if len(line) < 250 and re.search(r"\b53 failed, \d+ passed\b", line)]
proof = {"status": "ACTUAL_FOUR_FAILURE_GROUPS_REPAIRED_STATIC_GREEN_NEW_RUNTIME_UNRUN", "original_summary": summary, "original_archive_sha256": "1ef3bcf5315336be5da123c0fd4fa29022a9074d0d3b76aca8a5c38f8621630b", "source_one_literal": static["files"]["src/trader_dash/server.py"], "test_sha256": static["files"]["tests/architecture/test_tripwires.py"], "held_existing_declarations_byte_exact": len(held), "p5_preexisting_six_differences_presence_and_bytes_unchanged": [{"name": name, "portal_before_present": name in old, "portal_after_present": name in new, "same_bytes_or_same_absence": old.get(name) == new.get(name)} for name in p5], "general_function_selector_byte_held": True, "scope_portal_byte_held": True, "retired_tests": [], "new_biting_context_cases": ["subscribe details forwarding", "wire details forwarding", "specific _wait[T] declaration"], "qualifying_after_repair": "UNRUN"}
(ROOT / "context-repair-r2/final-proof.json").write_text(json.dumps(proof, indent=2) + "\n", encoding="utf-8")
handoff = REPO / "docs/HANDOFF.md"
before = handoff.read_bytes()
lines = before.splitlines(keepends=True)
matched = [index for index, line in enumerate(lines) if line.startswith(b"- **P6-PORTAL-UTF8-LITERAL-CLAIM01a20b61-20261124:")]
if len(matched) != 1:
    raise RuntimeError("Expected exactly one source claim to update")
newline = b"\r\n" if b"\r\n" in before else b"\n"
row = b"- **P6-PORTAL MEASURED REPAIR01a20b61-20261124:** officialB0963 TERMINAL RED53 findings in four groups, original archive1ef3bcf5/clean unchanged identity/owned frozen removed; A intentionally not launched. Root extended and helper claimed source literal in ba642d81a7, normal sync invoked before source write (live attempt preserved). Exact server.py kernel text read ascii->utf-8 only, all other source bytes held; matched read-only details forwarding and exact single _wait[T] AST contract, disable raw findings7 with every consumption oracle kept. General _portal_core_function and scope_portal byte-held; six inherited P5 differences retain their exact prior presence/absence, not current-P5 acceptance;180 other existing declarations byte-held, no retired tests, three added biting context cases. Ruff/format/strictMypy2 GREEN, source/test hashes and four-group proof canonical p6-portal-tripwire-join-01a20b61/context-repair-r2/final-proof.json. NEW actual source/importer full pre-gate and tool-selected B/A next; source one-literal independent review requested through Root. Max1 Portal Docker/native0; no Core/default Hub/full Phase6 acceptance."
lines[matched[0]] = row + newline
ledger = REPO / "docs/spec/mistakes-ledger.md"
ledger_before = ledger.read_bytes()
entry = b"\n### Phase6 actual Portal architecture run exposed four current-contract groups (2026-11-24)\n\nOfficial source0963 B returned53 findings: the real server read of the kernel ephemeral-port range named ASCII; the market AST context still expected no details keyword and cascaded; eight disable mutations counted six raw findings although the new fifth public socket creates seven; the HTTP relay checker used a generic-function-refusing selector on its actual single _wait[T] declaration. Original immutable archive1ef3bcf5 and clean frozen cleanup are retained, A was not run on known RED. After Root's bounded source extension, claim ba642d81a7 and normal sync invocation, change only that actual read encoding to UTF8; all its other bytes remain exact. Test repairs bind the actual details=False keyword forwarding and the exact _wait[T](self, operation: asyncio.Task[T])->T signature locally, preserve the general selector, update only the measured disable count and retain every consumption oracle. Add three matching corruption cases.180 existing Portal declarations and scope_portal stay byte-held. Six inherited P5 differences preserve original bytes or original absence here; the final ordinary union must retain current P5 guard counterparts; actual Ruff/format/strictMypy2 pass. New affected runtime and one-literal independent source review remain pending. Rule: measure the first healthy declaration in a failing mutation group before interpreting its mutants, match the current actual constructor/signature at the narrow context, and fix a source encoding violation at its read rather than waive the UTF8 rule. The first repair preparation refused a wrong helper anchor before any write; its successor preserves that refusal.\n"
if b"### Phase6 actual Portal architecture run exposed four current-contract groups (2026-11-24)" in ledger_before:
    raise RuntimeError("Preserve existing measured lesson")
handoff.write_bytes(b"".join(lines))
ledger.write_bytes(ledger_before + (entry.replace(b"\n", b"\r\n") if b"\r\n" in ledger_before else entry))
print(json.dumps(proof))
