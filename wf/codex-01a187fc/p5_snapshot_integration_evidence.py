from __future__ import annotations

import ast
import hashlib
import json
import os
from pathlib import Path
import subprocess

ROOT = Path("C:/Users/NSDAA/CRYPTO")
WORK = ROOT / ".claude/worktrees/p5-quality-copy-baseline"
ORIGIN = ROOT / (
    ".cache/p6-full-closure/native-execution-prerequisites-20261107/"
    "native-contract-price-v1/handler-invalidation-remedy-v1/quality-copy-v1/"
    "typed-copy-contributor-v1/row-copy-v1/schedule-preinvoke-v1/stack-location-v1/"
    "output-preserve-v1/DIAG-PAPER-STACK0EAC-ARM-A/fresh-annotations-v1/"
    "schedule-phase-oracle-v1/DIAG-PAPER-FRESH71D-ARM-A/clone-fresh-v1/"
    "nested-checked-copy-v1/origin-remedy-v1"
)
assert ORIGIN.is_relative_to(ROOT / ".cache")
EXTENDED = chr(92) * 2 + "?" + chr(92)
assert EXTENDED == "\\\\?\\"
EVIDENCE = Path(EXTENDED + str(ORIGIN / "snapshot-integration-v1"))
QUALITY = "f4883ec74d486bd263b0baf794dcdc3cd1556787"
FILTER = "f40793de6c6c00f651ea9d349cb62be04cc7942d"
CLAIM = "484a54219270678bc16412e3b387ddb256c58e5e"
ENV = dict(os.environ, GIT_OPTIONAL_LOCKS="0")


def git(*args: str, payload: bytes | None = None, check: bool = True) -> subprocess.CompletedProcess[bytes]:
    return subprocess.run(
        ["git", "-c", "core.fsmonitor=false", "-C", str(WORK), *args],
        input=payload, capture_output=True, check=check, env=ENV,
    )


def blob(ref: str, path: str) -> bytes:
    assert path in {
        "scripts/linux_gate.py", "tests/unit/scaffold/test_linux_gate.py", "AGENTS.md",
        "docs/HANDOFF.md", "tests/unit/risk/test_market_source_quality_copy.py",
        "tests/unit/service/test_native_paper_contract_prices.py",
    }
    return git("show", ref + ":" + path).stdout


def sha(raw: bytes) -> str:
    return hashlib.sha256(raw).hexdigest()


def oid(raw: bytes) -> str:
    return hashlib.sha1(b"blob " + str(len(raw)).encode() + b"\0" + raw).hexdigest()


def save(name: str, raw: bytes) -> None:
    path = EVIDENCE / name
    if path.exists():
        assert path.read_bytes() == raw, f"immutable evidence differs: {name}"
    else:
        path.write_bytes(raw)


def definitions(raw: bytes) -> dict[str, ast.AST]:
    result = {}
    for node in ast.parse(raw.decode("utf-8")).body:
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            result[node.name] = node
        elif isinstance(node, (ast.Assign, ast.AnnAssign)):
            for target in node.targets if isinstance(node, ast.Assign) else [node.target]:
                if isinstance(target, ast.Name):
                    result[target.id] = node
    return result


def same(a: ast.AST, b: ast.AST) -> bool:
    return ast.dump(a, include_attributes=False) == ast.dump(b, include_attributes=False)


def raw_definition(raw: bytes, node: ast.AST) -> bytes:
    return b"".join(raw.splitlines(keepends=True)[node.lineno - 1:node.end_lineno])


def cases(node: ast.FunctionDef) -> int:
    count = 1
    for dec in node.decorator_list:
        if isinstance(dec, ast.Call) and isinstance(dec.func, ast.Attribute) and dec.func.attr == "parametrize":
            assert "request" not in ast.literal_eval(dec.args[0]).replace(" ", "").split(",")
            count *= len(ast.literal_eval(dec.args[1]))
    return count


