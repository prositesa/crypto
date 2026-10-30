from pathlib import Path
import subprocess

root = Path("C:/Users/NSDAA/CRYPTO")
repo = root / ".claude/worktrees/wf_9d669769-6a3-9"
source = (repo / "docs/HANDOFF.md").read_text(encoding="utf-8").splitlines()
assert subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=repo, text=True).strip().startswith("93409f4e7")
assert not subprocess.check_output(["git", "status", "--porcelain", "docs/HANDOFF.md"], cwd=root, text=True).strip()
path = root / "docs/HANDOFF.md"
original = path.read_bytes()
lines = original.decode("utf-8").splitlines()
current = next(line for line in source if line.startswith("- **P6 integrated startup CURRENT CLAIM"))
replacements = {
    "- **Phase 6 CURRENT FULL CLOSURE": current.replace(
        "- **P6 integrated startup CURRENT CLAIM", "- **Phase 6 CURRENT FULL CLOSURE", 1
    ) + " Sourcecommit93409f4e7; canonicalcoordinationpointeronly/PR48sourcenotmainaccepted.",
    "- 2026-10-30 (ROOT الحالي):": next(line for line in source if line.startswith("- 2026-10-30 (ROOT الحالي):")),
}
for prefix in (
    "| P6 IR15 actual Core startup orphan recovery |",
    "| P6 Core private temporary collision |",
):
    replacements[prefix] = next(line for line in source if line.startswith(prefix))
for prefix, value in replacements.items():
    indexes = [i for i, line in enumerate(lines) if line.startswith(prefix)]
    if indexes:
        assert len(indexes) == 1, (prefix, indexes)
        lines[indexes[0]] = value
    else:
        assert prefix.startswith("|")
        at = next(i for i, line in enumerate(lines) if line.startswith("| Phase 6 full closure ("))
        lines.insert(at + 1, value)
assert path.read_bytes() == original
path.write_text("\n".join(lines) + "\n", encoding="utf-8", newline="\n")
for args in (
    ["git", "add", "docs/HANDOFF.md"],
    ["git", "commit", "-m", "docs(p6): track adopted Core recovery source and bounded next checks"],
    ["git", "push", "origin", "main"],
):
    subprocess.run(args, cwd=root, check=True)
memory = Path("C:/Users/NSDAA/.claude/projects/C--Users-NSDAA-CRYPTO/memory/project_pr-workflow.md")
original = memory.read_bytes()
lines = original.decode("utf-8").splitlines()
at = [i for i, line in enumerate(lines) if line.startswith("CURRENT2026-10-30 user transfer:")]
assert len(at) == 1
lines[at[0]] = "CURRENT2026-10-30 user transfer: " + current.split("):** ", 1)[1] + " Sourcecommit93409f4e7."
assert memory.read_bytes() == original
memory.write_text("\n".join(lines) + "\n", encoding="utf-8", newline="\n")
print("Canonical pointer and existing shared memory updated; PR48 source remains separate.")
