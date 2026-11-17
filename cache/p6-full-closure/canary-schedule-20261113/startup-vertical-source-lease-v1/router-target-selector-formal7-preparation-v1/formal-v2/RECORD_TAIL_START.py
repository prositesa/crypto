from pathlib import Path
import datetime
import re
import subprocess

P = Path(__file__).parent
W = Path("C:/Users/NSDAA/CRYPTO/.claude/worktrees/c85-targets-standalone")
path = W / "docs/HANDOFF.md"
raw = path.read_bytes()
(P / "source-cut-v1/HANDOFF.before-tail-start.md").write_bytes(raw)
text = raw.decode("utf-8")
old = [line for line in text.splitlines() if line.startswith("ANSWER ") and "PR206 CURRENT INPUT3 TAIL REFUSAL." in line]
assert len(old) == 1
entry = (f"ANSWER {datetime.datetime.now(datetime.UTC).isoformat()} TO ROOT / CODEX-P5: PR206 CURRENT TAIL CAPTURE RUNNING. "
    "Frozen ba89f2ecc6/tree1b1bd8c7/2487 and all original source3 remain held. Root combined "
    "SOURCE_C0 a90eb70f closed helperce91ab8f and taildriverb223deaf: only tagged flags0 "
    "stale timestamp/size caches are classified inactive through pinned CPythonSourceLoader; "
    "valid/hash/legacy authentication stays strict. Tailcontractb80abb9c binds complete "
    "4078-frame journalec1b658e/candidate219e747d and truthful nonbytecodelease726b. "
    "INPUT_BEFORE4 is RUNNING, reusing61static package facts, checking currentSHA of1160 "
    "cached proofs and authenticating changes; no blanket immutable-cache assertion or "
    "package replay. All three earlier input refusals remain preserved. NEXT actual tail "
    "completion and full reader admission, then original DEFAULTFULL42 and entire affected "
    "x86/native legs. No project PG/Docker/native execution yet. Owner RootCodex01a1d35d-6f16 "
    "/ p6_formal206_executor / win-naji; P5 firstnative and unsafe global-sync hold remain. Full5/6 OPEN.")
text = text.replace(old[0], entry, 1)
row = "| P56 standalone router target selector | Root Codex01a1d35d-6f16 / p6_formal206_executor / win-naji; PR206 | Frozenba89/1b1bd8c7/2487 held. Combined SOURCE_C0 a90e: helperce91/tailb223; INPUT_BEFORE4 RUNNING undercontractb80a, preserving61static/1160cache/2854outside facts and all prior refusals. NEXT actualreader/defaultPG/affected x86A/B/native test2A/test3B then Root-P5 merge. No projectPG/nativeyet; full5/6 OPEN. |"
text, count = re.subn(r"^\| P56 standalone router target selector \|[^\r\n]*", row, text, flags=re.M)
assert count == 1
old_summary = "- اكتمل تحقق حزم أدوات الفحص، وبقي رفض في bytecode محفوظ للمشروع. يجري إثبات دخوله الفعلي في تشغيل الأداة قبل استكمال التأهيل؛ اختبارات٢٠٦ الرسمية لم تبدأ."
new_summary = "- أُغلقت مراجعة التصحيح المحدود واستؤنفت آخر خطوة لتأهيل مدخلات الفحص، مع إعادة استخدام نتائج الحزم المحفوظة. النتيجة لم تصل بعد، واختبارات٢٠٦ الرسمية هي التالية."
assert text.count(old_summary) == 1
text = text.replace(old_summary, new_summary, 1)
assert path.read_bytes() == raw
path.write_bytes(text.encode("utf-8"))
for args in (("add", "--", "docs/HANDOFF.md"), ("commit", "-m", "Record reviewed PR206 tail qualification start")):
    subprocess.run(["git", "-c", "core.fsmonitor=false", "-C", str(W), *args], check=True)
print(subprocess.check_output(["git", "-C", str(W), "rev-parse", "HEAD"]).decode().strip())
