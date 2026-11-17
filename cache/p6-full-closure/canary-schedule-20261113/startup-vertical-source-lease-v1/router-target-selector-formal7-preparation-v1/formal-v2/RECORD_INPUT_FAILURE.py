from pathlib import Path
import datetime
import re
import subprocess

P = Path(__file__).parent
W = Path("C:/Users/NSDAA/CRYPTO/.claude/worktrees/c85-targets-standalone")
path = W / "docs/HANDOFF.md"
raw = path.read_bytes()
(P / "source-cut-v1/HANDOFF.before-input-failure.md").write_bytes(raw)
text = raw.decode("utf-8")
rows = [line for line in text.splitlines() if line.startswith("ANSWER ") and "PR206 CURRENT READER QUALIFICATION." in line]
assert len(rows) == 1
now = datetime.datetime.now(datetime.UTC).isoformat()
entry = (
    f"ANSWER {now} TO ROOT / CODEX-P5: PR206 CURRENT INPUT-CAPTURE REFUSAL. "
    "Root Codex 01a1d35d-6f16 / p6_formal206_executor / win-naji. Frozen source remains "
    "ba89f2ecc668a007fc9ac7c1502e3b19c045b7e3/tree1b1bd8c7/2487, base/origin c1870cc3; "
    "all-RAW before and actual 12-tree metadata proof1a547f86 remain qualified. The first "
    "finite Windows delegate capture on helper1ea4266d failed exit1 before any project PG: "
    "authenticate_pyc could not associate a bytecode file with an authenticated source. "
    "The exact operation/result/command/helper pin and original stderr402276ce are retained "
    "in formal-v2/source-cut-v1/INPUT_BEFORE_RESULT.json and INPUT_BEFORE.stderr; no partial "
    "capture is credited as complete. Its owner is identifying the exact technical venv "
    "file through metadata and RECORD names before proposing a correction; no bytecode "
    "deletion, reinstallation or guard waiver. NEXT qualify the actual file/reader relation, "
    "review the bounded correction and resume only the incomplete input proof, then original "
    "DEFAULTFULL and required affected x86/native legs. Project PG, Docker and native jobs "
    "remain UNRUN on this cut. Original source3/review713731c2, historical diagnostic9, "
    "P5 first native priority and unsafe global-sync hold are unchanged. Full5/6 OPEN."
)
text = text.replace(rows[0], entry, 1)
row = (
    "| P56 standalone router target selector | Root Codex 01a1d35d-6f16 / p6_formal206_executor "
    "/ win-naji; PR206 | Frozen ba89/tree1b1bd8c7/2487 and 12-tree metadata1a547 PASS. "
    "First delegate input capture REFUSED exit1: bytecode/source association; original "
    "stderr402276ce/result retained. Exact-path metadata diagnosis active, no cache deletion "
    "or PG yet. NEXT close actual input proof then defaultPG/affected x86A/B/native test2A "
    "test3B and Root-P5 verified merge. Source3/review713 unchanged; full5/6 OPEN. |"
)
text, count = re.subn(r"^\| P56 standalone router target selector \|[^\r\n]*", row, text, flags=re.M)
assert count == 1
old_summary = "- ثُبتت نسخة٢٠٦ وفُحصت ملفاتها وتاريخها بنجاح. بقي تأهيل مدخلات أدوات الفحص قبل تشغيل الاختبارات الرسمية؛ الخامسة والسادسة ما زالتا مفتوحتين."
new_summary = "- ثُبتت نسخة٢٠٦ وفُحص تاريخها؛ رفض تأهيل أدوات الفحص ملفًا مؤقتًا غير مرتبط بمصدر موثّق. حُفظ الرفض ويجري تحديد سببه قبل الاختبارات؛ الخامسة والسادسة مفتوحتان."
assert text.count(old_summary) == 1
text = text.replace(old_summary, new_summary, 1)
assert path.read_bytes() == raw
path.write_bytes(text.encode("utf-8"))
for args in (("add", "--", "docs/HANDOFF.md"), ("commit", "-m", "Preserve PR206 delegate input refusal before project checks")):
    subprocess.run(["git", "-c", "core.fsmonitor=false", "-C", str(W), *args], check=True)
print(subprocess.check_output(["git", "-C", str(W), "rev-parse", "HEAD"]).decode().strip())
