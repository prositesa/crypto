import hashlib
import json
from pathlib import Path
import subprocess

ROOT = Path("C:/Users/NSDAA/CRYPTO/.claude/worktrees/p6-train7-account-record-repair")
Q = Path("C:/Users/NSDAA/CRYPTO/.cache/p6-full-closure/train7-pr142-inherited-repair-v1/account-record-fixtures-e11")
proof = json.loads((Q / "SOURCE_INVERSE_ORACLE_PROOF.json").read_text(encoding="utf-8"))
for path, digest in proof["inputs"].items():
    assert hashlib.sha256((ROOT / path).read_bytes()).hexdigest() == digest
handoff = ROOT / "docs/HANDOFF.md"
raw = handoff.read_bytes()
lines = raw.decode("utf-8").splitlines(keepends=True)
summary = "- E11 جهّز إصلاح تجهيزات إخفاقات PR142 الـ32 في ثمانية اختبارات ومساعدين، والفحوص الساكنة ناجحة. العينات20 السابقة وشروط9 اختبارات سلبية محفوظة؛ التنفيذ والقبول الكامل واكتمال العمليات الفعلية ما زالت مفتوحة. Root يدمج نفس142 ويفحص الاتحاد؛ native0.\n"
now = (
    "- **TRAIN7 PR142 account-record fixture attribution and repair CURRENT:** SOURCE PREPARED / NATIVE UNRUN, "
    "/root/e11_takeover for Root01a187fc / win-naji, 2026-11-07 21:17 UTC; SAME bounded repair branch "
    "codex/p6-train7-account-record-repair based b816e7822afe5e25ff0113178ca92c379f742cd6. "
    "Original official clean cc445 ARM32 own failures (within83 train inherited) retained. Exact8 tests+2 explicitly "
    "released helpers only, no product/deploy/scripts changes. Actual original account/current STATUS/installation/operation "
    "prerequisites now explicit opt-in DATA; default owners/StatusOwnerData.connect/status rig inverses exact. "
    "Sole ACCOUNT_ACTIVATE writer unchanged; measured native provenance reader catalog only extended. "
    "Original20 synthetic record bodies/order exact, appended original INTENT21 DTO seal/read validates. "
    "Ruff/format/strictmypy all own paths GREEN using unchanged3 record receipts+7 account receipts+final1 catalog qualification. "
    "All32 original failed function names/parametrize spellings retained;9 original negative assertion/refusal groups exact. "
    "HUMAN->INTENT->PUBLISHED/DEFERRED/no completion and original SIGNOUT AccountOperationRequestV1 lineage verified in source controls; "
    "tombstone negatives explicitly original Journal/Book reducer DATA, not physical completion. "
    "Old signedout completion goal remains OPEN; no fake terminal/result/UID/mount/CLI proof. "
    "Kernel result fixture preserves original peer/read/size/deadline/raw bytes and all result/stray controls, "
    "with an explicit bounded DATA delivery barrier released in finally after actual STATUS/exact dispatch. "
    "Canonical evidence .cache/p6-full-closure/train7-pr142-inherited-repair-v1/account-record-fixtures-e11/: "
    "SOURCE_INVERSE_ORACLE_PROOF.json SHAa4697a4de6806de1dfbf2e6ed427469aeca7eff9d0ae96201cd17c3b167b580f; "
    "preedit causes/original failures/draft preparation failures preserved. Rule47 current142 reused, no46 conflict. "
    "Parent directs ONE ordinary integration into SAME142/current42d with both claims preserved, then current union "
    "default pregate+printed all-owner affected scope and coordinated actual native checks/integrated review. "
    "Do not replay predictably inherited RED on superseded b816 or merge142 back here. "
    "Native/Docker/router0 after repair; integrated review/whole gates/release/5+6 remain OPEN. "
    "Normal status/sync both LOCK_HELD, no override/sync-success assertion. "
    "Frozen getter444/SYSTEMcbeb/Source proposal6eff347b unchanged; SYSTEM original diagnostic setup timeout is NOT its blocker cause. "
    "NEXT Root consumes clean frozen source commit and SOURCE_FREEZE.json; no new PR or ready-head/merge acceptance.\n"
)
row = (
    "| TRAIN7 PR142 account-record fixture attribution and repair | Root01a187fc / E11_takeover / win-naji; "
    "isolated SAME142 repair | SOURCE PREPARED / NATIVE UNRUN; exact10 leased test/helper files only. "
    "Statics GREEN; old20 sample bytes/order,3 default inverses and9 negative groups exact; original32 failures preserved. "
    "Original staged operation publication/current STATUS and native result scheduling explicit DATA; real signedout completion OPEN. "
    "Source proof a4697a4d; Root ordinary-merge SAME142 then one current-union pregate/affected native/integrated review. "
    "No product edit/native/whole/phase/CLI acceptance. |\n"
)
seen = [0, 0, 0]
for i, line in enumerate(lines):
    if line.startswith("- E11 CLAIMED actual PR142"):
        lines[i] = summary
        seen[0] += 1
    elif line.startswith("- **TRAIN7 PR142 account-record fixture attribution and repair CURRENT CLAIM:**"):
        lines[i] = now
        seen[1] += 1
    elif line.startswith("| TRAIN7 PR142 account-record fixture attribution and repair |"):
        lines[i] = row
        seen[2] += 1
assert seen == [1, 1, 1], seen
assert handoff.read_bytes() == raw
handoff.write_bytes("".join(lines).encode("utf-8"))
subprocess.run(["git", "diff", "--check"], cwd=ROOT, check=True)
subprocess.run(["git", "add", "--", "docs/HANDOFF.md", *proof["inputs"]], cwd=ROOT, check=True)
subprocess.run(["git", "commit", "-m", "test: repair current account and record fixture prerequisites"], cwd=ROOT, check=True)
head = subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=ROOT, text=True).strip()
assert not subprocess.check_output(["git", "status", "--porcelain"], cwd=ROOT)
delta = subprocess.check_output(["git", "diff", proof["base"], head, "--", "tests"], cwd=ROOT)
(Q / "FULL_TEST_DELTA.patch").write_bytes(delta)
out = {
    "status": "CLEAN_FROZEN_SOURCE_PREPARATION_ONLY_NOT_READY_FOR_MAIN",
    "head": head,
    "tree": subprocess.check_output(["git", "rev-parse", "HEAD^{tree}"], cwd=ROOT, text=True).strip(),
    "branch": "codex/p6-train7-account-record-repair",
    "worktree": str(ROOT),
    "base": proof["base"],
    "source_proof_sha256": hashlib.sha256((Q / "SOURCE_INVERSE_ORACLE_PROOF.json").read_bytes()).hexdigest(),
    "delta_sha256": hashlib.sha256(delta).hexdigest(),
    "inputs": proof["inputs"],
    "native_after_repair": "UNRUN",
    "next": "Root ordinary-merges SAME142/current42d, preserves both HF claims, runs one current union pregate and printed affected owner scope before native/review; no backmerge/inheritedRED replay",
}
(Q / "SOURCE_FREEZE.json").write_bytes((json.dumps(out, indent=2) + "\n").encode("utf-8"))
print(json.dumps({"head": head, "tree": out["tree"], "proof": out["source_proof_sha256"], "freeze_sha256": hashlib.sha256((Q / "SOURCE_FREEZE.json").read_bytes()).hexdigest()}, indent=2))
