"""Publish the author's held first coherent current-STATUS DATA source checkpoint."""
from pathlib import Path
import datetime
import hashlib
import json
import os
import subprocess

R = Path("C:/Users/NSDAA/CRYPTO")
W = R / ".claude/worktrees/p6-current-status-data"
E = R / ".cache/p6-full-closure/canary-schedule-20261113/current-status-data-author-v1"
packet_path = E / "checkpoint-001/CHECKPOINT.json"
sha = lambda raw: hashlib.sha256(raw).hexdigest()
assert sha(packet_path.read_bytes()) == "08914ace09029de506b296f423355c37d9ca46f9f506f2376451776961aea912"
packet = json.loads(packet_path.read_bytes())
files = packet["source3"]
expected = {name: value["sha256"] if isinstance(value, dict) else value for name, value in files.items()}
assert len(expected) == 3 and expected == {name: sha((W / name).read_bytes()) for name in expected}
stamp = datetime.datetime.now(datetime.timezone.utc).isoformat()
title = "| P6 current-account STATUS v2 paired DATA |"
now = (
    f"ANSWER {stamp} TO ROOT / CODEX-P5: Same currentSTATUSdata6 ownertransport/Codex01a1d35d-6f16/win-naji branchcodex/p6-current-status-data. "
    "FirstcoherentSOURCE3WIP08914 preserved ordinarycommit; sourcec7b16/b05d/3d904 held whileauthor buildsNEWtest3. AST/compileonly, initialstatic6FAIL239c(sourceheld)/runtimeUNRUN, no acceptance. "
    "Pureoperation2 noSID pairedmetadata+taggedID only; wholeoldstatus_protocol prefix held/v1validatorfixed, foursharedframe encode/decode branches additive only, inverse/staticstillpending. "
    "All6goal incomplete; authorresumes exact3source afterRootpreservation: pureID10args becomesone frozen slotted CurrentStatusOperationData exact10metadatafields, revalidatedathashconsumption/samecanonical10fields/tag/SHA; nativeint2constant/testtyping/format thenfullstatic/inverse/freeze. No maxargs waiver/opaque tuple/newauthority. "
    "CS01/CS02 remainexplicit beforeexecutablehookup, currentfamilyUNHOOKED/allruntime/Rootexecutor/services/IMAGEheld. "
    "Existingnativeverdict formal7675PASS17969 reused, Pairfull8running11980, strictHTTP6source+Rootcontextrepair/statics sourceonly beforeactualgates; allfull6OPEN."
)
assert not subprocess.check_output(["git", "diff", "--cached", "--name-only"], cwd=W).strip()
path = W / "docs/HANDOFF.md"
assert not subprocess.check_output(["git", "status", "--porcelain", "--", "docs/HANDOFF.md"], cwd=W).strip()
raw = path.read_bytes()
text = raw.decode("utf-8").replace("\r\n", "\n")
paragraphs = [p for p in text.split("\n\n") if not (p.startswith("ANSWER 2026-11-13") and "TO ROOT / CODEX-P5:" in p)]
text = "\n\n".join(paragraphs).replace("## Now (current entries only)\n", "## Now (current entries only)\n\n" + now + "\n", 1)
lines = text.splitlines()
for i, line in enumerate(lines):
    if line.startswith(title):
        cells = line.split("|")
        cells[3] = " FirstcoherentSOURCE3WIP08914/c7b16-b05d-3d904 ordinarypreserved. ASTcompileonly/initialstatic6FAIL239c/sourceheld/test3INPROGRESS. Nextnarrow10fieldDATAvalueobjectID+versionconstant/testtyping thenexact6statics/inverse/freeze/review/gates. PureDATAfamilyUNHOOKED/CS01-02OPEN/no native/default/full6 acceptance. "
        lines[i] = "|".join(cells)
