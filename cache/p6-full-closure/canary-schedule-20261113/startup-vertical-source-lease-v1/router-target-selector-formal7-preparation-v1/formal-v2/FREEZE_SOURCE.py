from pathlib import Path
import ast
import datetime
import hashlib
import json
import os
import re
import subprocess

R = Path("C:/Users/NSDAA/CRYPTO")
P = Path(__file__).parent
D = P / "source-cut-v1"
W = R / ".claude/worktrees/c85-targets-standalone"
SOURCE = "a13bfc5ed28d5029afb7343af3f76a6c9c3eb0f9"
MAIN = "c1870cc3b6a8b1e290a5520550bd27fa74c1ea03"
def git(*args):
    return subprocess.check_output(["git", "-c", "core.fsmonitor=false", "-C", str(W), *args],
                                   env={**os.environ, "GIT_OPTIONAL_LOCKS": "0"})
assert git("rev-parse", "HEAD").decode().strip() == SOURCE
assert git("rev-parse", "origin/main").decode().strip() == MAIN
D.mkdir(exist_ok=False)
old = (W / "docs/HANDOFF.md").read_bytes()
(D / "HANDOFF.before.md").write_bytes(old)
text = old.decode("utf-8")
entries = [line for line in text.splitlines() if line.startswith("ANSWER ") and "PR206 CURRENT FORMAL INTEGRATION." in line]
assert len(entries) == 1
now = datetime.datetime.now(datetime.UTC).isoformat()
entry = (
    f"ANSWER {now} TO ROOT / CODEX-P5: PR206 CURRENT SOURCE CUT CLAIM BEFORE FORMAL CHECKS. "
    "Root Codex 01a1d35d-6f16 / p6_formal206_executor / win-naji. Ordinary integration source "
    "a13bfc5ed28d5029afb7343af3f76a6c9c3eb0f9, tree c594b20c3c599c1d0554a914c7877345d5cce732, "
    "2487 entries, joins current main c1870cc3 and verified PR203 ca17c2cd. This claim-only "
    "commit changes HANDOFF alone; its exact final HEAD/tree/count are recorded before "
    "materialization in formal-v2/source-cut-v1/CLAIM.json. The effective source scope remains "
    "the three unchanged runner/test files under the prior source review 713731c2 and the "
    "ONE-FINAL-TRAIN component rules; no SI9/native201 or product source is mixed in. "
    "All five current main documents are qualified by exact Git entries, apart from this "
    "owned HANDOFF claim. Formal driver f4d6ff4d has independent source C0 0b6b090c and 31 "
    "inert controls 96217995. Reader preflight23 is preparation only pending independent "
    "review. No current project PG or Linux/native test has run. NEXT complete actual "
    "physical/delegated-reader qualification; run original DEFAULTFULL on the frozen cut; "
    "take its entire affected set through x86 A/B and native test2 A/test3 B, with P5 test "
    "priority preserved, then integrated acceptance and Root-P5 verified merge. Global "
    "sync remains unsafe due Root's separately identified worktree alias; no sync/mirror "
    "claim and no protected or opaque recovery leaf access. Full5/6 remain open."
)
text = text.replace(entries[0], entry, 1)
row = (
    "| P56 standalone router target selector | Root Codex 01a1d35d-6f16 / p6_formal206_executor "
    "/ win-naji; PR206 | Current cut CLAIMED before checks: source a13bfc5e/treec594b20c/2487 "
    "plus this HF-only claim; exact frozen head in formal-v2/source-cut-v1/CLAIM.json. Main "
    "c1870cc3 joined normally; source3/review713731c2 exact. Driver sourceC0/31inertPASS only; "
    "current fullreader/defaultPG and affected x86A/B/native test2A/test3B UNRUN. Historical "
    "diagnostic9 retained, no three-heavy capacity claim. NEXT qualify actualinputs and "
    "run required component checks, then Root-P5 verifiedmerge. Full5/6 OPEN. |"
)
text, count = re.subn(r"^\| P56 standalone router target selector \|[^\r\n]*", row, text, flags=re.M)
assert count == 1
old_summary = "- دُمج متطلب٢٠٣ وثبت محليًا، ورُبط فرع٢٠٦ بأحدث حالة المشروع مع حفظ تعارض سجل العمل. مراجعة تجهيز الفحص وضوابطه ناجحة؛ فحوص٢٠٦ الرسمية ما زالت باقية، والخامسة والسادسة مفتوحتان."
new_summary = "- رُبط فرع٢٠٦ بأحدث نسخة للمشروع وثُبت نطاق فحصه، مع حفظ التعارض ومراجعة تجهيز التشغيل. فحص المدخلات ثم الاختبارات الرسمية هما التاليان؛ الخامسة والسادسة مفتوحتان."
assert text.count(old_summary) == 1
text = text.replace(old_summary, new_summary, 1)
assert (W / "docs/HANDOFF.md").read_bytes() == old
(W / "docs/HANDOFF.md").write_bytes(text.encode("utf-8"))
git("add", "--", "docs/HANDOFF.md")
git("commit", "-m", "Claim the current PR206 cut before formal qualification")
head = git("rev-parse", "HEAD").decode().strip()
tree = git("rev-parse", "HEAD^{tree}").decode().strip()
parsed = ast.parse((P / "DISPATCHER.py").read_text(encoding="utf-8"))
sources = next(ast.literal_eval(node.value) for node in parsed.body if isinstance(node, ast.Assign)
               and any(isinstance(target, ast.Name) and target.id == "SOURCE3" for target in node.targets))
rows = git("ls-tree", "-r", "-z", "HEAD").rstrip(b"\0").split(b"\0")
for row in rows:
    fields, name = row.split(b"\t", 1)
    assert b"007735c8c2f6a76bc7e5788597dbf8b32228b47f" not in fields
    assert name.rsplit(b"/", 1)[-1].lower() != b"bootstrap.toml"
for name, expected in sources.items():
    assert hashlib.sha256((W / name).read_bytes()).hexdigest() == expected
documents = ("AGENTS.md", "docs/spec/readme-answers.md", "docs/spec/mistakes-ledger.md", "docs/evidence/phase-5/report.md")
for name in documents:
    assert git("rev-parse", f"HEAD:{name}") == git("rev-parse", f"{MAIN}:{name}")
claim = {"head": head, "tree": tree, "count": len(rows), "source3_sha256": sources,
         "effective_current203_docs_qualified": True, "default_origin_main": MAIN,
         "default_merge_base": git("merge-base", MAIN, head).decode().strip(),
         "integration_head": SOURCE, "integration_tree": "c594b20c3c599c1d0554a914c7877345d5cce732",
         "owner": "Root Codex01a1d35d-6f16 / p6_formal206_executor / win-naji",
         "qualified_main_documents": list(documents), "source_cut_claim_before_materialization": True,
         "no_project_pg_or_tests_yet": True}
(D / "CLAIM.json").write_bytes((json.dumps(claim, indent=2) + "\n").encode("utf-8"))
print(json.dumps(claim))
