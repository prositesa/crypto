from pathlib import Path
import hashlib
import json
import subprocess

root = Path("C:/Users/NSDAA/CRYPTO")
repo = root / ".claude/worktrees/wf_9d669769-6a3-9"
base = root / ".cache/p6-full-closure/account-custody-v1"
native = base / "cleanup-test-first/native-valid-fixture"
result = json.loads((native / "P6-CLEANUP-VALID-BASELINE-84d-result.json").read_text(encoding="utf-8"))
assert result["exit"] == 1 and not result["qualified"] and not result["after"]
assert result["log_sha256"] == "03346bc0e2f580446cbeb8810f043163c219937eec28cbfcb50b6fe3d79f7232"
raw = (native / "P6-CLEANUP-VALID-BASELINE-84d.log").read_text(encoding="utf-8")
assert "existing B cleanup was blocked by A's admission debt" in raw and "('SIGNIN_REFUSED', 'SIGNIN_REFUSED', None, [])" in raw
runtime = repo / "src/trader/agent/brain/runtime.py"
assert hashlib.sha256(runtime.read_bytes()).hexdigest() == "ae99c29801a90cb406f018d605b818f127cdae08f447760791f3c4a140f96469"
(base / "cleanup-test-first/valid-baseline-causal-proof.json").write_text(json.dumps({
    "state": "CAUSAL_RED_PRESERVED_NOT_GREEN", "qualified": False,
    "head": result["head"], "zip": result["archive_sha256"], "raw": result["log_sha256"],
    "preconditions": "Valid native account ids and B accepted valid code before debt, real A callback failure latches admission, A CANCEL delivered, foreign refs refused; B stays WAITING_USER then both lookup/cancel refuse and no B CANCEL",
    "fixture_first_failure_BB6e": "UNQUALIFIED remains separate preserved; not reused as causal proof",
}, indent=2) + "\n", encoding="utf-8", newline="\n")
repair = {"owner": "ROOT01a187fc / win-naji", "path": "src/trader/agent/brain/runtime.py", "before": "ae99c29801a90cb406f018d605b818f127cdae08f447760791f3c4a140f96469", "functions_only": ["BrainRuntime._open_signin", "BrainRuntime.signin_account", "BrainRuntime.signin_cancel"], "scope": "Internal cleanup-only availability bypass retains !closed, exact current runner/provider/session/pending-state binding. New start/code/invocation remain gated, debt never cleared. Lookup/cancel old owned session work despite admission debt; no record/canary/activation/credential authority expansion. All tests byteexact.", "causal_raw": result["log_sha256"]}
(base / "cleanup-test-first/runtime-repair-ownership.json").write_text(json.dumps(repair, indent=2) + "\n", encoding="utf-8", newline="\n")
image_claim = {
    "owner": "ROOT01a187fc / helperworker / win-naji",
    "paths": ["deploy/router/Dockerfile", "deploy/router/.dockerignore", "scripts/deploy/build_image_context.py", "tests/unit/deploy/test_entrypoint_static.py", "tests/unit/deploy/test_image_context.py"],
    "scope": "Add exact two already-delivered Root modules Home55fc/Probe91416 to closed image context. Preserve locked4ARM wheels and otherfiles. Home+Probe exactroot0:0/0555, coordinator2449 remains0644; assert explicit copies, no wildcard beyond existingwheelcopy. 17router->19router, fullclosed23->25; revise only directly affected expected allowlist/count fixtures and meaningful exactmode control. All unrelatedoldtestAST/constants/grants held, no image/native/ARMexecution byworker.",
    "Root_only": "ActualARMwheelDATA/contextartifact freshness, image build/release/deploy/target qualification; no passed oldscope replay",
}
(base / "image-context-ownership.json").write_text(json.dumps(image_claim, indent=2) + "\n", encoding="utf-8", newline="\n")
for checkout, prefix in ((repo, "- **P6 integrated startup CURRENT CLAIM"), (root, "- **Phase 6 CURRENT FULL CLOSURE")):
    path = checkout / "docs/HANDOFF.md"
    original = path.read_bytes()
    lines = original.decode("utf-8").splitlines()
    i = next(i for i, line in enumerate(lines) if line.startswith(prefix))
    lines[i] += " Actualvalidcleanupbaseline84d/1959/ZIP2647f7dc B1FAIL03346bc0 confirmsAretirementdebtblocksBlookup/cancel/noCANCEL afterallpreconditions; originalRED/qualifiedfalse andearlierfixtureBB6eUNQUALIFIEDheld. ROOTleases runtime3methods onlycleanupGate bypass whileclosed/currentrunner/provider/session/state checks andadmissiondebt stay. Newimage-context5filehelperclaim addsONLYdeliveredHome/Probe explicit0555/coor0644, router17->19/fullcontext23->25; no newwheel/cap/budget. Source/native repair+actualartifactpending."
    i = next(i for i, line in enumerate(lines) if line.startswith("| P6 cross-provider context cleanup |"))
    lines[i] = "| P6 cross-provider context cleanup | ROOT01a187fc / win-naji | Actualvalid84d/1959/ZIP2647 B1FAIL03346bc0 afterallprerequisites: A actualretirefailure/debt andCANCEL, B validcodebeforedebt/WAITING_USER thenlookup+cancelSIGNIN_REFUSED/noCANCEL. CausalREDpreservedqualifiedfalse; BB6efixturefailureseparateUNQUAL. ROOTleaseONLYruntime._open_signin/signin_account/signin_cancel cleanupboundbypass, !closed/currentrunner/provider/session/state/admissionanddebt retained. Test898aheld; repairnativeUNRUN. |"
    row = "| P6 actual Root module image context | ROOT01a187fc / helperworker / win-naji | CLAIM image-context-ownership.json source5files: exactHome55fc+Probe91416 explicitRoot0555/coor2449 remains0644; closed17router->19/full23->25 includingunchanged4lockedARMwheels+lock+inventory. No wildcard/package/cap/HUMANlimit change. Static/newaffectedcontext checks andactualartifact refresh pending, no ARMexecution/imagebuild/deploy claim. |"
    if not any(line.startswith("| P6 actual Root module image context |") for line in lines):
        i = next(i for i, line in enumerate(lines) if line.startswith("| Phase 6 full closure ("))
        lines.insert(i + 1, row)
    i = next(i for i, line in enumerate(lines) if line.startswith("- 2026-10-30 (ROOT الحالي):"))
    lines[i] = "- 2026-10-30 (ROOT الحالي): الشاهد المصحح أثبت أن فشل تنظيفإذنمزودAيعطّلإلغاءجلسةB؛ يبدأ إصلاحمسارالإلغاءفقطمع بقاءالقبولموقوفًا. المصدرالجديدلمصانعCoreوRootوattestdجاهزلفحصهالأول، ويُضافملفاRootللصورةبوضعهماالمطلوب. السادسة كاملة مفتوحة."
    assert path.read_bytes() == original
    path.write_text("\n".join(lines) + "\n", encoding="utf-8", newline="\n")
    branch = "claude/p6-attestd-runkinds" if checkout == repo else "main"
    for command in (["git", "add", "docs/HANDOFF.md"], ["git", "commit", "-m", "docs(p6): claim verified cross-provider cleanup repair and exact image inputs"], ["git", "push", "origin", branch]):
        subprocess.run(command, cwd=checkout, check=True)
