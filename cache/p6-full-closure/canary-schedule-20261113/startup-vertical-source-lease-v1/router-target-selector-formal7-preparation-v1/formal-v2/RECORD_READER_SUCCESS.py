from pathlib import Path
import datetime
import re
import subprocess

P = Path(__file__).parent
W = Path("C:/Users/NSDAA/CRYPTO/.claude/worktrees/c85-targets-standalone")
path = W / "docs/HANDOFF.md"
raw = path.read_bytes()
(P / "source-cut-v1/HANDOFF.before-reader-success.md").write_bytes(raw)
text = raw.decode("utf-8")
old = [line for line in text.splitlines() if line.startswith("ANSWER ") and "PR206 CURRENT TAGGED ORPHAN REFUSAL." in line]
assert len(old) == 1
entry = (f"ANSWER {datetime.datetime.now(datetime.UTC).isoformat()} TO ROOT / CODEX-P5: PR206 CURRENT DEFAULT PG DISPATCH. "
    "Actual INPUT_BEFORE5 completed exit0 on frozenba89f2ecc6/tree1b1bd8c7/2487; output928b0f71, "
    "helper6f377657 and driver914464f1 held. Root source reviewd1fd7111 closes the narrow "
    "tagged-orphan rule; full reader admission134d2eb6 now joins actual physical source, "
    "12-tree metadata, fixed tools and delegated inputs under truthful lease726b. All four "
    "prior refusals and complete package facts remain preserved, not relabelled. Reviewed "
    "dispatcher0b869820 is running its immediate source capture before original42 DEFAULTFULL, "
    "with GIT_OPTIONAL_LOCKS=0 and only frozen-worktree argument; no project PG terminal yet. "
    "Release22ce00ed binds sourceba89/currentbasec187. NEXT verify actual original42 process "
    "and terminal, preserve after-source/input evidence, then run every emitted affected "
    "path on x86A/B and native test2A/test3B under Root-P5 queue. Source3/review713731c2 "
    "unchanged; no intermediate whole113k gate, no P5 first-slot displacement, no unsafe "
    "global sync. OwnerRootCodex01a1d35d-6f16/p6_formal206_executor/win-naji. Full5/6 OPEN.")
text = text.replace(old[0], entry, 1)
row = "| P56 standalone router target selector | Root Codex01a1d35d-6f16 / p6_formal206_executor / win-naji; PR206 | Frozenba89/1b1bd8c7/2487; actualinput928b0f71 exit0, fullreaderC0 134d2eb6. Original42 DEFAULTFULL dispatcher0b8698 started with release22ce00ed; immediateRAW capture precedes actualPG. No terminal yet; priorrefusals preserved. NEXT fullaffected x86A/B/native test2A/test3B, integratedreview/Root-P5 verifiedmerge. Full5/6 OPEN. |"
text, count = re.subn(r"^\| P56 standalone router target selector \|[^\r\n]*", row, text, flags=re.M)
assert count == 1
old_summary = "- توقف تأهيل الفحص عند cache قديم لمصدر Windows محذوف؛ لم يُقرأ محتواه. يجري توثيق قاعدة Python الخاصة به مع حفظ النتائج، قبل تشغيل اختبارات٢٠٦ الرسمية."
new_summary = "- نجح تأهيل مدخلات فحص٢٠٦ مع حفظ كل النتائج السابقة. بدأ تجهيز الفحص الفعلي على النسخة المثبتة؛ نتيجته واختبارات Linux والراوتر ما زالت باقية."
assert text.count(old_summary) == 1
text = text.replace(old_summary, new_summary, 1)
assert path.read_bytes() == raw
path.write_bytes(text.encode("utf-8"))
for args in (("add", "--", "docs/HANDOFF.md"), ("commit", "-m", "Record qualified PR206 reader inputs and default pre-gate dispatch")):
    subprocess.run(["git", "-c", "core.fsmonitor=false", "-C", str(W), *args], check=True)
print(subprocess.check_output(["git", "-C", str(W), "rev-parse", "HEAD"]).decode().strip())
