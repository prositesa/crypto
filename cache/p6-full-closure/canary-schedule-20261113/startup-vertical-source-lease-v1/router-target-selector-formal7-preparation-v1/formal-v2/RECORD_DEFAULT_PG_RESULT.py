from pathlib import Path
import datetime
import re
import subprocess

P = Path(__file__).parent
W = Path("C:/Users/NSDAA/CRYPTO/.claude/worktrees/c85-targets-standalone")
path = W / "docs/HANDOFF.md"
raw = path.read_bytes()
(P / "source-cut-v1/HANDOFF.before-default-pg-result.md").write_bytes(raw)
text = raw.decode("utf-8")
old = [line for line in text.splitlines() if line.startswith("ANSWER ") and "PR206 CURRENT DEFAULT PG DISPATCH." in line]
assert len(old) == 1
entry = (f"ANSWER {datetime.datetime.now(datetime.UTC).isoformat()} TO ROOT / CODEX-P5: PR206 CURRENT DEFAULT PG TERMINAL. "
    "Original42 DEFAULTFULL on frozenba89f2ecc6/tree1b1bd8c7/2487 completed exit0 with "
    "PREGATE GREEN, no primary/finalization errors, and complete source/index/HEAD before-after "
    "equality; raw result eec5a181 and unchanged original tool/driver pins are saved under "
    "formal-v2/source-cut-v1. Actual emitted affected scope is seven paths: architecture, "
    "SI5 system, linux_gate, router, serial, SI9 root-control and root-namespace tests. "
    "Full AFTER input capture is running; final PG input qualification still awaits that "
    "join and is not yet an accepted component or phase. All prior input refusals stay "
    "preserved. NEXT close after-input equality, run actual fullaffected x86 A/B and native "
    "test2 A/test3 B under Root-P5 queue, then integrated review and verified ordinary merge. "
    "No intermediate whole gate or diagnostic union credit; source3/review713731c2 unchanged. "
    "RootCodex01a1d35d-6f16/p6_formal206_executor/win-naji owns the branch. P5 firstnative, "
    "current origin c187 and unsafe global-sync hold remain; full5/6 OPEN.")
text = text.replace(old[0], entry, 1)
row = "| P56 standalone router target selector | Root Codex01a1d35d-6f16 / p6_formal206_executor / win-naji; PR206 | Original42 DEFAULTFULL terminalGREEN onba89/1b1bd8c7/2487, result eec5a181/sourcebefore-after exact; AFTERinput capture stillRUNNING. Actualaffected7 emitted; x86A/B/native test2A/test3B UNRUN. NEXT closeinputjoin, requiredlegs, integratedreview/Root-P5 verifiedmerge. Priorrefusals retained; full5/6 OPEN. |"
text, count = re.subn(r"^\| P56 standalone router target selector \|[^\r\n]*", row, text, flags=re.M)
assert count == 1
old_summary = "- نجح تأهيل مدخلات فحص٢٠٦ مع حفظ كل النتائج السابقة. بدأ تجهيز الفحص الفعلي على النسخة المثبتة؛ نتيجته واختبارات Linux والراوتر ما زالت باقية."
new_summary = "- نجح الفحص الافتراضي لنسخة٢٠٦ وثبتت ملفاتها قبل التشغيل وبعده. يجري استكمال التحقق البعدي من مدخلاته؛ اختبارات Linux والراوتر والدمج ما زالت باقية."
assert text.count(old_summary) == 1
text = text.replace(old_summary, new_summary, 1)
assert path.read_bytes() == raw
path.write_bytes(text.encode("utf-8"))
for args in (("add", "--", "docs/HANDOFF.md"), ("commit", "-m", "Record PR206 actual default pre-gate result and pending after-input join")):
    subprocess.run(["git", "-c", "core.fsmonitor=false", "-C", str(W), *args], check=True)
print(subprocess.check_output(["git", "-C", str(W), "rev-parse", "HEAD"]).decode().strip())
