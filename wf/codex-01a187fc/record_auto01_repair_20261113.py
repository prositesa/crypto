"""Preserve the frozen AUTO01 source repair, with no test or native execution."""
from pathlib import Path
import datetime
import hashlib
import json
import os
import subprocess

R = Path("C:/Users/NSDAA/CRYPTO")
W = R / ".claude/worktrees/p6-canary-schedule"
E = R / ".cache/p6-full-closure/canary-schedule-20261113"
sha = lambda raw: hashlib.sha256(raw).hexdigest()
checkpoint = E / "author-v1/CHECKPOINT_08_AUTO01_REPAIR_FROZEN.json"
assert sha(checkpoint.read_bytes()) == "b5fbc94e9221320b4888bdc8cc8fb592b8148e9b0de80d518f4aa780cee354d6"
files = {
    "src/trader/agent/brain/runtime.py": "72798aa539d167c73631a615bc4a056b9d452294ea0fcb574f1cea603836a174",
    "src/trader/sys/service/brain_canary_schedule.py": "dd98c5994f99c66939d96fc5cdbc4047526b3e770245102d8ddb12f1bd8c5562",
}
for name, pin in files.items():
    assert sha((W / name).read_bytes()) == pin, name
assert sha((W / "tests/unit/service/test_brain_canary_schedule.py").read_bytes()) == "0b7c18e9ced498be1deecd134f50119c880552b62f44e482e512630ab3475070"

docs = ["AGENTS.md", "docs/spec/mistakes-ledger.md", "docs/HANDOFF.md"]
original = {name: (W / name).read_bytes() for name in docs}
texts = {name: raw.decode("utf-8").replace("\r\n", "\n") for name, raw in original.items()}
stop = "## 5. Before you stop (or when a usage limit is near)"
now_marker = "## Now (current entries only)\n"
summary_marker = "## ملخص للمستخدم (Arabic summary for the user)\n"
assert texts["AGENTS.md"].count(stop) == 1
assert texts["docs/HANDOFF.md"].count(now_marker) == 1
assert texts["docs/HANDOFF.md"].count(summary_marker) == 1
assert sum(line.startswith("| P6 automatic post-signin canary producer |") for line in texts["docs/HANDOFF.md"].splitlines()) == 1
rule = "- Deferred original work observes unfinished original queued Futures and actual original queue or pending-entry retirement. Notify only after original removal and final queue shape; a terminal Future alone retires no native debt. A wake rechecks current facts for an unattempted source and changes no debit, refund, retry, admission or readiness rule.\n\n"
assert rule not in texts["AGENTS.md"]
texts["AGENTS.md"] = texts["AGENTS.md"].replace(stop, rule + stop, 1)
texts["docs/spec/mistakes-ledger.md"] += """

### 2026-11-13 Root / Phase6: unattempted post-signin work missed original debt-retirement wake

Independent e800 identified AUTO01. Original21 controls passed3511; new tests-only fbdec then failed3/0PASS/CLEAN ad3baa at missing automatic-frame oracles after original dispatch, accounting and actual queue/debt retirement assertions. Strict zero-pass finding remains preserved. The source candidate observes original unfinished queued Futures under the unchanged guard, and sends the existing event after original pending deletion in expire/receive and final queue/heap shape. No polling, retry of attempted source, refund, budget, account/model/default, native effect or readiness change. Static2948 and inverse e8b4 restore whole old runtime e5b3/schedule3602 bytes; only _pump/_expire/receive/_busy AST changed; _one/_probe/business paths remain exact. All24 cases/test0b7c fixed; repaired3 runtime UNRUN here. Review/current affected qualification remain open; durable verdict/backoff/quota expiry/startup STATUS are separate remaining Phase6 obligations.
"""
utc = datetime.datetime.now(datetime.timezone.utc).isoformat()
now = (
    f"ANSWER {utc} TO ROOT / CODEX-P5: AUTO01 sourcefix frozenb5fbc94e/static294856b3PASS/inversee8b4 wholeoldruntimee5b3/schedule3602 exact. "
    "Runtime72798aa5/scheduledd98c599 observe originalnotdonequeuedFutures; existingEvent onlyAFTER originalpendingdeletion in_expire/receive and originalfinalqueue+heap. "
    "Originalnotdone/notwatching/busyownership/_one/_probe/business/currentness/submit/seen-dedup/unknownerrors exact; no polling/retry/debit/refund/readiness/default effect. "
    "Tests0b7c/all24BYTEEXACT, originalbaselinead3 3FAIL0PASS/CLEAN strictfinding retained; prior21PASS3511 reused. "
    "Source runtimeUNRUN; independentdelta/sourcebatchreview/currentPG then repaired3+affectedqualificationNEXT. Rule/ledgerSAMEcommit. "
    "RequiredP6scope continuesparallel/no blanketfreeze; nativeR2success628e/7add underP5resolver/window. Devicehealthy22PASS e66/full6formalrunning52260, Coreprivate4WIPcontinues."
)
handoff = texts["docs/HANDOFF.md"].replace(now_marker, now_marker + "\n" + now + "\n", 1)
lines = handoff.splitlines()
for index, line in enumerate(lines):
    if line.startswith("| P6 automatic post-signin canary producer |"):
        cells = line.split("|")
        cells[3] = " ActualAUTO01baseline3REDad3 afterold21PASS3511 retained. Fix2b5fb/runtime7279/scheduledd98 staticPASS2948/inversee8b4, all24tests0b7cfixed. Independentdelta review/currentPG then repaired3NEXT; fullaffected/backoff/startup/default/full6OPEN. "
        lines[index] = "|".join(cells)
handoff = "\n".join(lines) + "\n"
texts["docs/HANDOFF.md"] = handoff.replace(summary_marker, summary_marker + "\n- حُفظ إصلاح استئناف المنتج الآلي مع ثبات الاختبارات والمحاسبة. الفحوص الثابتة ناجحة؛ المراجعة والتشغيل والنطاق المتأثر باقية، وبقية متطلبات٦ مستمرة.\n", 1)
for name in docs:
    assert (W / name).read_bytes() == original[name]
for name in docs:
    target = W / name
    temporary = target.with_name("." + target.name + ".auto01.tmp")
    assert not temporary.exists()
    temporary.write_text(texts[name], encoding="utf-8", newline="\n")
    assert target.read_bytes() == original[name]
    os.replace(temporary, target)
subprocess.run(["git", "add", "--", *files, *docs], cwd=W, check=True)
subprocess.run(["git", "commit", "-m", "Wake unattempted sign-in canary after original queue and debt retirement"], cwd=W, check=True)
subprocess.run(["git", "push", "origin", "codex/p6-canary-schedule"], cwd=W, check=True)
head = subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=W, text=True).strip()
tree = subprocess.check_output(["git", "rev-parse", "HEAD^{tree}"], cwd=W, text=True).strip()
(E / "AUTO01_REPAIR_FREEZE.json").write_text(json.dumps({"head": head, "tree": tree, "count": 2495, "source": files, "all24test0b7cfixed": True}, indent=2) + "\n", encoding="utf-8", newline="\n")
print("AUTO01_REPAIR_FREEZE", head, tree)
