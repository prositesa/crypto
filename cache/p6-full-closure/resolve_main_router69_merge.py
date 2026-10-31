from pathlib import Path
import hashlib
import json
import subprocess
import sys

sys.stdout.reconfigure(encoding="utf-8")
root = Path("C:/Users/NSDAA/CRYPTO")
repo = root / ".claude/worktrees/wf_9d669769-6a3-9"
def git(*args):
    return subprocess.check_output(["git", *args], cwd=repo)
incoming = git("rev-parse", "MERGE_HEAD").decode().strip()
assert incoming == "9d3d9060c" or incoming.startswith("9d3d9060c")
ours_head = git("rev-parse", "HEAD").decode().strip()
assert ours_head == "032ef268dc091a074fe95bd4baae93f6dcfb1bda"
assert git("diff", "--name-only", "--diff-filter=U").decode().splitlines() == ["AGENTS.md", "docs/HANDOFF.md"]
evidence = root / ".cache/p6-full-closure/main-router69-merge-20261031"
evidence.mkdir(exist_ok=False)
for name in ("AGENTS.md", "docs/HANDOFF.md"):
    for label, raw in (
        ("ours", git("show", "HEAD:" + name)),
        ("incoming", git("show", "MERGE_HEAD:" + name)),
        ("conflicted", (repo / name).read_bytes()),
    ):
        (evidence / (label + "-" + name.replace("/", "--"))).write_bytes(raw)
old = git("show", "HEAD:docs/HANDOFF.md").decode("utf-8").splitlines()
main_raw = git("show", "MERGE_HEAD:docs/HANDOFF.md")
lines = main_raw.decode("utf-8").splitlines()
current = next(line for line in old if line.startswith("- **P6 integrated startup CURRENT CLAIM"))
current = current.replace(
    "Import current main through ordinary dependency merge next, preserve source commits and resolve HANDOFF with latest canonical current entries plus ROOT current facts; no gates relabelled after runner dependency.",
    "THIS ordinary merge imports current main9d3d9060c and verified PR69; sourcef1fd causal1 remains bounded prior-source evidence. AGENTS is exact incoming current-only/lean-use rules; HANDOFF preserves latest canonical foreign entries plus current ROOT status, removes finished ROOT rows, no history resurrected. Gate/UID broker inputs changed through reviewed upstream only, no authored gate edits; affected architecture/runner qualification remains explicit before expensive gates.",
)
prefixes = (
    "- 2026-10-30 (ROOT الحالي",
    "| P6 CLOCK ephemeral observer lifetime |",
    "| P6 R12 protected Core STATUS intent |",
    "| P6 Phase5 authority producer dependencies |",
)
values = {prefix: next(line for line in old if line.startswith(prefix)) for prefix in prefixes}
values["- **Phase 6 CURRENT FULL CLOSURE"] = current
remove = (
    "| P6 IR18 source withdrawal during real signin |",
    "| P6 affected Core factory custody fixtures |",
    "| P6 Core private temporary collision |",
    "| P6 affected old account fixture qualification |",
    "| P6 IR15 actual Core startup orphan recovery |",
)
removed = [line for line in lines if any(line.startswith(prefix) for prefix in remove)]
lines = [line for line in lines if not any(line.startswith(prefix) for prefix in remove)]
for prefix, value in values.items():
    indexes = [i for i, line in enumerate(lines) if line.startswith(prefix)]
    assert len(indexes) == 1, prefix
    lines[indexes[0]] = value
prefix = "| Phase 6 full closure ("
indexes = [i for i, line in enumerate(lines) if line.startswith(prefix)]
assert len(indexes) == 1
lines[indexes[0]] = "| Phase 6 full closure (then 7, then 8) | ROOT Codex01a187fc / win-naji | OPEN; PR48/70 DRAFT. Current IR20 source+x86 causal witness passed; fixture qualification and Root CLOCK failure remain open. Main9d3+PR69 incoming dependency imported THIS merge, not Phase6 acceptance. See current Now for exact source/evidence and next step. |"
resolved = ("\n".join(lines) + "\n").encode("utf-8")
assert b"<<<<<<<" not in resolved and b">>>>>>>" not in resolved
incoming_agents = git("show", "MERGE_HEAD:AGENTS.md")
(repo / "AGENTS.md").write_bytes(incoming_agents)
(repo / "docs/HANDOFF.md").write_bytes(resolved)
# No hand-authored changes to gate or broker. The merged broker equals incoming bytes;
# the Phase6 production and causal test remain the independently qualified candidate.
assert (repo / "scripts/linux_uid_peer_fixture.py").read_bytes() == git("show", "MERGE_HEAD:scripts/linux_uid_peer_fixture.py")
assert (repo / "scripts/linux_gate.py").read_bytes() == git("show", "MERGE_HEAD:scripts/linux_gate.py")
source_pins = {
    "deploy/router/supervisor.py": "ed092982bec018a29bde526e90c1447018a54c1fdc6293b54466951ed648c74d",
    "deploy/router/supervisor_image.py": "29dc5eb69493c8a3ff29f5eb659d19004d11d8b0a943190317c5bf366aa50732",
    "tests/unit/deploy/test_brain_clock_observer_lifecycle.py": "8eaf503d2aa35d2894609baab008e3961fcb0cabd2c9b8a55118ec6dfaff626b",
}
assert all(hashlib.sha256((repo / name).read_bytes()).hexdigest() == pin for name, pin in source_pins.items())
(evidence / "resolution.json").write_text(json.dumps({
    "ours": ours_head, "incoming": incoming,
    "agents_exact_incoming": True, "gate_and_broker_exact_incoming": True,
    "source_pins_held": source_pins,
    "removed_finished_ROOT_rows": removed,
    "HANDOFF_incoming_foreign_entries_preserved": True,
    "remaining": "New runner input/architecture qualification and Phase6 acceptance remain open; no passed evidence upgraded.",
}, indent=2) + "\n", encoding="utf-8")
for args in (
    ["git", "add", "AGENTS.md", "docs/HANDOFF.md"],
    ["git", "diff", "--check", "--cached"],
    ["git", "commit", "-m", "merge main: adopt verified router test runner and current coordination rules"],
    ["git", "push", "origin", "claude/p6-attestd-runkinds"],
):
    subprocess.run(args, cwd=repo, check=True)
print(git("rev-parse", "HEAD").decode().strip())
