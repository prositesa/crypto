"""Publish the held coherent eight-file timer WIP with its actual RED static result."""
from pathlib import Path
import datetime
import hashlib
import json
import os
import subprocess

R = Path("C:/Users/NSDAA/CRYPTO")
W = R / ".claude/worktrees/p6-canary-timers"
E = R / ".cache/p6-full-closure/canary-schedule-20261113/author-v1/timers-implementation-v1"
sha = lambda raw: hashlib.sha256(raw).hexdigest()
packet_path = E / "checkpoint-002-eight-path-wip/CHECKPOINT.json"
assert sha(packet_path.read_bytes()) == "ef083ebe95d43c670d7e2f8b15c5bdf3be0969a035abd5effb0e6d53d6efdcbf"
packet = json.loads(packet_path.read_bytes())
expected = {name: row["sha256"] for name, row in packet["source"].items()}
assert len(expected) == 8 and expected == {name: sha((W / name).read_bytes()) for name in expected}
static_path = E / "static-001/RECEIPT.json"
assert sha(static_path.read_bytes()) == "391253bf908c2530bcb56dbdbcc0fae4a12e028248368136ed245c3d04c65cd9"
assert [row["exit_code"] for row in json.loads(static_path.read_bytes())["checks"]] == [1, 1, 1]
stamp = datetime.datetime.now(datetime.timezone.utc).isoformat()
title = "| P6 automatic backoff quota and idle producer |"
status = (
    "Coherent8 WIPef083/source66f-cbf-069+budgetb24/test9f17-88a-1fec-92b preserved. "
    "ASTcompile8PASS; budget2staticPASS/remaining6 INITIAL Ruff+format+Mypy RED391253bf/sourceheld, allruntimeUNRUN. "
    "Next exact8 style/type corrections+genuineallowed fixture setup (ROLES_SET cannotsetMIN_GAP; explicitHUMANsettingfixture+realCYCLE_SETwake), thenfullstatic/inverse/literal/freeze/review/healthyfirst/gates. "
    "Nativehistory/source eligibility andunpaidfirstSIGNINvsmanualUNKNOWN boundary explicitlyscoped; no fabricatedfailure/reset/refund/default/accountrotation/newSTATUS. "
    "Originalruntime/history-v1/records/old25+39held; samepinEventnotification/currentSTATUS/release/native/full6OPEN."
)
assert not subprocess.check_output(["git", "diff", "--cached", "--name-only"], cwd=W).strip()
path = W / "docs/HANDOFF.md"
assert not subprocess.check_output(["git", "status", "--porcelain", "--", "docs/HANDOFF.md"], cwd=W).strip()
raw = path.read_bytes()
text = raw.decode("utf-8").replace("\r\n", "\n")
paragraphs = [p for p in text.split("\n\n") if not (p.startswith("ANSWER 2026-11-13") and "TO ROOT / CODEX-P5:" in p)]
text = "\n\n".join(paragraphs).replace("## Now (current entries only)\n",
    f"## Now (current entries only)\n\nANSWER {stamp} TO ROOT / CODEX-P5: SameTimers8owner/Codex01a1d35d-6f16/win-naji branchcodex/p6-canary-timers. {status} WIPnotfinalcandidate/IRgatepending; original388dbfirstlocal snapshotretained/syncLOCK_HELD.\n", 1)
lines = text.splitlines()
for i, line in enumerate(lines):
    if line.startswith(title):
        cells = line.split("|")
        cells[3] = " " + status + " "
        lines[i] = "|".join(cells)
text = ("\n".join(lines) + "\n").replace("## ملخص للمستخدم (Arabic summary for the user)\n",
    "## ملخص للمستخدم (Arabic summary for the user)\n\n- حُفظ مصدر محفزات المزوّدين واختباراته الثمانية كعمل جارٍ. الفحص الثابت الأول حدد تصحيحات تنسيق وأنواع وإعداد اختبار تُعالج قبل أي تشغيل؛ لا نتيجة تشغيل أو قبول للمرحلة بعد.\n", 1)
tmp = path.with_name(".HANDOFF.timer8-wip.tmp")
assert not tmp.exists()
tmp.write_text(text, encoding="utf-8", newline="\n")
assert path.read_bytes() == raw
os.replace(tmp, path)
assert expected == {name: sha((W / name).read_bytes()) for name in expected}
subprocess.run(["git", "add", "--", *expected, "docs/HANDOFF.md"], cwd=W, check=True)
subprocess.run(["git", "commit", "-m", "WIP: preserve automatic timer producer and initial static diagnostics"], cwd=W, check=True)
head = subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=W, text=True).strip()
subprocess.run(["git", "push", "origin", "codex/p6-canary-timers"], cwd=W, check=True)
(E / "checkpoint-002-eight-path-wip/PUBLISHED.json").write_text(json.dumps({
    "source_commit": head, "source": expected, "scope": "WIP_INITIAL_STATIC6_RED391253_RUNTIME_UNRUN"
}, indent=2) + "\n", encoding="utf-8", newline="\n")
assert not subprocess.check_output(["git", "diff", "--cached", "--name-only"], cwd=R).strip()
path = R / "docs/HANDOFF.md"
assert not subprocess.check_output(["git", "status", "--porcelain", "--", "docs/HANDOFF.md"], cwd=R).strip()
raw = path.read_bytes()
text = raw.decode("utf-8").replace("\r\n", "\n")
paragraphs = text.split("\n\n")
own = [p for p in paragraphs if p.startswith("ANSWER 2026-11-13") and "TO ROOT / CODEX-P5:" in p]
assert len(own) == 1
replacement = own[0].replace("Timers8 claimedf4f/04900 implementationACTIVE, coherent388db LOCALsnapshot/notyetpublished (originalsyncLOCK_HELD)",
    f"Timers8 coherentef083 ordinaryPUBLISHED{head}; budget2staticPASS/remaining6initialRuff-format-MypyRED391253/no runtime. Exact8style/type/genuineadminfixturesetuprepair thenfullstatic/inverse/literal/freeze/review/gatesNEXT")
assert replacement != own[0]
text = text.replace(own[0], replacement, 1)
lines = text.splitlines()
for i, line in enumerate(lines):
    if line.startswith(title):
        cells = line.split("|")
        cells[3] = " " + status + " Sourcehead" + head + ". "
        lines[i] = "|".join(cells)
text = "\n".join(lines) + "\n"
tmp = path.with_name(".HANDOFF.timer8-wip-main.tmp")
assert not tmp.exists()
tmp.write_text(text, encoding="utf-8", newline="\n")
assert path.read_bytes() == raw
os.replace(tmp, path)
subprocess.run(["git", "add", "--", "docs/HANDOFF.md"], cwd=R, check=True)
subprocess.run(["git", "commit", "-m", "Record automatic timer WIP and exact pre-runtime repair queue"], cwd=R, check=True)
subprocess.run(["git", "push", "origin", "main"], cwd=R, check=True)
print("TIMER8_WIP_PUBLISHED", head, flush=True)