def main() -> None:
    assert git("rev-parse", "HEAD").stdout.decode().strip() == CLAIM
    assert not git("status", "--porcelain").stdout
    EVIDENCE.mkdir(parents=True, exist_ok=True)
    source = "scripts/linux_gate.py"
    test = "tests/unit/scaffold/test_linux_gate.py"
    before = blob(QUALITY, source)
    prerequisite = blob(FILTER + "^", source)
    qualified = blob(FILTER, source)
    a, b, c = map(definitions, [before, prerequisite, qualified])
    required = ["snapshot", "snapshot_refusal", "write_pack", "SECRET_NAMES", "SECRET_DIRS", "PRUNED_DIRECTORIES", "_InnerRun"]
    assert all(same(a[name], b[name]) for name in required)
    old_fn = raw_definition(before, a["snapshot"])
    assert old_fn == raw_definition(prerequisite, b["snapshot"])
    new_fn = raw_definition(qualified, c["snapshot"])
    assert before.count(old_fn) == 1
    predicted = before.replace(old_fn, new_fn, 1)
    assert qualified.replace(new_fn, old_fn, 1) == prerequisite
    assert blob(QUALITY, test) == blob(FILTER + "^", test)
    delta = [name for name in a.keys() | c.keys() if name not in a or name not in c or not same(a[name], c[name])]
    patch_checks = {}
    for path in [source, test, "AGENTS.md", "docs/HANDOFF.md"]:
        patch = git("diff", "--binary", FILTER + "^", FILTER, "--", path).stdout
        result = git("apply", "--check", "-", payload=patch, check=False)
        patch_checks[path] = {"exit": result.returncode, "stderr": result.stderr.decode("utf-8")}
        save(path.replace("/", "_") + ".qualified.patch", patch)
    assert patch_checks[source]["exit"] == patch_checks[test]["exit"] == 0
    save("CLAIM_HANDOFF.bin", blob(CLAIM, "docs/HANDOFF.md"))
    save("CLAIM_AGENTS.bin", blob(CLAIM, "AGENTS.md"))
    save("EXPECTED_linux_gate.bin", predicted)
    save("EXPECTED_test_linux_gate.bin", blob(FILTER, test))
    qpath = "tests/unit/risk/test_market_source_quality_copy.py"
    cpath = "tests/unit/service/test_native_paper_contract_prices.py"
    unchanged_hints = {
        "test_all_original_clone_dataclasses_have_fresh_complete_resolved_own_hints",
        "test_original_book_level_alias_is_not_expanded_by_full_hint_resolution",
    }
    unchanged_clock = {"test_defining_private_clock_operations_refuse_changes_before_first_price_import"}
    impact = []
    for path in [qpath, cpath]:
        old = definitions(blob("3bd64d42", path))
        for name, node in definitions(blob(QUALITY, path)).items():
            if not isinstance(node, ast.FunctionDef) or not name.startswith("test_"):
                continue
            prior = name in old
            if prior:
                assert same(node, old[name])
            excluded = name in unchanged_hints or name in unchanged_clock
            reason = (
                "Unchanged fresh annotations/PEP695 data query; no clone entry, changed origin witness or CandleStore current call. Existing evidence reusable; whole authoritative scope still governs."
                if name in unchanged_hints else
                "Cold shell clock/source rejection before any real CandleStore current or market copy; binding/private-clock functions unchanged. No new causal concern for this five-case subject; full-file authoritative selection still governs."
                if name in unchanged_clock else
                "Actual raw-price or genuine native graph latest reaches CandleStore published/current with expanded defining closure witness."
                if prior and path == cpath else
                "Actual producer/capture/copy or old origin/row completion now captures or invokes the lexical clone entry; old function AST alone does not preserve dependency behavior."
                if prior else "New fixed-origin nested-copy or actual CandleStore entry-witness control; UNRUN."
            )
            impact.append({"selector": path + "::" + name, "cases": cases(node), "old3bd_AST_held": prior, "classification": "new_UNRUN" if not prior else "unchanged_tested_path" if excluded else "affected_existing", "reason": reason})
    counts = {kind: sum(item["cases"] for item in impact if item["classification"] == kind) for kind in ["new_UNRUN", "unchanged_tested_path", "affected_existing"]}
    assert counts == {"new_UNRUN": 62, "unchanged_tested_path": 42, "affected_existing": 92}
    assert sum(x["cases"] for x in impact if x["selector"].startswith(qpath) and x["old3bd_AST_held"]) == 126
    report = {
        "status": "READ_ONLY_SOURCE_PREPARATION_NO_RUNTIME_ACCEPTANCE",
        "quality": QUALITY, "claim": CLAIM, "qualified_filter": FILTER,
        "PR171": {"base_at_metadata_read": "612dbd759c14dc5fbdf8ae343a968d95a2102ca4", "head_at_metadata_read": "2e7f96937bb7b7a531101912c71a582917eceb63", "commits": ["2dc4c694ba1588b32564fe1b577eef08a35fd37a", FILTER, "2e7f96937bb7b7a531101912c71a582917eceb63"], "only_source_commit": FILTER, "other_two": "HANDOFF-only claim/result; do not import whole lineage"},
        "merge_bases": git("merge-base", "--all", QUALITY, FILTER).stdout.decode().splitlines(),
        "integration": "Root authorized ordinary cherry-pick only f407 after CLAIM. Keep f488 product/test source, adapt AGENTS/HANDOFF deliberately. No criss-cross whole merge or merge-tree.",
        "required_inputs_AST_exact_to_qualified_parent": required,
        "preexisting_runner_difference_nodes_vs_qualified": sorted(set(delta) - {"snapshot"}),
        "preexisting_runner_difference_scope": "Older serial and installed-metadata command lineage; unrelated, must remain current quality bytes. No extra prerequisite to snapshot patch.",
        "patch_checks": patch_checks,
        "expected_code": {source: {"git_oid": oid(predicted), "sha256": sha(predicted), "bytes": len(predicted)}, test: {"git_oid": oid(blob(FILTER, test)), "sha256": sha(blob(FILTER, test)), "bytes": len(blob(FILTER, test))}},
        "source_delta": "Only original snapshot function receives qualified docstring, pre-descent SECRET_DIRS pruning and pre-Path relative string predicate; test file exactly f407 new7. All other runner bytes remain f488.",
        "protected": {"name": "deploy/router/bootstrap.toml", "metadata_oid": "007735c8c2f6a76bc7e5788597dbf8b32228b47f", "physical": "UNREAD_UNQUALIFIED"},
        "baseline_evidence": "f488 SAME104a CLOSED0_SOURCE and Root-reported PG0/207 retained pre-integration. f407 actual local1923PASS+1approvedskip and native diagnostic7PASS retained on their original source, not borrowed as current whole gate.",
        "gate_condition": "Root may launch formal full affected localA only AFTER actual ordinary integration, exact source/static proof, freeze and current default PG. Diagnostic selector map cannot reduce official affected scope or substitute for it; no full whole gate here.",
        "selector_counts": counts,
        "selector_scope": "New62 + affected old89quality/3contract =154 targeted cases. Old37quality/5shellclock tested paths unchanged. All old126quality and8contract AST exact; actual authoritative full-file/architecture/affected selection governs regardless. No runtime controls executed by author.",
        "impact_map": impact,
        "not_done": "No tests/imports/PG/native/SSH/build/deploy; original financial failure and current62UNRUN preserved; full phases5/6 open.",
    }
    raw = (json.dumps(report, indent=2, ensure_ascii=False) + "\n").encode("utf-8")
    save("SNAPSHOT_INTEGRATION_PRECHECK.json", raw)
    print(json.dumps({"evidence": str(ORIGIN / "snapshot-integration-v1/SNAPSHOT_INTEGRATION_PRECHECK.json"), "sha256": sha(raw), "expected": report["expected_code"], "selector_counts": counts}, indent=2))


if __name__ == "__main__":
    main()
