from pathlib import Path
import datetime
import re
import subprocess

P = Path(__file__).parent
W = Path("C:/Users/NSDAA/CRYPTO/.claude/worktrees/c85-targets-standalone")
path = W / "docs/HANDOFF.md"
raw = path.read_bytes()
(P / "source-cut-v1/HANDOFF.before-input-repair.md").write_bytes(raw)
text = raw.decode("utf-8")
old = [line for line in text.splitlines() if line.startswith("ANSWER ") and "PR206 CURRENT INPUT-CAPTURE REFUSAL." in line]
assert len(old) == 1
now = datetime.datetime.now(datetime.UTC).isoformat()
entry = (
    f"ANSWER {now} TO ROOT / CODEX-P5: PR206 CURRENT INPUT REPAIR. "
    "Frozen ba89f2ecc6/tree1b1bd8c7/2487 and actual metadata1a547f86 remain held. "
    "The first input capture refusal is preserved, not a product RED. Metadata diagnosis "
    "ee28fe89 identified six Hypothesis/pytest-owned cache entries with existing sources; "
    "the helper had swept a shared top-level cache beyond its fixed runtime namespaces. "
    "The bounded correction db9c85b3 is independently CLOSED_C0_SOURCE_ONLY with 10 inert "
    "controls: installed static/type inputs stay verified, executed bytecode remains "
    "authenticated, and outside cache ownership is recorded without reading or claiming "
    "its absence. Per-package progress is preserved on later capture failure. The original "
    "1ea source and failed operation remain unchanged. NEXT perform INPUT_BEFORE2 on the "
    "same frozen source, then actual reader admission and original DEFAULTFULL; no current "
    "PG/Docker/native test has started. Root Codex01a1d35d-6f16/p6_formal206_executor/win-naji "
    "retains PR206; source3/review713731c2, P5 first native and no unsafe global sync remain. "
    "Full5/6 remain open."
)
text = text.replace(old[0], entry, 1)
row = "| P56 standalone router target selector | Root Codex01a1d35d-6f16 / p6_formal206_executor / win-naji; PR206 | Frozen ba89/1b1bd8c7/2487 held. First input refusal preserved; exact shared-cache ownership defect corrected in helperdb9c85b3, independent sourceC0+10inertPASS. Actual new capture/defaultPG/affected x86A/B/native test2A/test3B still UNRUN. NEXT input capture on same source then required checks/Root-P5 verifiedmerge; full5/6 OPEN. |"
text, count = re.subn(r"^\| P56 standalone router target selector \|[^\r\n]*", row, text, flags=re.M)
assert count == 1
before_summary = "- ثُبتت نسخة٢٠٦ وفُحص تاريخها؛ رفض تأهيل أدوات الفحص ملفًا مؤقتًا غير مرتبط بمصدر موثّق. حُفظ الرفض ويجري تحديد سببه قبل الاختبارات؛ الخامسة والسادسة مفتوحتان."
after_summary = "- أُصلح جرد ملفات أدوات الفحص بعد تحديد سبب الرفض ومراجعته. المحاولة الجديدة لتأهيل المدخلات هي التالية، قبل اختبارات٢٠٦؛ الخامسة والسادسة مفتوحتان."
assert text.count(before_summary) == 1
text = text.replace(before_summary, after_summary, 1)
assert path.read_bytes() == raw
path.write_bytes(text.encode("utf-8"))
for args in (("add", "--", "docs/HANDOFF.md"), ("commit", "-m", "Record reviewed PR206 delegate cache ownership repair")):
    subprocess.run(["git", "-c", "core.fsmonitor=false", "-C", str(W), *args], check=True)
print(subprocess.check_output(["git", "-C", str(W), "rev-parse", "HEAD"]).decode().strip())
