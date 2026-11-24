"""Apply only checked current-source hunks after the committed/synced bounded claim."""

import ast
import hashlib
import json
from pathlib import Path
import subprocess


CANON = Path("C:/Users/NSDAA/CRYPTO")
REPO = CANON / ".claude/worktrees/p6-version-01a20b61"
P5 = Path("C:/Users/NSDAA/.codex/worktrees/d4ff/CRYPTO")
ROOT = CANON / ".cache/integration/p6-version-simplify-01a20b61/native55-adoption-20261124"
ready_path = ROOT / "READY.json"
if hashlib.sha256(ready_path.read_bytes()).hexdigest() != "1edf5545088e0fb70ee1aa8882522505d4527c2728a2e4eabe36348c39b0d7df":
    raise RuntimeError("Prepared current inputs moved")
ready = json.loads(ready_path.read_text(encoding="utf-8"))


def git(repo, *args):
    return subprocess.run(["git", "-C", str(repo), *args], capture_output=True, check=True, timeout=60).stdout


def declaration(content):
    rows = [node for node in ast.parse(content).body if isinstance(node, ast.Assign) and any(isinstance(target, ast.Name) and target.id == "ROLE_PRECONDITIONS" for target in node.targets)]
    if len(rows) != 1 or not isinstance(rows[0].value, ast.Call):
        raise RuntimeError("Expected actual closed declaration")
    return ast.literal_eval(rows[0].value.args[0])


if git(REPO, "rev-parse", "HEAD").decode().strip() != ready["claim_head"] or git(REPO, "status", "--porcelain"):
    raise RuntimeError("VERSION claim source changed")
shared = ["scripts/linux_gate.py", "scripts/linux_si9_root_control.py"]
paths = list(ready["rows"])
if git(P5, "status", "--porcelain", "--", *paths):
    raise RuntimeError("Preserve fresh P5 shared changes")
for path, row in ready["rows"].items():
    if hashlib.sha256((REPO / path).read_bytes()).hexdigest() != row["before_sha256"] or hashlib.sha256((ROOT / "candidate" / path).read_bytes()).hexdigest() != row["candidate_sha256"]:
        raise RuntimeError("Actual before/candidate source changed")
    if path in shared and hashlib.sha256((P5 / path).read_bytes()).hexdigest() != row["p5_current_sha256"]:
        raise RuntimeError("Fresh P5 source bytes changed")
before = declaration((REPO / shared[1]).read_bytes())
after = declaration((ROOT / "candidate" / shared[1]).read_bytes())
if set(after) != set(before) | {"cli-installed"} or any(after[name] != value for name, value in before.items()):
    raise RuntimeError("Existing real precondition declarations changed")
if after["cli-installed"] != (("caps_required", ("PRESENT",)), ("container", ("TRADER_TEST",)), ("credentials", ("ROOT",)), ("prefix_parents", ("ROOT_SAFE",))):
    raise RuntimeError("Actual closed CLI preconditions differ from the agreed narrow scope")
patches = [str(ROOT / "patches" / (path.replace("/", "__") + ".patch")) for path in paths]
git(REPO, "apply", "--check", *patches)
git(REPO, "apply", *patches)
for path, row in ready["rows"].items():
    if hashlib.sha256((REPO / path).read_bytes()).hexdigest() != row["candidate_sha256"]:
        raise RuntimeError("Applied source is not exact checked candidate")
proof = {"status": "ADOPTED_SOURCE_UNCOMMITTED_STATIC_GREEN_RUNTIME_AND_REVIEW_PENDING", "claim_head": ready["claim_head"], "p5_head_at_preparation": ready["p5_head"], "p5_head_at_apply": git(P5, "rev-parse", "HEAD").decode().strip(), "p5_shared_bytes_held": True, "existing3_precondition_rows_exactly_held": True, "ready_sha256": hashlib.sha256(ready_path.read_bytes()).hexdigest(), "rows": ready["rows"], "source2_r4_exact": True, "working_delta": git(REPO, "diff", "--stat", "--", *paths).decode(), "native_target_when_ready": "test2", "native_jobs": 0, "windows_product_tests_run": False}
(ROOT / "adoption-proof.json").write_bytes((json.dumps(proof, indent=2) + "\n").encode())
handoff = REPO / "docs/HANDOFF.md"
hf_before = handoff.read_bytes()
text = hf_before.decode()
anchor = "# HANDOFF: current work\n\n"
if text.count(anchor) != 1:
    raise RuntimeError("Preserve current HANDOFF; unexpected title")
