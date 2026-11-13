"""Preserve the first leased source package and truthful current HANDOFF together."""
from pathlib import Path
import ast
import datetime
import hashlib
import json
import os
import subprocess

R = Path("C:/Users/NSDAA/CRYPTO")
W = R / ".claude/worktrees/p6-current-status-startup"
B = R / ".cache/p6-full-closure/canary-schedule-20261113/startup-vertical-source-lease-v1"
E = B / "root-foundation-wip-001"
sha = lambda raw: hashlib.sha256(raw).hexdigest()
cp_path = B / "core-runner-author-v1/checkpoint-001-foundation3/CHECKPOINT.json"
assert sha(cp_path.read_bytes()) == "369e85df383fd8d7a1872d1b0182b417e9b0613cec75506c7b5b019951c24fa1"
cp = json.loads(cp_path.read_bytes())
core = list(cp["sources"])
roots = [
    "src/trader/sys/service/server.py", "src/trader/sys/service/brain.py",
    "deploy/router/brain_account_homes.py", "tests/unit/deploy/test_brain_current_status_root.py",
]
assert not E.exists()
assert subprocess.check_output(["git", "branch", "--show-current"], cwd=W).strip() == b"codex/p6-current-status-startup"
assert not subprocess.check_output(["git", "diff", "--cached", "--name-only"], cwd=W).strip()
for name in core:
    assert sha((W / name).read_bytes()) == cp["sources"][name]["sha256"]
source = {name: (W / name).read_bytes() for name in roots + core}
for name, raw in source.items():
    ast.parse(raw.decode("utf-8"), filename=name)
E.mkdir()
static = []
for i, args in enumerate([["check", "--no-cache", *roots], ["format", "--check", *roots]]):
    command = [str(R / ".venv/Scripts/ruff.exe"), *args]
    result = subprocess.run(command, cwd=W, capture_output=True)
    (E / f"static-{i}.stdout.log").write_bytes(result.stdout)
    (E / f"static-{i}.stderr.log").write_bytes(result.stderr)
    static.append({"command": command, "exit": result.returncode})
    assert result.returncode == 0
assert all((W / name).read_bytes() == raw for name, raw in source.items())
for name, raw in source.items():
    (E / (Path(name).stem + ".py")).write_bytes(raw)
