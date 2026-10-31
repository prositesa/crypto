from pathlib import Path
import subprocess

root = Path("C:/Users/NSDAA/CRYPTO")
repo = root / ".claude/worktrees/wf_9d669769-6a3-9"
def output(where, *args):
    return subprocess.check_output(["git", *args], cwd=where, text=True, encoding="utf-8").strip()
head = output(repo, "rev-parse", "HEAD")
assert output(repo, "branch", "--show-current") == "claude/p6-attestd-runkinds"
assert output(root, "branch", "--show-current") == "main"
assert not output(root, "status", "--porcelain", "docs/HANDOFF.md")
assert not output(root, "diff", "--cached", "--name-only")
source = (repo / "docs/HANDOFF.md").read_text(encoding="utf-8").splitlines()
current = next(line for line in source if line.startswith("- **P6 integrated startup CURRENT CLAIM"))
path = root / "docs/HANDOFF.md"
original = path.read_bytes()
lines = original.decode("utf-8").splitlines()
values = {
    "- **Phase 6 CURRENT FULL CLOSURE": current.replace("- **P6 integrated startup CURRENT CLAIM", "- **Phase 6 CURRENT FULL CLOSURE", 1)
        + f" Canonicalcoordinationpointeronly; sourcecommit{head}; PR48sourceisnotmainaccepted.",
    "- 2026-10-30 (ROOT الحالي": next(line for line in source if line.startswith("- 2026-10-30 (ROOT الحالي")),
}
status_repo = Path("C:/Users/NSDAA/.codex/worktrees/p6-status-intent/CRYPTO")
assert output(status_repo, "branch", "--show-current") == "codex/p6-status-intent"
status_head = output(status_repo, "rev-parse", "HEAD")
status_source = (status_repo / "docs/HANDOFF.md").read_text(encoding="utf-8").splitlines()
status_current = next(line for line in status_source if line.startswith("- **P6 R12 Core STATUS CURRENT"))
values["- **P6 R12 Core STATUS CURRENT"] = status_current + f" Canonical pointer only; PR70 source {status_head}."
values["| P6 R12 protected Core STATUS intent |"] = next(line for line in status_source if line.startswith("| P6 R12 protected Core STATUS intent |"))
for prefix in (
    "| P6 CLOCK ephemeral observer lifetime |",
    "| P6 Phase5 authority producer dependencies |",
):
    values[prefix] = next(line for line in source if line.startswith(prefix))
finished_prefixes = (
    "| P6 IR15 actual Core startup orphan recovery |",
    "| P6 Core private temporary collision |",
    "| P6 affected Core factory custody fixtures |",
    "| P6 affected old account fixture qualification |",
    "| P6 IR18 source withdrawal during real signin |",
)
assert not any(line.startswith(finished_prefixes) for line in source)
lines = [line for line in lines if not line.startswith(finished_prefixes)]
for prefix, value in values.items():
    indexes = [i for i, line in enumerate(lines) if line.startswith(prefix)]
    if indexes:
        assert len(indexes) == 1, prefix
        lines[indexes[0]] = value
    else:
        if prefix.startswith("|"):
            at = next(i for i, line in enumerate(lines) if line.startswith("| Phase 6 full closure ("))
        else:
            assert prefix == "- **P6 R12 Core STATUS CURRENT"
            at = next(i for i, line in enumerate(lines) if line.startswith("## Now (current entries only;"))
        lines.insert(at + 1, value)
at = next(i for i, line in enumerate(lines) if line.startswith("| Phase 6 full closure ("))
lines[at] = (
    "| Phase 6 full closure (then 7, then 8) | ROOT Codex01a187fc / win-naji; explicit user Kimi takeover | "
    + f"OPEN; PR48/70 DRAFT. Current evidence and exact next step in Now, sourcePR48 {head[:9]}. "
    + "Bounded x86 helper/observer witnesses retained; actual ARM child-census IR22 and operational STATUS remain OPEN. "
    + "Reviewed PR69/main dependency integrated in PR48, no Phase6 code accepted on main. |"
)

assert path.read_bytes() == original
path.write_text("\n".join(lines) + "\n", encoding="utf-8", newline="\n")
for args in (
    ["git", "add", "docs/HANDOFF.md"],
    ["git", "commit", "-m", "docs(p6): synchronize current closure evidence and ownership"],
    ["git", "push", "origin", "main"],
):
    subprocess.run(args, cwd=root, check=True)
memory = Path("C:/Users/NSDAA/.claude/projects/C--Users-NSDAA-CRYPTO/memory/project_pr-workflow.md")
original = memory.read_bytes()
lines = original.decode("utf-8").splitlines()
indexes = [i for i, line in enumerate(lines) if line.startswith("CURRENT2026-10-30 user transfer:")]
assert len(indexes) == 1
lines[indexes[0]] = "CURRENT2026-10-30 user transfer: " + current.split("):** ", 1)[1] + f" Latestsourcecommit{head}. R12source{status_head}: " + status_current.split("):** ", 1)[1]
assert memory.read_bytes() == original
memory.write_text("\n".join(lines) + "\n", encoding="utf-8", newline="\n")
print(f"Canonical pointer and existing shared memory updated from {head}; no PR48 code on main.")
