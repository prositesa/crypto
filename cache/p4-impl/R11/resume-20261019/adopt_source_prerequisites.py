from __future__ import annotations

import ast
import hashlib
import json
import subprocess
from datetime import UTC, datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[4]
HERE = Path(__file__).resolve().parent


def sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def checked(name: str, expected: str) -> bytes:
    value = (HERE / name).read_bytes()
    assert sha(value) == expected, name
    return value


api_bytes = checked(
    "source-prerequisite-api.json",
    "a97e0dd4dc1679881d02e1b136fce480451330b3f29e7cf13efc4b4c07dd969a",
)
checked("source-prerequisite-api.md", "0fe8d197e424a6dd858cf7a0eb09ac3e175319e887a315b3551a01d222eb6e90")
checked("source-prerequisite-independent-review.json", "9d36368a27d3142f019edfd9146a7d8c98583f25a4f347edc59bec85dc17a7fe")
checked("source-prerequisite-independent-review.md", "b8a2a75da55850e10013b008448a87298c1b671737f8ab72c3415ef0890c5940")
checked("source-prerequisite-test-plan.json", "a0dd920467dcf0c91931d01bfef095d3fca3fc44d60d642d53e08afc83f2c881")
checked("source-prerequisite-test-plan.md", "779e909587c3e5288cb959270a26c8b01144fe673fc41ae9f194152e9ec9530d")
api = json.loads(api_bytes)
for relative, pin in api["source_pins"].items():
    value = (ROOT / relative).read_bytes()
    assert (sha(value), len(value)) == (pin["sha256"], pin["bytes"]), relative
head = subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=ROOT, text=True).strip()
assert head.startswith("58c3e609"), head
assert subprocess.check_output(["git", "status", "--porcelain"], cwd=ROOT) == b""
new_tests = ["tests/unit/clock/test_probe_candidates.py", "tests/unit/risk/test_memory_publication_capture.py"]
assert all(not (ROOT / path).exists() for path in new_tests)
baseline_dir = HERE / "source-prerequisite-root-baseline"
baseline_dir.mkdir(exist_ok=False)
baseline = {}
for path in api["ownership_proposal"]["sources"]:
    value = (ROOT / path).read_bytes()
    target = baseline_dir / Path(path).name
    target.write_bytes(value)
    tree = ast.parse(value)
    funcs = [node for node in ast.walk(tree) if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef))]
    baseline[path] = {"sha256": sha(value), "bytes": len(value), "functions": len(funcs), "saved": target.relative_to(ROOT).as_posix()}
assert baseline["src/trader_domain/clock.py"]["functions"] == 67
tracked = subprocess.check_output(["git", "ls-files", "-z"], cwd=ROOT).decode().split("\0")
tracked = [path for path in tracked if path]
assert len(tracked) == 917, len(tracked)
tracked_sha = {path: sha((ROOT / path).read_bytes()) for path in tracked}
(baseline_dir / "tracked-before.json").write_text(json.dumps(tracked_sha, indent=2) + "\n", encoding="utf-8")
result = {
    "status": "ROOT_ADOPTED_AFTER_CLAIM_COMMIT_AND_COMPLETED_NORMAL_SYNC_BEFORE_AUTHOR_EDITS",
    "created_utc": datetime.now(UTC).isoformat(),
    "claim_commit": head,
    "api_sha256": sha(api_bytes),
    "source_pins_verified": len(api["source_pins"]),
    "independent_review": "9d36368a27d3142f019edfd9146a7d8c98583f25a4f347edc59bec85dc17a7fe",
    "baseline": baseline,
    "tracked_count": len(tracked),
    "root_choice": "A: prerequisite ONLY; actual full source association remains required before actual app ENTRY. No source-owner/ENTRY acceptance.",
    "source_owner": "/root/router_tests: exact two existing source files only",
    "test_owner": "/root/recorder_review: exact two NEW modules only",
    "test_paths": new_tests,
    "root_test_choice": "Delegating acquisition wrapper uses SAME original real publication Lock, including deterministic gate BEFORE acquisition and actual competing commit; actual coroutine suspension/cancellation without Windows Proactor setup. Old economic fixtures unchanged.",
    "runtime_plan": "After source/test/root/peer freeze: Windows new two modules plus existing test_memory_store except exact existing Proactor infra debt node; Linux same plus that old node and three architecture tests. Record exact sets, no claim no-deselection.",
    "known_windows_deselection": "tests/unit/risk/test_memory_store.py::test_actual_minimal_exit_bypasses_entry_lease_and_nonterminating_hold_projection",
    "do_not_rerun": "Prior quality/clock_plan/StageA/cash suites without changed dependency; prior receipts retained.",
    "product_calls": 0,
    "tests_run": 0,
}
target = HERE / "source-prerequisite-root-adoption.json"
with target.open("x", encoding="utf-8", newline="\n") as stream:
    json.dump(result, stream, indent=2)
    stream.write("\n")
print(json.dumps({"artifact": str(target), "sha256": sha(target.read_bytes()), "pins": len(api["source_pins"]), "clock_functions": 67, "tracked": len(tracked)}))
