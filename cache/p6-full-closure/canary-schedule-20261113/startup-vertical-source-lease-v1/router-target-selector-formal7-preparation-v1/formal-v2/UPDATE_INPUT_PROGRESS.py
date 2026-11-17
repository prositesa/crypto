from pathlib import Path
import datetime
import re
import subprocess

R = Path("C:/Users/NSDAA/CRYPTO")
P = Path(__file__).parent
W = R / ".claude/worktrees/c85-targets-standalone"
path = W / "docs/HANDOFF.md"
before = path.read_bytes()
(P / "source-cut-v1/HANDOFF.before-reader-progress.md").write_bytes(before)
text = before.decode("utf-8")
entries = [line for line in text.splitlines() if line.startswith("ANSWER ") and "PR206 CURRENT SOURCE CUT CLAIM BEFORE FORMAL CHECKS." in line]
assert len(entries) == 1
now = datetime.datetime.now(datetime.UTC).isoformat()
entry = (
    f"ANSWER {now} TO ROOT / CODEX-P5: PR206 CURRENT READER QUALIFICATION. "
    "Root Codex 01a1d35d-6f16 / p6_formal206_executor / win-naji. The claimed and pushed "
    "frozen source is ba89f2ecc668a007fc9ac7c1502e3b19c045b7e3, tree "
    "1b1bd8c7d6273422a23c63e1a1e6bb80610c7823, 2487 files, actual base/origin c1870cc3. "
    "All 2487 physical files, index and HEAD were captured before use; ignored tool caches "
    "were absent and the two frozen locks derive the actual warm key de24. Actual metadata "
    "reader subcheck 1a547f86 screened 12 current/base/range/parent trees, matched original "
    "default Git history and four-path scope, and held terminal refs/index. Effective Git "
    "attributes are text-auto/eol-LF only, with no external diff environment or technical "
    "override. These are partial reader facts, not a PG result. The finite Windows "
    "Ruff/Mypy package/cache/config/canonical-src qualification is still under repair and "
    "independent review; no actual PG, Docker or native test has run on this cut. "
    "Original source3/review713731c2 and historical diagnostic9 remain unchanged. The "
    "formal driver has independent source C0 0b6b090c and 31 inert controls96217995; "
    "no runtime acceptance is inferred. NEXT close the remaining actual delegated-input "
    "proof, run original DEFAULTFULL on this same frozen cut, then its entire affected "
    "x86 A/B and native test2 A/test3 B before Root-P5's verified merge. P5 test priority "
    "and the unsafe-global-sync hold remain. Full5/6 remain open."
)
text = text.replace(entries[0], entry, 1)
row = (
    "| P56 standalone router target selector | Root Codex 01a1d35d-6f16 / p6_formal206_executor "
    "/ win-naji; PR206 | Frozen ba89f2ec/tree1b1bd8c7/2487; source3/review713731c2 exact. "
    "Actual all-RAW before capture and 12-tree metadata subcheck1a547f86 PASS; delegated "
    "Windows tool/cache/config/source proof remains OPEN. Driver sourceC0/31inertPASS "
    "only; current defaultPG/affected x86 A/B/native test2 A/test3 B UNRUN. Historical "
    "diagnostic9 retained. NEXT finish actual reader proof then required checks and "
    "Root-P5 verified merge; P5 first native, full5/6 OPEN. |"
)
text, count = re.subn(r"^\| P56 standalone router target selector \|[^\r\n]*", row, text, flags=re.M)
assert count == 1
summary = "- رُبط فرع٢٠٦ بأحدث نسخة للمشروع وثُبت نطاق فحصه، مع حفظ التعارض ومراجعة تجهيز التشغيل. فحص المدخلات ثم الاختبارات الرسمية هما التاليان؛ الخامسة والسادسة مفتوحتان."
replacement = "- ثُبتت نسخة٢٠٦ وفُحصت ملفاتها وتاريخها بنجاح. بقي تأهيل مدخلات أدوات الفحص قبل تشغيل الاختبارات الرسمية؛ الخامسة والسادسة ما زالتا مفتوحتين."
assert text.count(summary) == 1
text = text.replace(summary, replacement, 1)
assert path.read_bytes() == before
path.write_bytes(text.encode("utf-8"))
for args in (("add", "--", "docs/HANDOFF.md"), ("commit", "-m", "Record PR206 source capture and metadata reader proof")):
    subprocess.run(["git", "-c", "core.fsmonitor=false", "-C", str(W), *args], check=True)
print(subprocess.check_output(["git", "-C", str(W), "rev-parse", "HEAD"]).decode().strip())
