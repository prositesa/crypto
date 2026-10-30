from pathlib import Path
import hashlib
import json
import subprocess

root = Path("C:/Users/NSDAA/CRYPTO")
repo = root / ".claude/worktrees/wf_9d669769-6a3-9"
base = root / ".cache/p6-full-closure/installed-projection-v1/image-caller-preflight"
preflight = base / "helper-barrier-readiness-20261030.json"
assert hashlib.sha256(preflight.read_bytes()).hexdigest() == "9708be4b07ae95eb310b081578210a3363d2dfb9341571dd584c7b2268bd9b3f"
packet = json.loads(preflight.read_text(encoding="utf-8"))
for name, data in packet["plans"].items():
    assert hashlib.sha256((root / name).read_bytes()).hexdigest() == data["sha256"], name
for name, data in packet["source_pins"].items():
    assert hashlib.sha256((repo / name).read_bytes()).hexdigest() == data["sha256"], name
new = "tests/unit/deploy/test_brain_helper_barrier.py"
assert not (repo / new).exists()
claim = {
    "owner": "ROOT01a187fc / p6_helper_runtime / win-naji",
    "branch": "claude/p6-attestd-runkinds / PR48 SAME implementation worktree",
    "source_preflight_sha256": hashlib.sha256(preflight.read_bytes()).hexdigest(),
    "scope": packet["one_goal"], "plans": packet["plans"],
    "exact_files": ["deploy/router/supervisor.py", "deploy/router/supervisor_image.py",
                    "deploy/router/brain_spawn_helper.py", new],
    "fixed_contract": packet["concrete_private_FD_contract_for_claim"],
    "exclusions": packet["non_overlap"], "native": "UNRUN; ROOT qualifies committed source only",
}
(base / "helper-generation-source-ownership.json").write_text(json.dumps(claim, indent=2) + "\n", encoding="utf-8", newline="\n")
path = repo / "docs/HANDOFF.md"
original = path.read_bytes()
lines = original.decode("utf-8").splitlines()
at = next(i for i, line in enumerate(lines) if line.startswith("- **P6 integrated startup CURRENT CLAIM"))
lines[at] += (
    " PARALLELCLAIM IMAGEhelper-generation readiness SOURCE3+NEWtest1 ROOT/p6_helper_runtime, "
    "preflight9708be4b/Brain854c AMEND6/SIfef0 SI6A/Linux3991AMEND6. Exactsupervisor.py/supervisor_image.py/"
    "brain_spawn_helper.py+NEWtest_brain_helper_barrier.py only; actualprivateownedFD4 producerafterstartupcleanup+"
    "protectedlisten ->currentlivehelpergenerationconsumerbeforeattestd/runners; invalidation+boundeddependentteardown, "
    "SSHindependent. ExistingFD3/closedroles/clock/login/HUMAN/CallRun6/grants/P5/source2IR15/oldfixtureleases "
    "untouched; no modelselection/default/sourceprojection. Rootownsdocs/Git/native; workeroldtests/MF/gatesforbidden."
)
row = (
    "| P6 IMAGE helper generation readiness barrier | ROOT01a187fc / p6_helper_runtime / win-naji; SAMEPR48 | "
    "CLAIMED beforeSource: preflight9708be4b, Brain854cAMEND6/SIfef0SI6A/Linux3991AMEND6. SOURCE3 "
    "deploy/router/{supervisor.py,supervisor_image.py,brain_spawn_helper.py}+NEWtest_brain_helper_barrier.py only. "
    "ActualownedprivateFD4 marker+EOF aftercleanup/listen; currentliveChildgeneration+protectedendpoint before "
    "attestd/runners, revoke/reap onhelperloss, SSHresponsive. ExistingFD3/defaultVPS/Core behavior/limits/authority "
    "held; no HUMANselection/coordinate caller/CLK/P0/account/charter/SI9/SAFEBOX/Claude5 edits. "
    "SOURCE/static/nativeUNRUN; ROOT finalnative/review/gates/merge remainrequired. |"
)
assert not any(line.startswith("| P6 IMAGE helper generation readiness barrier |") for line in lines)
at = next(i for i, line in enumerate(lines) if line.startswith("| P6 IR15 actual Core startup orphan recovery |"))
lines.insert(at + 1, row)
at = next(i for i, line in enumerate(lines) if line.startswith("- 2026-10-30 (ROOT الحالي):"))
lines[at] += " بدأ بالتوازي ربط جاهزية المساعد الفعلية ببدء العقول وإيقاف توابع جيله عند فقدانه؛ لا يغيّر اختيارات الإنسان أو صلاحيات التداول."
assert path.read_bytes() == original
path.write_text("\n".join(lines) + "\n", encoding="utf-8", newline="\n")
for args in (
    ["git", "add", "docs/HANDOFF.md"],
    ["git", "commit", "-m", "docs(p6): claim real IMAGE helper-generation readiness dependency"],
    ["git", "push", "origin", "claude/p6-attestd-runkinds"],
):
    subprocess.run(args, cwd=repo, check=True)
