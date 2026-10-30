from pathlib import Path
import json
import subprocess

root = Path("C:/Users/NSDAA/CRYPTO")
repo = root / ".claude/worktrees/wf_9d669769-6a3-9"
result_path = root / ".cache/p6-full-closure/account-custody-v1/clock-probe-root-first/failed-peer-diagnostic-owned-slots-v1/P6-ROOT-CLOCK-PEER-DIAG-934-SLOT/result.json"
result = json.loads(result_path.read_text(encoding="utf-8"))
assert result["state"] == "DIAGNOSTIC_CAPTURED_HELD_NOT_ACCEPTANCE"
assert result["diagnostic_complete"] and result["qualified"] is False and result["exit"] == 1
assert result["log_sha256"] == "875936724028388b100d5941657625784f48c5267b66ac455f33ffab435b8e9e"
contexts = result["diagnostics"][0]["contexts"]
assert len(contexts) == 2 and contexts[0]["exception_class"] == "ClockProbeHeldError"
assert contexts[1]["exception_class"] == "PermissionError" and contexts[1]["errno"] == 13
assert contexts[1]["frames"][-1] == {
    "function": "_clock_link_fd", "line": 464,
    "source": "/usr/local/lib/trader-vps/brain_startup_coordinator.py",
}
final = result["diagnostic_final_reports"][0]
assert final["cleanup_complete"] and final["source_identity_held"] and final["protected_identity_held"]
assert final["root_identity_held"] and final["fd_identity_held"] and final["original_exception_reraised"]
path = repo / "docs/HANDOFF.md"
original = path.read_bytes()
lines = original.decode("utf-8").splitlines()
at = next(i for i, line in enumerate(lines) if line.startswith("- **P6 integrated startup CURRENT CLAIM"))
lines[at] += (
    " ACTUALfailedpeerdiagnostic934/2017/ZIP18f/raw87593672 capturedoriginalHELD/exit1/qualifiedfalse, "
    "actualPermissionError errno13 fromprotectedcoordinator2449:_clock_link_fd464 empty-pathreadlinkat "
    "via_clock_features625/Probe.snapshot310/observe_peer359. Heldprocnamespacefeaturelink accessisdenied "
    "underobservedRoot0/defaulta804caps/actualUID1120peer; exactcap/LSM/dumpablecauseNOTproved. "
    "AllsourceZIP/protectedcopies/RootPID+caps/FD/children/abstractsocket/nativecleanup/OWNIDslotcleanupheld. "
    "No errno->ENOENT/kernel-global fallback/cap/dumpable/sourceguardchange. OriginalCLOCK3b557 and"
    "negative2PASS retained/no replay; nativeRootpeerpositive/targetP0stillOPEN. "
    "IR16currentindependentreport17dd/qualification7d1 confirmsd251causalRootstate2FAIL2denyPASS; repair66fdactive."
)
at = next(i for i, line in enumerate(lines) if line.startswith("| P6 native peer CLOCK and Frozen boundary |"))
lines[at] = (
    "| P6 native peer CLOCK and Frozen boundary | ROOT01a187fc / win-naji | "
    "CurrentProto13field/Root0peer/nonce/proc+nsanchors source9141/55fc/2449 unchanged. "
    "OriginalRoot3e282 positiveHELD+negative2PASSb557 retainedRED. "
    "ActualfailedpeerONLY diagnostic934/2017/ZIP18f raw87593672/completeTRUE/qualifiedFALSE: PermissionError "
    "errno13 at protectedcoordinator_clock_link_fd464(readlinkheldprocns) via_features625/Probe.snapshot310/"
    "observe359; originalClockProbeHeldError reraised. ActualRoot0/defaulta804caps and actualUID1120peer/"
    "sourceZIP/protectedcopy/FD/reap/abstractsocket/ownedcontainercleanup held. "
    "No exactcap/dumpable/LSM attribution orguardweakening/kernel-globalfallback/negative2replay. "
    "CurrentRootpeerpositive/RouterRootdispatcher/P0 remainsOPEN; diagnosticcompletion isnotacceptance. |"
)
at = next(i for i, line in enumerate(lines) if line.startswith("- 2026-10-30 (ROOT الحالي):"))
lines[at] += " حُدد موضع رفضCLOCK فعليًا: خطأصلاحية١٣عندقراءةرابطnamespaceللعملية؛ بقي الحارس رافضًا دون تخفيف صلاحياته، وقبولRootعلىالهدف ما زال باقيًا."
assert path.read_bytes() == original
path.write_text("\n".join(lines) + "\n", encoding="utf-8", newline="\n")
for args in (
    ["git", "add", "docs/HANDOFF.md"],
    ["git", "commit", "-m", "docs(p6): preserve actual failed-peer errno without weakening native clock guard"],
    ["git", "push", "origin", "claude/p6-attestd-runkinds"],
):
    subprocess.run(args, cwd=repo, check=True)
