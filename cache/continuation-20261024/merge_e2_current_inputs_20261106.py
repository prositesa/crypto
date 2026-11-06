from pathlib import Path
import hashlib
import json
import subprocess

ROOT = Path("C:/Users/NSDAA/CRYPTO")
WORK = ROOT / ".claude/worktrees/p5-native-order-machine"
Q = ROOT / ".cache/p6-full-closure/p5-native-order-machine-20261106/source-ready-v2"
CLAIM = json.loads((Q / "ROOT_CURRENT_INPUT_CLAIM_COMMIT.json").read_text(encoding="utf-8"))
READY = json.loads((Q / "SOURCE_READY.json").read_text(encoding="utf-8"))
def git(*args):
    return subprocess.check_output(["git", *args], cwd=WORK, encoding="utf-8").strip()
assert git("rev-parse", "HEAD") == CLAIM["head"] and not git("status", "--porcelain")
saved = Q / "current-main-integration"
saved.mkdir(exist_ok=False)
done = subprocess.run(["git", "merge", "--no-commit", CLAIM["main"]], cwd=WORK,
    capture_output=True, encoding="utf-8")
(saved / "MERGE_RESULT.json").write_text(json.dumps({
    "exit": done.returncode, "stdout": done.stdout, "stderr": done.stderr,
}, indent=2) + "\n", encoding="utf-8")
assert done.returncode in (0, 1)
conflicts = git("diff", "--name-only", "--diff-filter=U").splitlines()
assert conflicts in ([], ["docs/HANDOFF.md"]), conflicts
stages = {}
if conflicts:
    for stage in (1, 2, 3):
        data = subprocess.check_output(["git", "show", f":{stage}:docs/HANDOFF.md"], cwd=WORK)
        file = saved / f"HANDOFF.stage{stage}.md"
        file.write_bytes(data)
        stages[str(stage)] = hashlib.sha256(data).hexdigest()
    (saved / "HANDOFF.unresolved.md").write_bytes((WORK / "docs/HANDOFF.md").read_bytes())
    data = subprocess.check_output(["git", "show", CLAIM["main"] + ":docs/HANDOFF.md"], cwd=WORK)
else:
    data = (WORK / "docs/HANDOFF.md").read_bytes()
for name, pin in READY["lease24"].items():
    assert hashlib.sha256((WORK / name).read_bytes()).hexdigest() == pin, name
inputs = {}
for name, old in READY["inputs"].items():
    new = hashlib.sha256((WORK / name).read_bytes()).hexdigest()
    inputs[name] = {"before": old, "after": new, "unchanged": old == new}
upstream = git("diff", "--name-only", "20fae264acf74ff00e8753855fb254310f04258f", "--").splitlines()
path = WORK / "docs/HANDOFF.md"
latest = path.read_bytes()
lines = data.decode("utf-8").splitlines()
text = (
    "Root resumed the stopped source20fae264a and ordinarily merged current main " + CLAIM["main"][:10] + " into this active PR134 branch. "
    "Only HANDOFF conflicted; all three stages are preserved and current main's other entries were retained. "
    "All24 reviewed V2 source/test pins remain byte-exact, including peer579fb38f. "
    "Changed package/grant/doc/config inputs are recorded separately; unchanged function AST is not treated as qualification. "
    "Next: affected architecture and first V2 ordinary controls, then the independently reviewed fixed Root peer driver. "
    "No V2 native run or whole gate has executed yet. "
    "This source preparation does not take Claude's later train/merge ownership or grant a merge ACK. "
    "Evidence: source-ready-v2/current-main-integration under the canonical order-machine cache."
)
for prefix, value in (
    ("- **P5 native E2 persisted order machine CURRENT", "- **P5 native E2 persisted order machine CURRENT (Root01a187fc successor / E11 stopped / win-naji; PR134 DRAFT):** " + text),
    ("| P5 native E2 persisted order machine |", "| P5 native E2 persisted order machine | Root01a187fc successor / win-naji; PR134 DRAFT | Current main merged; all24 reviewed V2 source/test pins exact. Dependency input qualification and first V2 native controls remain next. No whole-gate train or merge ACK. |"),
):
    found = [i for i, line in enumerate(lines) if line.startswith(prefix)]
    assert len(found) == 1
    lines[found[0]] = value
mark = lines.index("## ملخص للمستخدم (Arabic summary for the user)")
end = next(i for i in range(mark + 1, len(lines)) if lines[i].startswith("## "))
lines[mark + 1:end] = [line for line in lines[mark + 1:end] if not line.startswith("- ROOT ")]
lines.insert(mark + 2, "- ROOT جُمعت تغييرات main مع إصلاح حفظ الأوامر، وبقي كود الإصلاح واختباراته كما راجعناها. التحقق من الاعتماديات وأول فحص للنسخة الجديدة هما الخطوة التالية؛ لا اعتماد أو دمج نهائي بعد.")
assert path.read_bytes() == latest
path.write_bytes(("\n".join(lines) + "\n").encode("utf-8"))
record = {
    "status": "DEPENDENCY_MERGED_SOURCE_PINS_EXACT_INPUT_QUALIFICATION_PENDING",
    "source_before": CLAIM["head"], "main": CLAIM["main"], "conflicts": conflicts,
    "handoff_stage_sha256": stages, "all24_reviewed_V2_pins_exact": True,
    "inputs": inputs, "upstream_changed_paths": upstream,
    "no_new_native_results": True, "no_whole_train_or_merge_ack": True,
}
(saved / "QUALIFICATION_PREFLIGHT.json").write_text(json.dumps(record, indent=2) + "\n", encoding="utf-8")
subprocess.run(["git", "add", "docs/HANDOFF.md"], cwd=WORK, check=True)
assert not git("diff", "--name-only", "--diff-filter=U")
subprocess.run(["git", "diff", "--cached", "--check"], cwd=WORK, check=True)
subprocess.run(["git", "commit", "-m", "Merge current main into active E2 source before dependency qualification"], cwd=WORK, check=True)
subprocess.run(["git", "push", "origin", "codex/p5-native-order-machine"], cwd=WORK, check=True)
head = git("rev-parse", "HEAD")
assert git("ls-remote", "origin", "refs/heads/codex/p5-native-order-machine").split()[0] == head
(saved / "COMMIT.json").write_text(json.dumps({"head": head, "record": record}, indent=2) + "\n", encoding="utf-8")
print(json.dumps({"head": head, "all24_source_pins_exact": True,
    "changed_inputs": [name for name, row in inputs.items() if not row["unchanged"]]}), flush=True)
