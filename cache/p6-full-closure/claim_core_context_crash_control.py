from pathlib import Path
import hashlib
import json
import subprocess

root = Path("C:/Users/NSDAA/CRYPTO")
repo = root / ".claude/worktrees/wf_9d669769-6a3-9"
base = root / ".cache/p6-full-closure/account-custody-v1/core-context-crash"
base.mkdir(exist_ok=True)
source = "src/trader/sys/service/brain_account_context.py"
assert hashlib.sha256((repo / source).read_bytes()).hexdigest() == "0edda17722319716a16241e1cbc83e88def0c8fb7fbee3248406ee3282120442"
claim = {
    "owner": "ROOT01a187fc / helperworker test-only / win-naji",
    "new_test_only": "tests/unit/service/test_brain_context_crash.py",
    "production_source_readonly_until_causal_proof": source,
    "source_sha256": "0edda17722319716a16241e1cbc83e88def0c8fb7fbee3248406ee3282120442",
    "scope": "Provisional independent IR14: real Core context no-replace link/unlink window, actual fork/SIGKILL and distinct restarted owner. Reuse native actual-files synthetic directory-profile fixture, never fake uid/stat or claim Core1001/RO/P0. Demonstrate published fixed login path nlink2 blocks exact-session retirement/replacement after restart. Preserve wrong-session/foreign alias/corrupt file refusal, no auto adoption/overwrite/foreign temp cleanup. Actual durable journal/admin context lineage must exist.",
    "workflow": "Test first+static/AST; Root freezes and runs actual failing controls before source lease. If native syscall boundary changes, later separately claimed harness-only hook retarget preserves all payloads/assertions/kill/restart effects and original failure.",
}
(base / "ownership.json").write_text(json.dumps(claim, indent=2) + "\n", encoding="utf-8", newline="\n")
path = repo / "docs/HANDOFF.md"
original = path.read_bytes()
lines = original.decode("utf-8").splitlines()
i = next(i for i,line in enumerate(lines) if line.startswith("- **P6 integrated startup CURRENT CLAIM"))
lines[i] += " NEWIR14provisional independentfinding: newCorepublisher0edda link->unlink crashwindow onfixedlogin path distinctfromoldIMAGEIR12; helperworker leasesNEWtest_brain_context_crash.py TESTONLY actualfork/SIGKILL/restart, source readonlyuntilcausalproof; no overwrite/adopt/foreigncleanup waiver."
row = "| P6 IR14 Core context crash publication | ROOT01a187fc / helperworker test-only / win-naji | CLAIM core-context-crash/ownership.json NEWtest_brain_context_crash.py only; actualfork/SIGKILL+restart between Corelink/unlink atfixedlogin path, realjournal/owner cleanup and negative fences. Source0edda readonlyuntilactualcausalproof; distinctfromclosedoldIMAGEIR12. Test/static/nativeUNRUN; whole6OPEN. |"
assert not any(line.startswith("| P6 IR14 Core context crash publication |") for line in lines)
i = next(i for i,line in enumerate(lines) if line.startswith("| Phase 6 full closure ("))
lines.insert(i+1,row)
i = next(i for i,line in enumerate(lines) if line.startswith("- 2026-10-30 (ROOT الحالي):"))
lines[i] += " كشفت المراجعة نافذة انقطاع جديدة في نشر إذن Core؛ يُكتب شاهد انقطاع فعلي أولًا، بلا تعديل للمصدر قبل ثبوته."
assert path.read_bytes() == original
path.write_text("\n".join(lines) + "\n", encoding="utf-8", newline="\n")
for command in (["git","add","docs/HANDOFF.md"],["git","commit","-m","docs(p6): claim causal Core context crash control before source changes"],["git","push","origin","claude/p6-attestd-runkinds"]):
    subprocess.run(command,cwd=repo,check=True)