line = "- **P6-NATIVE55-CURRENT-SOURCE-20261124:** bounded R4 hooks now adopted by exact checked git-apply hunks in the released existing2 scripts; no stale whole-file copying. Current VERSION6cc/eeac->dc65c384/4f5f2418, actual current P5 shared bytes725e8f48/3bfcd6b1 retained unchanged in its own carrier; all321 existing VERSION gate functions retained (310exact,11 narrow dispatch/courier/fence edits,+2), all138 control functions held,+fixed CLI entry. All original3 actual precondition rows and other DATA tables held; additive CLI4 native fields only. Direct precondition consumer now includes the fourth closed case, exact independent table and real S3 source3 pin/legB/dispatch/retire/declared-native-field checks; native parent refusal precedes CLI dispatch. First2 fixture C90113>12 static refusals preserved; flattened ordinary test helper keeps CLI/legacy call oracles distinct, no lint waiver/assertion retired. Current Ruff/format3+strictMypy3 evidence GREEN by exact unchanged-source reuse and changed-fixture recheck; CACHE adoption-proof/READY1edf5545 bind inputs. Source review/full official pre-gate/tool-selected B+required A and whole prior40B/24A acceptance remain pending; no runtime/native/default/phase upgrade. Future native target is explicit test2 (.4), globalmax2, no RouterOS changes. Claim7665 normal sync returned LOCK_HELD, preserved; prior normal sync up196/down0 refused75573 deletions. Refused4c2 freeze untouched.\n\n"
if "P6-NATIVE55-CURRENT-SOURCE-20261124" in text:
    raise RuntimeError("Preserve existing source result")
if handoff.read_bytes() != hf_before:
    raise RuntimeError("Concurrent HANDOFF write")
handoff.write_bytes(text.replace(anchor, anchor + line, 1).encode())
ledger = REPO / "docs/spec/mistakes-ledger.md"
ledger_before = ledger.read_bytes()
entry = "\n\n### Native installer closed transport and direct declaration consumer must move together (Phase6,2026-11-24)\n\nCurrent full fee86 source qualification preserved the genuine cli-installed selector failure (B3751PASS/10RED, A1486PASS/3RED); original runtime installer source alone was not reachable through the existing closed router transport. The reviewed R4 adaptation is now applied against actual current VERSION bytes after the bounded P5 release, preserving every existing function and all original3 native precondition rows. Its directly affected consumer still enumerated only3 cases. It now declares the fourth CLI literal/table and exercises the real S3 dispatch with its fixed third source pin and B-only job, declared native parent read and refusal before any CLI fixture effect. Preserve separate CLI/legacy call observations; changing a fixture to log according to the requested case would mask wrong dispatch. First2 static attempts measured C90113>12 in the expanded fixture; moving only the ordinary CLI recorder helper out of the nested fixture solved it without a waiver, removed guard or changed oracle. Current Ruff/format3 and strictMypy3 evidence is GREEN; Linux runtime/review/native acceptance remain pending. Rule: a new closed native case updates dispatch, literal declaration, fixed source/pin set, job contract and independent direct consumer in the same source commit; an existing role fixture keeps its actual old call/retirement behavior. Canonical proof: .cache/integration/p6-version-simplify-01a20b61/native55-adoption-20261124/; this is no Windows product-test credit.\n"
if "### Native installer closed transport and direct declaration consumer must move together" in ledger_before.decode():
    raise RuntimeError("Preserve existing ledger entry")
if ledger.read_bytes() != ledger_before:
    raise RuntimeError("Concurrent ledger write")
ledger.write_bytes(ledger_before + entry.encode())
print(json.dumps({"status": proof["status"], "proof_sha256": hashlib.sha256((ROOT / "adoption-proof.json").read_bytes()).hexdigest(), "paths": paths}))
