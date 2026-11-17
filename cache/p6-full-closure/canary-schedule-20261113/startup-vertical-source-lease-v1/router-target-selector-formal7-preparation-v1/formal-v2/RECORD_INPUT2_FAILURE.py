from pathlib import Path
import datetime
import re
import subprocess

P = Path(__file__).parent
W = Path("C:/Users/NSDAA/CRYPTO/.claude/worktrees/c85-targets-standalone")
path = W / "docs/HANDOFF.md"
raw = path.read_bytes()
(P / "source-cut-v1/HANDOFF.before-input2-failure.md").write_bytes(raw)
text = raw.decode("utf-8")
old = [line for line in text.splitlines() if line.startswith("ANSWER ") and "PR206 CURRENT INPUT REPAIR." in line]
assert len(old) == 1
now = datetime.datetime.now(datetime.UTC).isoformat()
entry = (f"ANSWER {now} TO ROOT / CODEX-P5: PR206 CURRENT INPUT2 REFUSAL. "
    "Frozen ba89f2ecc6/tree1b1bd8c7/2487, all-RAW source and 12-tree metadata proof remain held. "
    "Second finite capture on reviewed helperdb9c85b3 stopped before PG at auxiliary "
    "Scripts/__pycache__/pywin32_postinstall.cpython-314.pyc: its embedded source filename "
    "did not satisfy the verifier. Original stderrc1d69126, INPUT_BEFORE2_RESULT and 4075 "
    "package-progress frames are preserved, including completed static package and bytecode "
    "candidate facts; none is called full input acceptance. The author is checking whether "
    "the wheel's auxiliary Scripts directory is an actual execution reader for the original "
    "python -m mypy/Ruff invocation, before a bounded correction or continuation. No package, "
    "cache or product source is changed; first capture failure remains preserved. NEXT "
    "qualify the exact remaining namespace/reader and resume the unfinished input proof "
    "without losing prior facts, then original DEFAULTFULL and required x86/native legs. "
    "All project PG/Docker/native runs remain UNRUN. Owner Root Codex01a1d35d-6f16 / "
    "p6_formal206_executor / win-naji; P5 first native and unsafe-global-sync hold unchanged. "
    "Full5/6 remain open.")
text = text.replace(old[0], entry, 1)
row = "| P56 standalone router target selector | Root Codex01a1d35d-6f16 / p6_formal206_executor / win-naji; PR206 | Frozen ba89/1b1bd8c7/2487 held. INPUT2 refused auxiliary pywin32_postinstall bytecode filename; original c1d69126 +4075progressframes saved, first refusal retained. Exact execution-namespace diagnosis active; no package/cache changes or PG. NEXT resume remaining input proof, then defaultPG/affected x86A/B/native test2A/test3B and Root-P5 verifiedmerge. Full5/6 OPEN. |"
text, count = re.subn(r"^\| P56 standalone router target selector \|[^\r\n]*", row, text, flags=re.M)
assert count == 1
before_summary = "- أُصلح جرد ملفات أدوات الفحص بعد تحديد سبب الرفض ومراجعته. المحاولة الجديدة لتأهيل المدخلات هي التالية، قبل اختبارات٢٠٦؛ الخامسة والسادسة مفتوحتان."
after_summary = "- حُفظت نتائج جرد حزم أدوات الفحص؛ توقف التأهيل عند ملف bytecode مساعد، ويجري التحقق من دخوله الفعلي في نطاق التشغيل. اختبارات٢٠٦ لم تبدأ، والخامسة والسادسة مفتوحتان."
assert text.count(before_summary) == 1
text = text.replace(before_summary, after_summary, 1)
assert path.read_bytes() == raw
path.write_bytes(text.encode("utf-8"))
for args in (("add", "--", "docs/HANDOFF.md"), ("commit", "-m", "Preserve PR206 auxiliary bytecode capture refusal and progress")):
    subprocess.run(["git", "-c", "core.fsmonitor=false", "-C", str(W), *args], check=True)
print(subprocess.check_output(["git", "-C", str(W), "rev-parse", "HEAD"]).decode().strip())
