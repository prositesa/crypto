"""ROOT-only current HANDOFF pointers, copied from immutable task commits."""
from pathlib import Path
import hashlib
import json
import subprocess

ROOT = Path("C:/Users/NSDAA/CRYPTO")
STATE = ROOT / ".cache/continuation-20261024/parallel-phases-7-10"
SOURCES = [
    (ROOT / ".claude/worktrees/codex-p5-e2-order-state", [
        "P5 E4", "P5 E5", "P5 E6", "P5 E7", "P5 E8",
    ]),
    (Path("C:/Users/NSDAA/.codex/worktrees/p9-ensemble/CRYPTO"), ["Phases 6-10"]),
    (Path("C:/Users/NSDAA/.codex/worktrees/p11-position-management/CRYPTO"), ["Phases 11-16"]),
]
path = ROOT / "docs/HANDOFF.md"
before = path.read_bytes()
lines = before.decode("utf-8").splitlines()
receipt = []
for tree, groups in SOURCES:
    head = subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=tree, text=True).strip()
    committed = subprocess.check_output(["git", "show", head + ":docs/HANDOFF.md"], cwd=tree).decode("utf-8").splitlines()
    prefixes = []
    for group in groups:
        for beginning in ["- **", "| "]:
            prefix = beginning + group
            values = [line for line in committed if line.startswith(prefix)]
            assert len(values) == 1, (tree, prefix, len(values))
            indices = [i for i, line in enumerate(lines) if line.startswith(prefix)]
            assert len(indices) <= 1, (prefix, indices)
            if indices:
                lines[indices[0]] = values[0]
            elif beginning == "- **":
                now = next(i for i, line in enumerate(lines) if line.startswith("## Now (single current state;"))
                lines.insert(now + 2, values[0])
            else:
                board = lines.index("| Task | Machine | State |")
                lines.insert(board + 2, values[0])
            prefixes.append(prefix)
    receipt.append({"tree": str(tree), "head": head, "prefixes": prefixes})
for i, line in enumerate(lines):
    if line.startswith("- الخامسة:"):
        lines[i] = "- الخامسة: عميل SafeBox الخالي من المفاتيح مؤهل بفحوصه المحدودة وحارس E0 وحدود الاستيراد؛ واجهات E8 قيد التنفيذ. نتائج E4 وE5 وE6 محفوظة، والربط الفعلي والبوابات وقبول المرحلة بالكامل مفتوحة."
    if line.startswith("- السابعة إلى العاشرة:"):
        lines[i] = "- السابعة إلى العاشرة: إصلاح C24 مؤهل58حالة فعلية؛ العمل الجاري تجميع Pool وتثبيت سياسة الدورة في السجل الدائم. الأدلة السابقة محفوظة، والقبول الكامل والسلطات الفعلية والتشغيل ما زالت مفتوحة."
    if line.startswith("- الحادية عشرة إلى السادسة عشرة:"):
        lines[i] = "- الحادية عشرة إلى السادسة عشرة: BT7 مؤهل48حالة مميزة وBT9 مؤهل40 وBT6 مؤهل27بعد إصلاح حد الاستيراد؛ دون إعادة الحزم المكتملة. تبقى مورّدات البيانات والربط والبوابات والمراجعة والنشر الكامل مفتوحة."
assert path.read_bytes() == before, "concurrent canonical HANDOFF change"
path.write_bytes(("\n".join(lines) + "\n").encode("utf-8"))
current = STATE / "latest-agent-handoff-pointers.json"
if current.exists():
    old = current.read_bytes()
    history = STATE / "pointer-history"
    history.mkdir(exist_ok=True)
    saved = history / (hashlib.sha256(old).hexdigest()[:16] + ".json")
    if not saved.exists(): saved.write_bytes(old)
current.write_text(json.dumps({"sources": receipt, "current_state_only": True, "no_task_branch_mutations": True}, indent=2) + "\n", encoding="utf-8")
subprocess.run(["git", "add", "--", "docs/HANDOFF.md"], cwd=ROOT, check=True)
changed = subprocess.run(["git", "diff", "--cached", "--quiet"], cwd=ROOT)
if changed.returncode == 1:
    subprocess.run(["git", "commit", "-m", "Publish current Phase 5-16 outcomes and ownership from task commits"], cwd=ROOT, check=True)
else:
    assert changed.returncode == 0
print(json.dumps(receipt, indent=2))
