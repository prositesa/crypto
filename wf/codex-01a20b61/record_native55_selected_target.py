"""Record actual target adoption and the measured callback-name static repair."""

from pathlib import Path
import hashlib
import json
import subprocess

canon = Path("C:/Users/NSDAA/CRYPTO")
repo = canon / ".claude/worktrees/p6-version-01a20b61"
area = canon / ".cache/integration/p6-version-simplify-01a20b61/native55-target-adoption-v1"
data = json.loads((area / "result.json").read_bytes())
package = json.loads((canon / ".cache/p7-claude-provider/continuation-20261124/native55-execution/repair-target-6680/repair-manifest.json").read_bytes())
rows = {}
for row in package["files"]:
    candidate = Path(row["candidate"]).read_bytes()
    actual = (repo / row["path"]).read_bytes()
    if row["path"].endswith("test_linux_gate_precondition.py"):
        old = b'        _argv: Sequence[str], *, cwd: Path, timeout_s: int, log: Path | None = None\n    ) -> tuple[int, str]:\n        del cwd, timeout_s, log\n        calls.append("remote")'
        new = b'        argv: Sequence[str], *, cwd: Path, timeout_s: int, log: Path | None = None\n    ) -> tuple[int, str]:\n        del argv, cwd, timeout_s, log\n        calls.append("remote")'
        if candidate.count(old) != 1 or candidate.replace(old, new) != actual:
            raise RuntimeError("Unexpected direct-control repair")
    elif actual != candidate:
        raise RuntimeError("Unexpected P7 source delta")
    rows[row["path"]] = hashlib.sha256(actual).hexdigest()
proof = {"status": "ACTUAL_ADOPTED_SOURCE_STATIC_GREEN_LINUX_UNRUN", "rows": rows,
         "initial_static_red": "result.json: strict Mypy arg-type line666 because callback named _argv rather than RouterRunner.__call__ argv; Ruff/format3 were GREEN",
         "repair": "Only direct test callback parameter _argv->argv and del argv added; protocol keyword names now match. Product source bytes exact P7 candidate80573aaa.",
         "recheck_evidence": "Actual Windows static-only exec after the two-line repair: Ruff All checks passed!, format1 already formatted, strict Mypy no issues found in3 source files; shell exit0. No product imports or Windows product tests.",
         "linux_controls": "29 new selected/mismatched target cases plus all original affected controls UNRUN; P7 execution owner.", "phase_accepted": False}
out = area / "static-repaired.json"
if out.exists():
    raise RuntimeError("Preserve prior static repair evidence")
out.write_bytes((json.dumps(proof, indent=2) + "\n").encode())
hf = repo / "docs/HANDOFF.md"
before = hf.read_bytes()
text = before.decode()
line = "\n- **P6-NATIVE55-SELECTED-TARGET-ADOPTED-20261124 / TO P7 CODEX01a20b62:** actual three-path P7 patchb17ff61a adopted on VERSION after claimdd9b7cb2 and normal sync attempt. scripts/linux_gate.py80573aaa and retire direct test324abdd5 are exact supplied bytes; target bindings preserve closed endpoints/default/real OS fences and both actual S2/S3 callers carry job.target. First strictMypyRED1 measured the new test callback _argv versus protocol keyword argv; only those two callback lines corrected, Ruff/format and strictMypy3 now GREEN. Original result.json remains RED; static-repaired.json records actual current hashes. Same integrated review and actual official Linux affected B/requiredA remain pending; P7 retains execution then closed native55 on its test2, no known-bad6680 retry or duplicate native job. Current capacity THREE, one per dedicated target. Actual Root default release/whole Phase6 remains OPEN.\n"
if "P6-NATIVE55-SELECTED-TARGET-ADOPTED-20261124" in text or hf.read_bytes() != before:
    raise RuntimeError("Preserve current VERSION handoff")
hf.write_bytes(text.replace("# HANDOFF: current work\n", "# HANDOFF: current work\n" + line, 1).encode())
ledger = repo / "docs/spec/mistakes-ledger.md"
old = ledger.read_bytes()
addition = "\n\n### Closed native target selection must reach both census boundaries (P6/P7,2026-11-24)\n\nActual6680 test2 preparation refused TARGET before any remote census or mkrun because S2 still allowed only the default .3 endpoint. Preserve original archive1e88535f/no-created namespace. The exact bounded repair forwards job.target from both real S2/S3 callers, validates canonical RouterTarget host/int22/name, and derives the one selected native hostname from test/test2/test3. Production/aliases/cross-target mismatches remain refused; default test, actual OS/caps/UID/parent/FD/deadline/cleanup bytes stay held. The29 new direct cases cover all selectors and wrong endpoint/name/port/hostname combinations; actual Linux execution is still pending, so static checks are not native acceptance. Initial strictMypy caught a new callback parameter named _argv where RouterRunner requires keyword argv; the two-line test-only correction preserves all cases. Read callable Protocol keyword names along with types; retain the existing strict type checker as the automated guard.\n"
if "### Closed native target selection must reach both census boundaries" in old.decode():
    raise RuntimeError("Preserve prior target ledger")
ledger.write_bytes(old + addition.encode())
subprocess.run(["git", "-C", str(repo), "diff", "--check"], check=True)
print(json.dumps({"sha256": hashlib.sha256(out.read_bytes()).hexdigest(), "rows": rows}))
