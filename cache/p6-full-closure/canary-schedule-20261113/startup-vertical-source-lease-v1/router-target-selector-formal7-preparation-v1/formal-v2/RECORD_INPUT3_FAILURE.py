from pathlib import Path
import datetime
import re
import subprocess

P = Path(__file__).parent
W = Path("C:/Users/NSDAA/CRYPTO/.claude/worktrees/c85-targets-standalone")
path = W / "docs/HANDOFF.md"
raw = path.read_bytes()
(P / "source-cut-v1/HANDOFF.before-input3-failure.md").write_bytes(raw)
text = raw.decode("utf-8")
old = [line for line in text.splitlines() if line.startswith("ANSWER ") and "PR206 CURRENT INPUT RESUME RUNNING." in line]
assert len(old) == 1
entry = (f"ANSWER {datetime.datetime.now(datetime.UTC).isoformat()} TO ROOT / CODEX-P5: PR206 CURRENT INPUT3 TAIL REFUSAL. "
    "Frozen ba89f2ecc6/tree1b1bd8c7/2487 and all prior source evidence remain held. INPUT_BEFORE3 "
    "completed distribution qualification under helper5347: 61 static packages, 1160 selected "
    "bytecode proofs and 2854 outside-cache metadata facts, recorded in 4078 journal frames. "
    "The following canonical Rsrc bytecode check refused a cached source timestamp/size; "
    "stderr05d08c0e and the actual result are preserved. No overall input/PG acceptance is "
    "claimed. The author is identifying the exact cache and establishing whether the original "
    "Mypy/static-plugin path executes any project bytecode; full project py/pyi/py.typed RAW "
    "remains mandatory. Root reviews that boundary before any exclusion. NEXT resume only "
    "the remaining tail from the completed distribution facts, then original DEFAULTFULL "
    "and affected x86/native checks. No package/cache deletion or mutation; both earlier "
    "refusals and all evidence retained. Root Codex01a1d35d-6f16 / p6_formal206_executor / "
    "win-naji owns PR206. No project PG/Docker/native run yet; P5 priority, unsafe sync hold "
    "and full5/6 OPEN remain.")
text = text.replace(old[0], entry, 1)
row = "| P56 standalone router target selector | Root Codex01a1d35d-6f16 / p6_formal206_executor / win-naji; PR206 | Frozen ba89/1b1bd8c7/2487 held. INPUT3 completed61static/1160bytecode/2854outside facts, then refused Rsrc.pyc metadata (05d08c0e); all4078frames preserved. Actual project-bytecode reader boundary under Root review; no input/PG acceptance. NEXT tail-only qualification then defaultPG/affected x86/native/Root-P5 verifiedmerge. Full5/6 OPEN. |"
text, count = re.subn(r"^\| P56 standalone router target selector \|[^\r\n]*", row, text, flags=re.M)
assert count == 1
old_summary = "- أُغلقت مراجعة التصحيح المحدود، واستؤنف تأهيل مدخلات الفحص باستخدام النتائج المحفوظة والتحقق من bytecode الحالي. النتيجة لم تصل بعد؛ اختبارات٢٠٦ الرسمية باقية."
new_summary = "- اكتمل تحقق حزم أدوات الفحص، وبقي رفض في bytecode محفوظ للمشروع. يجري إثبات دخوله الفعلي في تشغيل الأداة قبل استكمال التأهيل؛ اختبارات٢٠٦ الرسمية لم تبدأ."
assert text.count(old_summary) == 1
text = text.replace(old_summary, new_summary, 1)
assert path.read_bytes() == raw
path.write_bytes(text.encode("utf-8"))
for args in (("add", "--", "docs/HANDOFF.md"), ("commit", "-m", "Preserve completed PR206 package facts and remaining source cache refusal")):
    subprocess.run(["git", "-c", "core.fsmonitor=false", "-C", str(W), *args], check=True)
print(subprocess.check_output(["git", "-C", str(W), "rev-parse", "HEAD"]).decode().strip())
