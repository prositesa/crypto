from pathlib import Path
import datetime
import hashlib
import json
import os
import re
import subprocess

R = Path("C:/Users/NSDAA/CRYPTO")
P = Path(__file__).parent
D = P / "dependency-join-v1"
W = R / ".claude/worktrees/c85-targets-standalone"
MAIN = "c1870cc3b6a8b1e290a5520550bd27fa74c1ea03"
OLD = "20c348cb5e990eefe17b178361cf0ccb095c8887"
SOURCES = {
    "scripts/linux_gate.py": "589348cda3576975d39c8f3353e5a8be073bffdc6e3a7c48bfe1951f6a05d8dc",
    "tests/unit/scaffold/test_linux_gate.py": "d9e9284c7423f8cdeccae5221ad92d22ed8072907d147f4ef5176d7b3a382de8",
    "tests/unit/scaffold/test_linux_gate_router.py": "c39c147290550bb32ed3bf1d54a6e128bc5c5ef90f20a81911e166fa145fcfbc",
}
def git(*args):
    return subprocess.check_output(["git", "-c", "core.fsmonitor=false", "-C", str(W), *args],
                                   env={**os.environ, "GIT_OPTIONAL_LOCKS": "0"})
def rows(raw):
    out = {}
    for line in raw.rstrip(b"\0").split(b"\0"):
        header, named = line.split(b"\t", 1)
        mode, kind, oid = header.decode().split()
        name = named.decode("utf-8")
        assert oid != "007735c8c2f6a76bc7e5788597dbf8b32228b47f"
        assert name.rsplit("/", 1)[-1].casefold() != "bootstrap.toml"
        out[name] = (mode, kind, oid)
    return out

assert git("rev-parse", "HEAD").decode().strip() == OLD
assert git("rev-parse", "MERGE_HEAD").decode().strip() == MAIN
assert git("rev-parse", "origin/main").decode().strip() == MAIN
rows(git("ls-tree", "-r", "-z", "HEAD"))
main_rows = rows(git("ls-tree", "-r", "-z", MAIN))
D.mkdir(exist_ok=False)
for stage in (1, 2, 3):
    (D / f"HANDOFF.stage{stage}.md").write_bytes(git("show", f":{stage}:docs/HANDOFF.md"))
(D / "HANDOFF.conflict.md").write_bytes((W / "docs/HANDOFF.md").read_bytes())
for name, expected in SOURCES.items():
    assert hashlib.sha256((W / name).read_bytes()).hexdigest() == expected
text = (D / "HANDOFF.stage3.md").read_text(encoding="utf-8")
now = datetime.datetime.now(datetime.UTC).isoformat()
entry = (
    f"ANSWER {now} TO ROOT / CODEX-P5: PR206 CURRENT FORMAL INTEGRATION. "
    "Root Codex 01a1d35d-6f16 / p6_formal206_executor / win-naji owns the existing branch. "
    "The ordinary dependency merge joins published main c1870cc3 (verified PR203 ca17c2cd "
    "plus current canonical HANDOFF); its sole conflict is HANDOFF. All three versions and "
    "the conflict bytes are preserved in formal-v2/dependency-join-v1. Current main is the "
    "HANDOFF foundation with this task's current claim and evidence restored. Only the "
    "original three runner/test sources and HANDOFF differ from main; source3 SHA pins and "
    "independent review 713731c2 are unchanged. Formal-v2 driver f4d6ff4d, metrics 6cb78a96, "
    "independent source C0 0b6b090c and 31 inert controls 96217995 are ready as preparation "
    "only; no project PG, Docker or router job ran. The earlier native nine diagnostic cases "
    "remain qualified only for their old source and tiny scope, with three-heavy concurrency "
    "unproven. NEXT claim the exact post-merge source cut, finish actual full reader/input "
    "qualification and DEFAULTFULL PG, then every emitted affected path on x86 A/B and "
    "native test2 A/test3 B under Root-P5's released queue. Target test stays first for full "
    "P5. Independent integrated acceptance and Root-P5 verified ordinary merge remain open; "
    "full5/6 remain open. Global sync is not invoked: Root's measured other-worktree protected "
    "alias keeps the all-worktree sync unsafe; no lock is broken or mirror credit claimed."
)
anchor = "## Now (current entries only)\n"
assert text.count(anchor) == 1
text = text.replace(anchor, anchor + "\n" + entry + "\n", 1)
row = (
    "| P56 standalone router target selector | Root Codex 01a1d35d-6f16 / p6_formal206_executor "
    "/ win-naji; PR206 | Ordinary main c1870cc3 dependency join; HANDOFF-only conflict preserved "
    "and resolved from current main plus this claim. Original source3/review713731c2 unchanged. "
    "Formal-v2 SOURCE_C0 0b6b090c / 31 inert controls96217995 are preparation only. Prior "
    "diagnostic9 result22e115a3/audit1dbf24c1 retained. NEXT new exact source cut, complete "
    "actual reader/default PG and emitted affected x86 A/B/native test2 A/test3 B, integrated "
    "review and Root-P5 verified merge. P5 full native first; three-heavy capacity and full5/6 OPEN. |"
)
text, count = re.subn(r"^\| P56 standalone router target selector \|[^\r\n]*", row, text, flags=re.M)
assert count == 1
summary = "- دُمج متطلب٢٠٣ وثبت محليًا، ورُبط فرع٢٠٦ بأحدث حالة المشروع مع حفظ تعارض سجل العمل. مراجعة تجهيز الفحص وضوابطه ناجحة؛ فحوص٢٠٦ الرسمية ما زالت باقية، والخامسة والسادسة مفتوحتان."
anchor = "## ملخص للمستخدم (Arabic summary for the user)\n"
assert text.count(anchor) == 1
text = text.replace(anchor, anchor + "\n" + summary + "\n", 1)
(W / "docs/HANDOFF.md").write_bytes(text.encode("utf-8"))
git("add", "--", "docs/HANDOFF.md")
tree = git("write-tree").decode().strip()
joined = rows(git("ls-tree", "-r", "-z", tree))
changed = sorted(name for name in joined if joined[name] != main_rows.get(name))
assert set(joined) == set(main_rows)
assert changed == sorted([*SOURCES, "docs/HANDOFF.md"]), changed
git("commit", "-m", "Merge current main into PR206 and preserve formal gate preparation")
head = git("rev-parse", "HEAD").decode().strip()
result = {"status": "ORDINARY_DEPENDENCY_MERGE_COMPLETE_FORMAL_GATES_UNRUN", "head": head, "tree": tree,
          "count": len(joined), "parents": [OLD, MAIN], "source3_sha256": SOURCES,
          "diff_vs_main": changed, "conflicts": ["docs/HANDOFF.md"], "all_three_HF_stages_preserved": True}
(D / "RESULT.json").write_bytes((json.dumps(result, indent=2) + "\n").encode("utf-8"))
print(json.dumps(result))
