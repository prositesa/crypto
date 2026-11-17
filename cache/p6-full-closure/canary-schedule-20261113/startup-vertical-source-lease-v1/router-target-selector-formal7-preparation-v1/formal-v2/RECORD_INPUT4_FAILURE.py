from pathlib import Path
import datetime
import re
import subprocess

P = Path(__file__).parent
W = Path("C:/Users/NSDAA/CRYPTO/.claude/worktrees/c85-targets-standalone")
path = W / "docs/HANDOFF.md"
raw = path.read_bytes()
(P / "source-cut-v1/HANDOFF.before-input4-failure.md").write_bytes(raw)
text = raw.decode("utf-8")
old = [line for line in text.splitlines() if line.startswith("ANSWER ") and "PR206 CURRENT TAIL CAPTURE RUNNING." in line]
assert len(old) == 1
entry = (f"ANSWER {datetime.datetime.now(datetime.UTC).isoformat()} TO ROOT / CODEX-P5: PR206 CURRENT TAGGED ORPHAN REFUSAL. "
    "Frozenba89/1b1bd8c7/2487 and completed distribution facts remain held. Actual INPUT_BEFORE4 "
    "stopped at tagged Rsrc cache src/trader/admin/vault/__pycache__/windows.cpython-314.pyc. "
    "Its old windows.py source is genuinely absent from current metadata and the saved full "
    "source census; only the cache header was read. The complete tail-source checkpoint "
    "e129380a and original stderrd5d782fc/result are preserved; no product defect or input "
    "acceptance is claimed. The author is proving the original CPython FileFinder rule for "
    "a tagged cache without source, retaining strict legacy .pyc handling, before Root review. "
    "No cache is deleted or modified. NEXT finish this exact remaining reader classification "
    "from saved distribution/source facts, then original DEFAULTFULL and affected native/x86 "
    "checks. All previous refusals retained; no project PG/Docker/native test has run. Owner "
    "RootCodex01a1d35d-6f16/p6_formal206_executor/win-naji; P5 priority/global-sync hold remain; "
    "full5/6 OPEN.")
text = text.replace(old[0], entry, 1)
row = "| P56 standalone router target selector | Root Codex01a1d35d-6f16 / p6_formal206_executor / win-naji; PR206 | Frozenba89/1b1bd8c7/2487. Tail4 refused tagged cache for removed Windows vault source; onlyheaderread, originalresult/d5d782fc+completecheckpoint e129380a saved. CPythonFileFinder proof underreview; no cache/product changes. NEXT remainingtailclassification then defaultPG/affectedlegs andRoot-P5 merge. No projectPG/nativeyet; full5/6 OPEN. |"
text, count = re.subn(r"^\| P56 standalone router target selector \|[^\r\n]*", row, text, flags=re.M)
assert count == 1
old_summary = "- أُغلقت مراجعة التصحيح المحدود واستؤنفت آخر خطوة لتأهيل مدخلات الفحص، مع إعادة استخدام نتائج الحزم المحفوظة. النتيجة لم تصل بعد، واختبارات٢٠٦ الرسمية هي التالية."
new_summary = "- توقف تأهيل الفحص عند cache قديم لمصدر Windows محذوف؛ لم يُقرأ محتواه. يجري توثيق قاعدة Python الخاصة به مع حفظ النتائج، قبل تشغيل اختبارات٢٠٦ الرسمية."
assert text.count(old_summary) == 1
text = text.replace(old_summary, new_summary, 1)
assert path.read_bytes() == raw
path.write_bytes(text.encode("utf-8"))
for args in (("add", "--", "docs/HANDOFF.md"), ("commit", "-m", "Preserve PR206 tagged orphan cache refusal without reading its payload")):
    subprocess.run(["git", "-c", "core.fsmonitor=false", "-C", str(W), *args], check=True)
print(subprocess.check_output(["git", "-C", str(W), "rev-parse", "HEAD"]).decode().strip())
