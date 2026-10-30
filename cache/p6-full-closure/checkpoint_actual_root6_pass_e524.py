from pathlib import Path
import json
import subprocess

root = Path("C:/Users/NSDAA/CRYPTO")
repo = root / ".claude/worktrees/wf_9d669769-6a3-9"
base = root / ".cache/p6-full-closure/installed-projection-v1/helper-generation-source-v1"
path_result = base / "root6-native-driver/P6-ROOT6-SOURCE4-e524/result.json"
result = json.loads(path_result.read_text(encoding="utf-8"))
assert result["state"] == "BOUNDED_X86_ROOT6_PASS_ONLY" and result["qualified"] and result["exit"] == 0
assert result["root4_pass"] and result["startup2_pass"] and result["resources_held"]
assert result["source_zip_manifest_before_after_held"] and result["owned_container_removed_immediately_before_host_hashes"]
assert result["matching_container_ids_after"] == [] and result["phase_ready"] is False
assert result["log_sha256"] == "0d4ac62923e742355e3cea5e2a327a44982c6e4ae6c3d57b5122f5395e16aeb7"
rootproof = result["root_state_proofs"][0]
startproof = result["startup_proofs"][0]
assert rootproof["status"] == "ROOT_STATE_PASS" and rootproof["controls"] == 4
assert startproof["status"] == "NATIVE_HELPER_STARTUP_PASS" and startproof["controls"] == 2
path = repo / "docs/HANDOFF.md"
original = path.read_bytes()
lines = original.decode("utf-8").splitlines()
for prefix in ("- **P6 integrated startup CURRENT CLAIM", "| P6 IMAGE helper generation readiness barrier |"):
    at = next(i for i, line in enumerate(lines) if line.startswith(prefix))
    lines[at] += (
        " ACTUALe524/2018/ZIPb5ea X86Root6PASS0d4ac629: originalRoot4sixASTheld/"
        "nativeRoot0/defaultcaps/realSafeDirectories+controlSocket nowbrain+brainSSH ADMITTED, "
        "VPS/CoreRoot0HELD(actualCoreheartbeat1001). ActualhelperRoot2 startup/sweep/protectedlisten/"
        "marker+EOF/currentlivepidfd/pipeclosedbeforeworker +typedrefusalnoACK/nosocket/noadmission PASS. "
        "RawRootPID14/children15-20 distinct/FDs/caps/reap/fixtures/protectedsrc/full2018+ZIP/image/"
        "OWNIDimmediatecleanup held; qualifiedboundedonly/phaseReadyfalse/notP0/fixedprodpath/releaseproof. "
        "IR16finaldispositionawaitsSAMEbatch+oldinput4repairqualification; no Root6replaywithoutchangedconcern."
    )
at = next(i for i, line in enumerate(lines) if line.startswith("- 2026-10-30 (ROOT الحالي):"))
lines[at] += (
    " نجحت ضوابطRootالستة الفعلية بعد الإصلاح: قبولBrainالصحيح وبقاء رفضCoreوالخادم، "
    "وجاهزية المساعد بعد التنظيف والاستماع. بقي إصلاح٤شواهد قديمة وفحصها والمراجعة والربط ومتطلبات المرحلة الكاملة."
)
assert path.read_bytes() == original
path.write_text("\n".join(lines) + "\n", encoding="utf-8", newline="\n")
for args in (
    ["git", "add", "docs/HANDOFF.md"],
    ["git", "commit", "-m", "docs(p6): preserve actual native Root state and helper startup controls"],
    ["git", "push", "origin", "claude/p6-attestd-runkinds"],
):
    subprocess.run(args, cwd=repo, check=True)
