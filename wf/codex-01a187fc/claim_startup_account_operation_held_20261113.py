from pathlib import Path
import hashlib
import json
import os
import subprocess

R = Path("C:/Users/NSDAA/CRYPTO")
W = R / ".claude/worktrees/p6-current-status-startup"
B = R / ".cache/p6-full-closure/canary-schedule-20261113/startup-vertical-source-lease-v1"
E = B / "account-operation-held-companion-v1"
name = "src/trader/sys/service/brain_account_operation.py"
assert not E.exists()
assert not subprocess.check_output(["git", "diff", "--cached", "--name-only"], cwd=W).strip()
assert not subprocess.check_output(["git", "diff", "--name-only", "--", name], cwd=W).strip()
raw = (W / name).read_bytes()
E.mkdir()
(E / "BASELINE.py").write_bytes(raw)
claim = {
    "owner": "Root existing43-path continuation; implementation delegated same Core author",
    "effective_scope": "Phase6 c70 genuine original account-operation idle prerequisite, not a new operation or feature",
    "new_companion_file": name, "baseline_sha256": hashlib.sha256(raw).hexdigest(),
    "exact_source_change": [
        "Runtime.py define distinguished AccountOperationHeldError subclass of original RuntimeRefusedError with same constant code",
        "Original AccountOperationOwner.check_provider_idle after _inputs and notclosed original fences raises typedHeld only known unrecovered/pending business state",
        "Runtime.current_status_idle catches ONLY that genuine typedHeld and returnsFalse before reserve/pub; no catch by code or generic RuntimeError",
        "All original ledger/owner/schema/custody/proof failures continue to propagate; no duplicate account/debt projection",
    ],
    "fixed": "All other AccountOperationOwner methods, positiveidle path, authority fences, Root ABI/record/code payloads/native actions",
    "control": "Genuine original pending account operation then original clean terminal retirement/wake, no early startup/globalbroken/retry; foreign/unknown owner failure still propagates",
    "paths": [name, "src/trader/agent/brain/runtime.py", "tests/unit/service/test_brain_current_status.py"],
    "workboard": "Exact legacy Root43 lease includes this file; no other active writer found, new current source companion claimed here before editing",
    "status": "CLAIM_BEFORE_SOURCE_EDITS_NO_RUNTIME_FAILURE_CLAIM",
}
(E / "CLAIM.json").write_text(json.dumps(claim, indent=2) + "\n", encoding="utf-8", newline="\n")
hf = W / "docs/HANDOFF.md"
old = hf.read_bytes()
text = old.decode("utf-8")
parts = text.split("\n\n")
matches = [i for i, p in enumerate(parts) if p.startswith("ANSWER ") and "CURRENTSTARTUP" in p]
assert len(matches) == 1
parts[matches[0]] += (
    " ROOTCLAIM BEFORE EDIT account-operation-held-companion-v1: additionalexactoriginalOwnerfile "
    "src/trader/sys/service/brain_account_operation.py check_provider_idle/importonly, existingRoot43/no otherwriter. "
    "Known genuine unrecovered/pending AccountOperation currently raisesgenericCTX andbreakswholecurrentRuntime; "
    "typedAccountOperationHeldError inownedRuntime (subclassRuntimeRefused/samecode), raisedONLYafteroriginal_inputs/notclosed "
    "foractualknownheldbusiness; current_status_idle catchONLYthat type→False before reserve/pub. "
    "Allunknownowner/schema/journal/nativeproof failures keeporiginalpropagation/no broadcodecatch/duplicatedbook/newgrant. "
    "SameCoreauthor exactcompanion+Runtime+newCoretest control originalpending→realterminalwake+unknownnegative. "
    "KnownSOURCEfinding only; afterthistrackedclaim authorreleased, runtimeUNRUN/phase6OPEN."
)
text = "\n\n".join(parts)
lines = text.splitlines()
rows = [i for i, l in enumerate(lines) if l.startswith("| P6 genuine current-account STARTUP STATUS vertical |")]
assert len(rows) == 1
assert lines[rows[0]].endswith(" |")
lines[rows[0]] = lines[rows[0]][:-2] + " ROOTCLAIM extraoriginalAccountOperationOwner1 beforeedit/typedknownheldonly/currentidlefalse/unknownpropagates/Coreauthor+genuinecontrol; no newgrant/runtimecredit. |"
summaries = [i for i, l in enumerate(lines) if l.startswith("- حُفظ تنفيذSTATUS عند الإقلاع")]
assert len(summaries) == 1
lines[summaries[0]] += " حُجز تصحيح إبقاء انشغال عملية الحساب محليًا دون تعطيلCore كله، مع بقاء الأعطال غير المعروفة ظاهرة."
text = "\n".join(lines) + "\n"
assert hf.read_bytes() == old
tmp = hf.with_name(hf.name + ".root-cas-tmp")
assert not tmp.exists()
tmp.write_text(text, encoding="utf-8", newline="\n")
assert hf.read_bytes() == old
os.replace(tmp, hf)
subprocess.run(["git", "add", "--", "docs/HANDOFF.md"], cwd=W, check=True)
assert subprocess.check_output(["git", "diff", "--cached", "--name-only"], cwd=W).strip() == b"docs/HANDOFF.md"
subprocess.run(["git", "commit", "-m", "docs: claim exact original account-operation held companion"], cwd=W, check=True)
head = subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=W).decode().strip()
subprocess.run(["git", "push", "origin", "HEAD:refs/heads/codex/p6-current-status-startup"], cwd=W, check=True)
assert subprocess.check_output(["git", "ls-remote", "origin", "refs/heads/codex/p6-current-status-startup"], cwd=W).decode().split()[0] == head
(E / "CLAIM_COMMIT.json").write_text(json.dumps({"head": head, "claim_sha256": hashlib.sha256((E / "CLAIM.json").read_bytes()).hexdigest(),
    "source_unchanged": hashlib.sha256((W / name).read_bytes()).hexdigest() == claim["baseline_sha256"]}, indent=2) + "\n", encoding="utf-8", newline="\n")
print(json.dumps({"head": head, "claim_sha256": hashlib.sha256((E / "CLAIM.json").read_bytes()).hexdigest()}))
