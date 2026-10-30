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
source = (repo / "docs/HANDOFF.md").read_text(encoding="utf-8").splitlines()
current = next(line for line in source if line.startswith("- **P6 integrated startup CURRENT CLAIM"))
path = root / "docs/HANDOFF.md"
original = path.read_bytes()
lines = original.decode("utf-8").splitlines()
values = {
    "- **Phase 6 CURRENT FULL CLOSURE": current.replace("- **P6 integrated startup CURRENT CLAIM", "- **Phase 6 CURRENT FULL CLOSURE", 1)
        + f" Canonicalcoordinationpointeronly; sourcecommit{head}; PR48sourceisnotmainaccepted.",
    "- 2026-10-30 (ROOT الحالي):": next(line for line in source if line.startswith("- 2026-10-30 (ROOT الحالي):")),
}
for prefix in (
    "| P6 IR15 actual Core startup orphan recovery |",
    "| P6 Core private temporary collision |",
    "| P6 affected Core factory custody fixtures |",
    "| P6 native target frozen validation |",
    "| P6 IMAGE helper generation readiness barrier |",
):
    values[prefix] = next(line for line in source if line.startswith(prefix))
for prefix, value in values.items():
    indexes = [i for i, line in enumerate(lines) if line.startswith(prefix)]
    if indexes:
        assert len(indexes) == 1, prefix
        lines[indexes[0]] = value
    else:
        assert prefix.startswith("|")
        at = next(i for i, line in enumerate(lines) if line.startswith("| Phase 6 full closure ("))
        lines.insert(at + 1, value)
at = next(i for i, line in enumerate(lines) if line.startswith("| Phase 6 full closure ("))
lines[at] = (
    "| Phase 6 full closure (then 7, then 8) | ROOT Codex01a187fc / win-naji; explicit user Kimi takeover | "
    f"Whole6 OPEN/sourcePR48{head[:9]} pending acceptance/release/deploy. BoundedCoreIR15 COMPLETE/SAMEfb950+2706: "
    "new8 PASS ARM5fd7+x867e39; ARM20PASS210e+retained5/exactinputs and x86fresh25PASSb637. OriginalallREDheld. "
    "Helpergenerationbarrier source3/newtest1 WIP disjoint. NewIR16 Rootstate: actual244Root4 desired2FAIL/deny2PASS "
    "qualifiedcausalRED via d251 externalcleanupbridge; originalwrapperUNQUAL byteheld/no replay. "
    "ExactBrainRoot0state/defaultCoreVPS1001 guardrepair released66fd; currentSAMEreport17dd IR16OPEN. "
    "Core1001/Root1120/crosscontainerRO/P0/HUMANselection/SI9/fullgates/mutations/mainmerge/release/deploy OPEN. "
    "Claude85437152 owns5/linux_gate.py, Kimiusage-stopped/no messages; 7then8aftercomplete6. |"
)
assert path.read_bytes() == original
path.write_text("\n".join(lines) + "\n", encoding="utf-8", newline="\n")
for args in (
    ["git", "add", "docs/HANDOFF.md"],
    ["git", "commit", "-m", "docs(p6): synchronize actual repair evidence and current disjoint helper work"],
    ["git", "push", "origin", "main"],
):
    subprocess.run(args, cwd=root, check=True)
memory = Path("C:/Users/NSDAA/.claude/projects/C--Users-NSDAA-CRYPTO/memory/project_pr-workflow.md")
original = memory.read_bytes()
lines = original.decode("utf-8").splitlines()
indexes = [i for i, line in enumerate(lines) if line.startswith("CURRENT2026-10-30 user transfer:")]
assert len(indexes) == 1
lines[indexes[0]] = "CURRENT2026-10-30 user transfer: " + current.split("):** ", 1)[1] + f" Latestsourcecommit{head}."
assert memory.read_bytes() == original
memory.write_text("\n".join(lines) + "\n", encoding="utf-8", newline="\n")
print(f"Canonical pointer and existing shared memory updated from {head}; no PR48 code on main.")