(E / "tracked-source.patch").write_bytes(subprocess.check_output(["git", "diff", "--binary", "--", *roots, *core], cwd=W))
stamp = datetime.datetime.now(datetime.timezone.utc).isoformat()
now = (
    f"ANSWER {stamp} TO ROOT / CODEX-P5 / STARTUP AUTHORS: CURRENTSTARTUP FIRST SOURCE WIP, "
    "samebranchcodex/p6-current-status-startup on verifiedbe801/e0bcdependencyrelease. THISCOMMIT preserves "
    "Rootfinal3+newRoot62DATAcontrols and Corefoundation3 (6of20production source paths; NOTaccepted6/20 tasks). "
    "Root4Ruff+formatPASS; initialroot-static-001RED branch/statement thresholds and subsequentblindcatch lint refusal retained, "
    "fixedby extracting realcleanup/binding helpers and immediate-reraise primarypreservation, no waivers. "
    "NonauthorSOURCEreview488d OPEN1 primary-close accepted/fixedsource: earlier automatic error retained throughnewSTATUS "
    "andoriginalcleanup; currentSTATUSerror retained throughinstallation/sharedcleanup; factory/start primaryretained. "
    "Repairnotexecuted/reviewdeltapending. Corefoundationcheckpoint369e Runtime7ee8/producer1cdb/publisherd637 "
    "ASTcompileONLY, static/testsUNRUN, oldfunction/inverseproofs held. CoreRunner author remaining4/new2 andSafeBox10/new2 "
    "actuallyRUNNING disjoint; Rootowns serializedMF. No tests/gates untilcompletecoherent20 freeze. "
    "CurrentnativeSTARTUPproducer notyetcomplete/UNHOOKED; VERSIONHELD; actualdirs/Homes/default/nativecohort "
    "Core/TLS/SSE/reader/release/full6OPEN. RootPolicy23f70/spawn5b73/completedDATA/oldtests held. "
    "SeparateTimerc990 failed1 actualPASS/CLEAN727845ff; retained77/Human1/budget1 now80distinct bounded controls, "
    "notfreshwhole80/full4GREEN. Evidence root-foundation-wip-001, root-grammar-v1/root-hooks-v1, "
    "core-runner-author-v1/checkpoint-001-foundation3. NEXT preserveauthornextcheckpoint, integrated20review/static, "
    "thenrealhealthy-first andaffectedqualification; no .3/paid/LIVE/RouterOS/deploy."
)
row = (
    "| P6 genuine current-account STARTUP STATUS vertical | RootCodex01a1d35d-6f16 / "
    "CoreRunnertransport7 +SafeBoxcanary10 +Rootfinal3 / win-naji; codex/p6-current-status-startup | "
    "FIRSTSOURCEWIP THISCOMMIT Root3+newRoot62test andCorefoundation3checkpoint369e preserved; "
    "Root4Ruff/formatPASS, Core3ASTcompileONLY/static+testsUNRUN. Primary-close review488dOPEN1 repairedSOURCE "
    "but reviewdelta/runtimeUNRUN, initialstaticRED retained. RemainingCore4/new2 +SafeBox10/new2 actuallyRUNNING "
    "disjoint; no tests/gates untilcoherentfreeze20. Exactc70/MFRootserialized, no sourceoutsidelease. "
    "be801/e0bc Timeroracledependency exact; originalDATA8907/HTTP3253 passes bounded, Timerfailed1PASS7278/"
    "80distinct boundedcontrols notwhole4acceptance. pre17UNHOOKED/VERSIONHELD/default/native/cohort/"
    "portal/release/full6OPEN. NEXT firstnextauthorcheckpoint thenintegrated20static/review/healthy qualification. |"
)
hf = W / "docs/HANDOFF.md"
old_hf = hf.read_bytes()
text = old_hf.decode("utf-8")
paragraphs = text.split("\n\n")
matches = [i for i, para in enumerate(paragraphs) if para.startswith("ANSWER ") and "CURRENTSTARTUP ordinary Timer oracle dependency integration SOURCE RELEASE" in para]
assert len(matches) == 1
paragraphs[matches[0]] = now
text = "\n\n".join(paragraphs)
rows = text.splitlines()
matched_rows = [i for i, line in enumerate(rows) if line.startswith("| P6 genuine current-account STARTUP STATUS vertical |")]
assert len(matched_rows) == 1
rows[matched_rows[0]] = row
text = "\n".join(rows) + "\n"
summary = "- حُفظت أول حزمة ربطSTATUS عند الإقلاع: أساسCore وربط الخدمة وقواعدها مع٦٢ ضابطًا جديدًا. فحص تنسيق وحماية المصدر ناجح؛ المراجعة حددت حفظ الخطأ الأصلي أثناء الإغلاق وصُحح مصدره دون اعتماد تشغيلي بعد. تنفيذ بقية المشغّل والخزنة مستمر، والراوتر والقبول الكامل للمرحلة٦ باقية."
lines = text.splitlines()
old_summary = [i for i, line in enumerate(lines) if line.startswith("- دُمج تصحيح تأكيد التوقيت") and "أُطلق تنفيذ" in line]
assert len(old_summary) == 1
lines[old_summary[0]] = summary
text = "\n".join(lines) + "\n"
assert hf.read_bytes() == old_hf
temp = hf.with_name(hf.name + ".root-cas-tmp")
assert not temp.exists()
temp.write_text(text, encoding="utf-8", newline="\n")
assert hf.read_bytes() == old_hf
os.replace(temp, hf)
rule = (
    "- When adding an owned asynchronous shutdown stage, preserve the first original failure through every "
    "new cleanup stage and retain secondary failures as causes while all original cleanup still executes. "
    "A flag-only begin_close must remain nonthrowing; awaited cleanup may fail. Qualify primary plus secondary "
    "failure together; extracting a helper or a passing formatter does not prove error precedence.\n"
)
agents = W / "AGENTS.md"
agent_bytes = agents.read_bytes()
assert rule.strip() not in agent_bytes.decode("utf-8")
agents.write_text(agent_bytes.decode("utf-8").rstrip() + "\n\n" + rule, encoding="utf-8", newline="\n")
ledger = W / "docs/spec/mistakes-ledger.md"
ledger_text = ledger.read_text(encoding="utf-8")
entry = (
    "\n\n### 2026-11-13 Codex / Phase6: new shutdown must preserve the earlier failure\n\n"
    "Independent SOURCE review488d926f found that the new CurrentStatusOwner.close awaited from a finally "
    "could replace an earlier AutomaticCanaryOwner.close error. The flag-only begin_close contract has no "
    "expected throw and was not a second finding. The source repair retains the earlier exception object, "
    "runs the new and original cleanup, and raises that first object with secondary cleanup as its cause; "
    "start and failed factory disposal retain the same primary ordering. Helper extraction also fixes the "
    "retained Ruff branch/statement thresholds without waivers. The first attempt to defer a caught "
    "BaseException was lint-refused; explicit immediate-reraise branches now pass Root4 Ruff/format. "
    "This is SOURCE_ONLY: integrated delta review, primary/secondary runtime controls and full20 acceptance "
    "remain UNRUN/OPEN. OriginalRoot snapshots, review and static failure stay under startup-vertical-source-lease-v1.\n"
)
assert "### 2026-11-13 Codex / Phase6: new shutdown must preserve the earlier failure" not in ledger_text
ledger.write_text(ledger_text.rstrip() + entry, encoding="utf-8", newline="\n")
names = [*roots, *core, "docs/HANDOFF.md", "AGENTS.md", "docs/spec/mistakes-ledger.md"]
assert all((W / n).read_bytes() == raw for n, raw in source.items())
subprocess.run(["git", "add", "--", *names], cwd=W, check=True)
staged = subprocess.check_output(["git", "diff", "--cached", "--name-only"], cwd=W).decode("utf-8").splitlines()
assert set(staged) == set(names)
subprocess.run(["git", "commit", "-m", "WIP: preserve paired current STATUS foundations and Root hooks"], cwd=W, check=True)
head = subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=W).decode().strip()
tree = subprocess.check_output(["git", "rev-parse", "HEAD^{tree}"], cwd=W).decode().strip()
count = len(subprocess.check_output(["git", "ls-tree", "-r", "-z", "HEAD"], cwd=W).split(b"\0")) - 1
subprocess.run(["git", "push", "origin", "HEAD:refs/heads/codex/p6-current-status-startup"], cwd=W, check=True)
remote = subprocess.check_output(["git", "ls-remote", "origin", "refs/heads/codex/p6-current-status-startup"], cwd=W).decode().split()[0]
assert remote == head
result = {
    "head": head, "tree": tree, "git_metadata_count": count, "remote_verified": True,
    "source": {n: sha(raw) for n, raw in source.items()}, "root_static": static,
    "core_checkpoint": sha(cp_path.read_bytes()), "status": "WIP_SOURCE_ONLY_NO_ACCEPTANCE",
    "next": "Release preserved Core3 to same author; finish paired20 and tests, integrated review/static before execution",
}
(E / "SOURCE_COMMIT.json").write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8", newline="\n")
print(json.dumps(result))
