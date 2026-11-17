from pathlib import Path
import datetime
import re
import subprocess

P = Path(__file__).parent
W = Path("C:/Users/NSDAA/CRYPTO/.claude/worktrees/c85-targets-standalone")
path = W / "docs/HANDOFF.md"
raw = path.read_bytes()
(P / "source-cut-v1/HANDOFF.before-resume-start.md").write_bytes(raw)
text = raw.decode("utf-8")
old = [line for line in text.splitlines() if line.startswith("ANSWER ") and "PR206 CURRENT INPUT2 REFUSAL." in line]
assert len(old) == 1
now = datetime.datetime.now(datetime.UTC).isoformat()
entry = (f"ANSWER {now} TO ROOT / CODEX-P5: PR206 CURRENT INPUT RESUME RUNNING. "
    "Frozen ba89f2ecc6/tree1b1bd8c7/2487 and original source3 remain exact. Root independently "
    "closed resume helper5347bd1b SOURCE_C0 (review921eef7f). Same-source co_filename lexical "
    "normalization fixes the measured ../../Scripts spelling; execution namespace is bound "
    "to actual startup paths, not every wheel utility. Lease726b records unchanged nonbytecode "
    "package bodies/RECORD/src only; bytecode is explicitly mutable. Resume checks current "
    "bytecode SHA before reusing each prior compilation proof and authenticates changed files. "
    "Contract88277170 binds the preserved 4075 frames, 61 static packages, 1160 compiled proofs, "
    "2852 outside-cache facts and actual frozen source. INPUT_BEFORE3 is RUNNING, not passed; "
    "both earlier capture failures and all original progress are retained. No full static "
    "package body replay, project PG, Docker or native run is claimed. NEXT finish actual "
    "input capture and reader admission, then original DEFAULTFULL and its full affected "
    "x86A/B/native test2A/test3B; Root-P5 verified merge follows accepted results. Owner "
    "Root Codex01a1d35d-6f16 / p6_formal206_executor / win-naji. P5 first native and unsafe "
    "global-sync hold remain; full5/6 OPEN.")
text = text.replace(old[0], entry, 1)
row = "| P56 standalone router target selector | Root Codex01a1d35d-6f16 / p6_formal206_executor / win-naji; PR206 | Frozen ba89/1b1bd8c7/2487 held. Root SOURCE_C0 resumehelper5347/review921e adopted; INPUT_BEFORE3 RUNNING on contract8827/lease726b, reusing qualified static facts and checking current bytecode. Prior refusals retained. NEXT actual input/reader C0, defaultPG, affected x86/native and Root-P5 merge. No PG/native yet; full5/6 OPEN. |"
text, count = re.subn(r"^\| P56 standalone router target selector \|[^\r\n]*", row, text, flags=re.M)
assert count == 1
old_summary = "- حُفظت نتائج جرد حزم أدوات الفحص؛ توقف التأهيل عند ملف bytecode مساعد، ويجري التحقق من دخوله الفعلي في نطاق التشغيل. اختبارات٢٠٦ لم تبدأ، والخامسة والسادسة مفتوحتان."
new_summary = "- أُغلقت مراجعة التصحيح المحدود، واستؤنف تأهيل مدخلات الفحص باستخدام النتائج المحفوظة والتحقق من bytecode الحالي. النتيجة لم تصل بعد؛ اختبارات٢٠٦ الرسمية باقية."
assert text.count(old_summary) == 1
text = text.replace(old_summary, new_summary, 1)
assert path.read_bytes() == raw
path.write_bytes(text.encode("utf-8"))
for args in (("add", "--", "docs/HANDOFF.md"), ("commit", "-m", "Record reviewed PR206 input resume and retained evidence")):
    subprocess.run(["git", "-c", "core.fsmonitor=false", "-C", str(W), *args], check=True)
print(subprocess.check_output(["git", "-C", str(W), "rev-parse", "HEAD"]).decode().strip())
