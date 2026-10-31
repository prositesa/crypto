from pathlib import Path
import hashlib
import subprocess
import sys

sys.stdout.reconfigure(encoding="utf-8")
repo = Path("C:/Users/NSDAA/CRYPTO/.claude/worktrees/wf_9d669769-6a3-9")
expected = {
    "deploy/router/supervisor.py": "ed092982bec018a29bde526e90c1447018a54c1fdc6293b54466951ed648c74d",
    "deploy/router/supervisor_image.py": "29dc5eb69493c8a3ff29f5eb659d19004d11d8b0a943190317c5bf366aa50732",
}
assert all(hashlib.sha256((repo / name).read_bytes()).hexdigest() == pin for name, pin in expected.items())
assert set(subprocess.check_output(["git", "diff", "--name-only"], cwd=repo, text=True).splitlines()) == set(expected)
assert not subprocess.check_output(["git", "diff", "--cached", "--name-only"], cwd=repo, text=True).strip()
path = repo / "docs/HANDOFF.md"
before = path.read_bytes()
lines = before.decode("utf-8").splitlines()
prefix = "- **P6 integrated startup CURRENT CLAIM"
indexes = [i for i, line in enumerate(lines) if line.startswith(prefix)]
assert len(indexes) == 1
index = indexes[0]
old = "NEXT source/static/independent narrow review, coherent freeze, failedcausal1 first."
new = "IR20 repair READY3db1715c STATIC GREEN now adopted as UNQUAL verification candidate: Kernel ed092982 and ROOT Image29dc5eb6 KERNEL_SHA literal only; ROOT source/companion proof f4302b52. Whole Kernel AST exact outside _helper_allows, causal test8eaf unchanged. NEXT coherent committed freeze and rerun failedcausal1 only; no native acceptance yet."
assert lines[index].count(old) == 1
lines[index] = lines[index].replace(old, new)
for prefix, value in {
    "- 2026-10-30 (ROOT الحالي": "- 2026-10-30 (ROOT الحالي؛ تحديث2026-10-31): السادسة كاملة مفتوحة. إصلاح تمييز UID1101 اجتاز الحالات التسع، ووحدة إذن STATUS اجتازت حالات التصحيح الثلاث مع حفظ نتائجها السابقة. أُصلح خلل إيقاف الخدمة أثناء انتظار الجاهزية؛ المصدر وفحوصه الساكنة محفوظة، وإعادة الشاهد المخفق هي الخطوة التالية. تشخيص شاهد Root المخفق قيد التنفيذ مرة واحدة بشروطه الأصلية. مخزن الميثاق وSI9 من الخامسة متبقيان بتحقق GitHub وتسليم كلاودي، مع احتساب ما أنجزه. الربط التشغيلي والبوابات والمراجعة والدمج والإصدار والنشر والقبول الكامل باقية؛ ثم السابعة ثم الثامنة.",
    "| P6 CLOCK ephemeral observer lifetime |": "| P6 CLOCK ephemeral observer lifetime | ROOT01a187fc / Coreworker / win-naji; PR48 DRAFT | IR19 bounded source+x86 CLOSED bc8/9PASS0cade. Genuine pending causal1 RED2a50/log38d5/source907/2024/ZIP87d1 confirms IR20 MAJOR. Claim43c04546 -> READY3db1715c source/staticGREEN; Kernel ed092982 _helper_allows-only and ROOT Image29dc5eb6 KERNEL_SHA-only, proof f4302b52, tests8eaf frozen. THIS commit is UNQUAL candidate; NEXT coherent freeze/failedcausal1 only. Observer-only diagnostic claim0ccc5d15 READY417/PREP3d2 source7005/count1 running once, alwaysnonacceptance; originalRoot7cb9 held/no proof/groupUNRUN. Fixtureplan d9ec direct20 + transitive23+1+causal1, no fixturelease yet. WholeRoot/target/P0/SIZE/gates/merge/release/whole6 OPEN. |",
}.items():
    indexes = [i for i, line in enumerate(lines) if line.startswith(prefix)]
    assert len(indexes) == 1, prefix
    lines[indexes[0]] = value
assert path.read_bytes() == before
path.write_text("\n".join(lines) + "\n", encoding="utf-8", newline="\n")
for args in (
    ["git", "add", *expected, "docs/HANDOFF.md"],
    ["git", "commit", "-m", "fix(p6): preserve genuine helper birth while readiness is pending"],
    ["git", "push", "origin", "claude/p6-attestd-runkinds"],
):
    subprocess.run(args, cwd=repo, check=True)
print(subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=repo, text=True).strip())