text = "\n".join(lines) + "\n"
text = text.replace("## ملخص للمستخدم (Arabic summary for the user)\n", "## ملخص للمستخدم (Arabic summary for the user)\n\n- حُفظ أول مصدر مترابط لعقدSTATUS الجديد دون تشغيله؛ اختبارات العقد وفحوصه الثابتة قيد الاستكمال. لا يفعّل فحص الإقلاع أو يمنح جاهزية؛ الربط والقبول الكامل باقيان.\n", 1)
tmp = path.with_name(".HANDOFF.current-status-wip3.tmp")
assert not tmp.exists()
tmp.write_text(text, encoding="utf-8", newline="\n")
assert path.read_bytes() == raw
os.replace(tmp, path)
assert expected == {name: sha((W / name).read_bytes()) for name in expected}
subprocess.run(["git", "add", "--", *expected, "docs/HANDOFF.md"], cwd=W, check=True)
subprocess.run(["git", "commit", "-m", "WIP: preserve paired current-status data source before static qualification"], cwd=W, check=True)
head = subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=W, text=True).strip()
subprocess.run(["git", "push", "origin", "codex/p6-current-status-data"], cwd=W, check=True)
(E / "checkpoint-001/PUBLISHED.json").write_text(json.dumps({"source_commit": head, "source": expected,
    "scope": "WIP_COMPILE_AST_ONLY_INITIAL_STATIC6_FAIL_239C_RUNTIME_UNRUN"}, indent=2) + "\n", encoding="utf-8", newline="\n")
assert not subprocess.check_output(["git", "diff", "--cached", "--name-only"], cwd=R).strip()
path = R / "docs/HANDOFF.md"
assert not subprocess.check_output(["git", "status", "--porcelain", "--", "docs/HANDOFF.md"], cwd=R).strip()
raw = path.read_bytes()
text = raw.decode("utf-8").replace("\r\n", "\n")
paragraphs = text.split("\n\n")
own = [p for p in paragraphs if p.startswith("ANSWER 2026-11-13") and "TO ROOT / CODEX-P5:" in p]
assert len(own) == 1
prefix = own[0].split(" Exact disjoint Timers8+CurrentSTATUSdata6 CLAIMS")[0]
replacement = prefix + f" Timers8 claimedf4f/04900 implementationACTIVE, coherent388db LOCALsnapshot/notyetpublished (originalsyncLOCK_HELD); currentSTATUSdata6 claimededd05, SOURCE3WIP08914 nowPUBLISHED{head}/compileASTonly/initialstatic6FAIL239c/sourceheld/test3ACTIVE. Narrow10fieldDATAvalueobjectID+versionconstant/testtyping/staticrepairNEXT; no lintwaiver/newauthority. Rootleases8+6disjoint andRoothelpersheld, all6executableruntimeUNHOOKED/CS01-02OPEN."
text = text.replace(own[0], replacement, 1)
lines = text.splitlines()
for i, line in enumerate(lines):
    if line.startswith(title):
        cells = line.split("|")
        cells[3] = f" SOURCE3WIP08914 PUBLISHED{head}; compileASTonly/initialstatic6FAIL239c/sourceheld/NEWtest3ACTIVE. Exact6dataGoalINCOMPLETE/UNHOOKED/CS01-02OPEN. Next10fieldDATAobjectID/versionconstant/testtyping thenfull6statics/inverse/freeze+review/gates; no native/default/full6acceptance. "
        lines[i] = "|".join(cells)
    elif line.startswith("| P6 automatic backoff quota and idle producer |"):
        cells = line.split("|")
        cells[3] = " Exact8claimedf4f/04900 IMPLEMENTATIONACTIVE; firstcoherent388db LOCALsnapshot notpublishedyet/syncLOCK_HELD. Originalruntime/history-v1/oldtestsheld. Complete8/static/inverse/freeze+independentreview/gatesNEXT; dependentcurrentSTATUS/notification/full6OPEN. "
        lines[i] = "|".join(cells)
text = "\n".join(lines) + "\n"
tmp = path.with_name(".HANDOFF.current-status-wip3-main.tmp")
assert not tmp.exists()
tmp.write_text(text, encoding="utf-8", newline="\n")
assert path.read_bytes() == raw
os.replace(tmp, path)
subprocess.run(["git", "add", "--", "docs/HANDOFF.md"], cwd=R, check=True)
subprocess.run(["git", "commit", "-m", "Record published current-status data WIP and active timer implementation"], cwd=R, check=True)
subprocess.run(["git", "push", "origin", "main"], cwd=R, check=True)
print("CURRENT_STATUS_DATA_WIP3_PUBLISHED", head, flush=True)
