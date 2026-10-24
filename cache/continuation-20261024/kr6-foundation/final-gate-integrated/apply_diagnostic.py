"""Apply the root-released frozen one-test diagnostic patch and run scoped static tools."""

from __future__ import annotations

import ast
import difflib
import hashlib
import json
import subprocess
import time
from pathlib import Path

ROOT = Path("C:/Users/NSDAA/CRYPTO")
WT = ROOT / ".claude/worktrees/codex-kr6-public-foundation"
HERE = Path(__file__).resolve().parent
PROPOSAL = HERE / "diagnostic-proposal"
OUT = HERE / "diagnostic-applied"
ARCHIVE = ROOT / ".cache/continuation-20261024/linux-archives/KR6-FOUNDATION-INTEGRATED"
REL = "tests/unit/ctl/test_stage_a_wiring.py"
PYTHON = ROOT / ".venv/Scripts/python.exe"


def sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def assertion_conditions(data: bytes) -> list[str]:
    return [ast.dump(n.test, include_attributes=False) for n in ast.walk(ast.parse(data)) if isinstance(n, ast.Assert)]


def main() -> None:
    OUT.mkdir(exist_ok=False)
    proposal = json.loads((PROPOSAL / "review.json").read_text(encoding="utf-8"))
    assert sha(PROPOSAL / "review.json") == "16c9b6995cbe9a753350bc771eb36b799ff9036d6dd6b332397bbacbba2c81a4"
    assert sha(PROPOSAL / "diagnostic-only.patch") == "62f5b3864d6dd94389eb891df4a4446d333349ca59ec3d71a018afe56eee6252"
    assert sha(WT / REL) == proposal["before_sha256"]
    assert sha(PROPOSAL / "source" / REL) == proposal["proposed_sha256"]
    manifest = json.loads((ARCHIVE / "manifest.json").read_text(encoding="utf-8"))
    producers = [relative for relative in manifest["files"] if relative.startswith("src/")]
    source_before = {relative: sha(WT / relative) for relative in producers}
    assert source_before == {relative: manifest["files"][relative] for relative in producers}
    before = (WT / REL).read_bytes()
    (OUT / "before.py").write_bytes(before)
    (WT / REL).write_bytes((PROPOSAL / "source" / REL).read_bytes())
    commands = [
        ("format", [str(PYTHON), "-I", "-m", "ruff", "format", REL]),
        ("ruff", [str(PYTHON), "-I", "-m", "ruff", "check", REL]),
        ("mypy", [str(PYTHON), "-I", "-m", "mypy", "--strict", "--cache-dir", str(OUT / "mypy-cache"), REL]),
    ]
    results = []
    for name, argv in commands:
        started = time.monotonic()
        result = subprocess.run(argv, cwd=WT, stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
        log = OUT / f"{name}.log"
        log.write_bytes(result.stdout)
        results.append({"tool": name, "argv": argv, "exit": result.returncode, "seconds": round(time.monotonic() - started, 3), "log": str(log), "sha256": sha(log)})
        print(name, result.returncode, result.stdout.decode("utf-8", errors="replace"), flush=True)
    after = (WT / REL).read_bytes()
    assert assertion_conditions(before) == assertion_conditions(after)
    assert source_before == {relative: sha(WT / relative) for relative in producers}
    (OUT / "source" / REL).parent.mkdir(parents=True, exist_ok=True)
    (OUT / "source" / REL).write_bytes(after)
    patch = OUT / "diagnostic-final.patch"
    patch.write_text("".join(difflib.unified_diff(before.decode("utf-8").splitlines(keepends=True), after.decode("utf-8").splitlines(keepends=True), fromfile="a/" + REL, tofile="b/" + REL)), encoding="utf-8")
    receipt = {
        "status": "SOURCE_FROZEN_DIAGNOSTIC_ONLY_STATIC_GREEN_NATIVE_PENDING" if all(row["exit"] == 0 for row in results) else "DIAGNOSTIC_ONLY_STATIC_RED_NO_NATIVE",
        "claim": "6271ce4b2d6f52e1f77a6cb812459ff5337ee936",
        "root_release_sync": "68147 EXIT0/up20/conflicts0 (root reported)",
        "path": REL, "before_sha256": hashlib.sha256(before).hexdigest(), "after_sha256": sha(WT / REL),
        "proposal_sha256": sha(PROPOSAL / "review.json"), "final_patch_sha256": sha(patch),
        "assertion_conditions_ast_exact": True,
        "all_src_files_byte_exact": True, "source_file_count": len(producers), "source_pins": source_before,
        "static": results,
        "original_terminal_review": {"path": str(HERE / "terminal-review.json"), "sha256": sha(HERE / "terminal-review.json")},
        "native_selection": proposal["native_selection_if_root_claims_and_releases"],
        "scope": "One root-released test file only. Failure-only diagnostic details; original conditions, numeric/clock limits, method identity, injection, cleanup and root assertions retained. No product, Git, docs, pytest, native, Docker, network or process actions.",
        "evidence_limits": "Six original full-gate failures remain RED. Current pool/clock diagnostic snapshots are explicitly after failure and do not fabricate historical refusal-time values. No causal fix or successful rerun claimed.",
        "next": "ROOT checkpoint/archive and explicitly release only the six diagnostic nodes if desired. No author native release received.",
    }
    target = OUT / "source-ready.json"
    target.write_text(json.dumps(receipt, indent=2, ensure_ascii=True) + "\n", encoding="utf-8")
    (OUT / "native-selection.json").write_text(json.dumps({"tests": receipt["native_selection"], "expected_cases": 6, "test_sha256": receipt["after_sha256"]}, indent=2, ensure_ascii=True) + "\n", encoding="utf-8")
    print(json.dumps({"receipt": str(target), "sha256": sha(target), "status": receipt["status"], "test_sha256": receipt["after_sha256"], "selection_sha256": sha(OUT / "native-selection.json")}), flush=True)


if __name__ == "__main__":
    main()
