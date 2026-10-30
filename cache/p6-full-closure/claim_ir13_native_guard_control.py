from pathlib import Path
import hashlib
import json
import subprocess

root = Path("C:/Users/NSDAA/CRYPTO")
repo = root / ".claude/worktrees/wf_9d669769-6a3-9"
base = root / ".cache/p6-full-closure/installed-projection-v1/router-clock-domain"
for label, count in (("P6-CLOCK-ARCH-FIRST-82e", 4), ("P6-CLOCK-FIRST-82e", 143)):
    result = json.loads((base / "native-first" / (label + "-result.json")).read_text(encoding="utf-8"))
    assert result["qualified"] and result["summary"]["steps"]["pytest-B"]["report"]["outcomes"] == {"passed": count}
target = json.loads((base / "official-router-first/result.json").read_text(encoding="utf-8"))
assert target["exit"] == 3 and not target["qualified"] and target["source_before_after_held"]
claim = {
    "owner": "ROOT01a187fc / signedworker / win-naji", "finding": "IR13 guarded Core native clock composition",
    "write_paths": ["tests/unit/service/test_brain_guarded_clock.py"],
    "production_source_readonly_until_actual_baseline": {
        "src/trader/sys/service/brain_installation.py": "571251ee3b0b9207a3db7b16141e1920553094464ebc25c7bf03f8cddc6d7dc4",
        "deploy/router/brain_startup_coordinator.py": "caa55229c1c254d10e6aae400dc49a4a601731929815cd96fb1bcddce5d22c6b",
    },
    "test": "Actual isolated nonroot child: call real guard_process(); measure native PR_GET_DUMPABLE=0/umask077/RLIMIT_CORE(0,0); capture own ns uid/mode and actual O_RDONLY EACCES without changing protection; expect Core and IMAGE clock-domain measurement succeed. Initial implementation must fail causally; preserve report before minimal O_PATH directory change. No monkeypatch uid/protection/proc/backend; no skips.",
    "readonly": "all old tests/proc guards/other source; no pytest/native/Git/MF/docs by worker",
    "phase_ready": False,
}
(base / "ir13-test-ownership.json").write_text(json.dumps(claim, indent=2) + "\n", encoding="utf-8", newline="\n")
row = "| P6 IR13 guarded Core clock | ROOT01a187fc / signedworker / win-naji | OPEN. Source82ee clockB143/architectureB4 qualified but parity did not apply actual Core guard. Core main calls guard_process dumpable0; Linux5.6 makes ns rootowned0511, O_RDONLY ns dir canEACCES forCore1001. NewTEST-ONLY test_brain_guarded_clock.py claim; realnonrootguardedchild baseline first, no protection/fstatfs/openat2/custody relaxation. Production571251ee/caa55229 READONLY until actualcausalRED. |"
path = repo / "docs/HANDOFF.md"
original = path.read_bytes()
lines = original.decode("utf-8").splitlines()
i = next(i for i, line in enumerate(lines) if line.startswith("- **P6 integrated startup CURRENT CLAIM"))
lines[i] = "- **P6 integrated startup CURRENT CLAIM (ROOT01a187fc / win-naji):** Whole6 remains OPEN before7then8. PR48 source82ee79102/1949/ZIP5023dcd6: clockSOURCE4 staticREADY9276e91a; actualarchitectureB4PASS7a5dc798 andnewclock+affectedclosedcodecB143PASSfc71688e. ActualpriorlivecompositionB50PASScc7243f1 +architectureB4PASS921e on4df/1947/ZIPe5cb; SAMEreviewc902 closesIR01-12 at4df. NEW IR13 OPEN: realCore main hardensdumpable0, proc ns root0511 preventsO_RDONLYdirread; unguardedparity143doesnotqualifyprotectedCore. Signedworker TEST-ONLY newguardedchild claim, realnonroot guard/protection/custody/syscalls no mocks, baseline first; productionclock2readonlyuntilactualRED. Officialrouterfirst82ee attempted195 cases but exit3 INFRA/BUSY, nottests: authorizedPR52 pr52-arm-e0406d7d0-20261030T132845Z ownslock. Ownrunremoved andsourceZIPidentityheld; no lockbreak/targetacceptance. Actualmeasuredrouter5.6.3/aarch64NoTimeNSinventory retained. IR09/10 B34 andIR11 B18/IR12Root6+13 repairs qualified; original109P3F/slot8F10P/crash2F4P retained. Genuineperaccount HOME/STATUS/canary/logout/Core-context/privatehelperselector and IMAGEHUMANselections/helperbarrier/SI9vault/keyintake/STATE/publisher/approvedbaseline producers remainOPEN; readonlycontract audits ongoing. Current23fileARMcontext/programwheel/SBoxofflinepayload needsrefresh; fullauthoritativegates/mutations/integratedreview, nativeARMUID1001/1120/root/P0/RO/containers, verifiedmainmerge/release/deploy stillOPEN. PR48draft/unready/noauto-merge; no Kimi message fromthissession/otherclaims preserved. NEXT realIR13testbaseline->minimalrepair->affectedqualification thenofficialARM whenfree; implement genuineproducers underdisjointclaims. No deployment."
i = next(i for i, line in enumerate(lines) if line.startswith("| P6 parallel IMAGE installed-provider projection |"))
lines[i] = "| P6 parallel IMAGE installed-provider projection | ROOT01a187fc / signedworker / win-naji; PR48 | Clock82ee actualarchitectureB4PASS7a5d/newclock+affectedB143PASSfc716, sourceZIPimageheld; IR13 protectedCoreguard path uncovered, OPEN withnewactualtestclaim. OfficialARM195attempt exit3BUSY byPR52/no tests; sourceclean1949/pack1948(oneofficialrefusal), ownrunremoved/lockrespected, nottargetGREEN. Priorprojection112/IR11slot18/IR12Root6+13 retained; c902reviewclosesIR01-12 at4df only. Current23artifact, IMAGEselections/caller/helperbarrier/P0/fullruntime OPEN. |"
i = next(i for i, line in enumerate(lines) if line.startswith("| Phase 6 full closure ("))
lines[i] = "| Phase 6 full closure (ChatGPT provider and shared harness) | ROOT01a187fc / win-naji; PR48 source82ee79102 | Whole6 OPEN: liveB50+arch4, clockB143+arch4 actualboundedPASS; SAMEIR01-12closedreview, newIR13protectedCoreOPEN. ARM attemptINFRA_BUSY/no testacceptance. GenuineHOME/context/STATUS/IMAGEcaller/SI9/baseline producers, target/fullgates/mutations/review/merges/release/deploy remainOPEN. |"
assert not any(line.startswith("| P6 IR13 guarded Core clock |") for line in lines)
lines.insert(i + 1, row)
i = next(i for i, line in enumerate(lines) if line.startswith("- 2026-10-30 (ROOT الحالي):"))
lines[i] = "- 2026-10-30 (ROOT الحالي): نجح ربط التشغيل في50حالة، وإصلاح الساعة في143حالة ومعه أربعة فحوص معمارية. كشف المراجع حالة حمايةCoreوسنجربها فعليًا قبل الإصلاح. فحص الراوتر لم يبدأ لانشغاله بفحص5؛ قفله محفوظ. السادسة كاملة مفتوحة ثم٧ثم٨."
assert path.read_bytes() == original
path.write_text("\n".join(lines) + "\n", encoding="utf-8", newline="\n")
for command in (["git", "add", "docs/HANDOFF.md"], ["git", "commit", "-m", "docs(p6): preserve clock passes and claim guarded Core causal control"], ["git", "push", "origin", "claude/p6-attestd-runkinds"]):
    subprocess.run(command, cwd=repo, check=True)
head = subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=repo, encoding="utf-8").strip()
path = root / "docs/HANDOFF.md"
original = path.read_bytes()
main = original.decode("utf-8").splitlines()
i = next(i for i, line in enumerate(main) if line.startswith("- **Phase 6 CURRENT FULL CLOSURE"))
main[i] = next(line for line in lines if line.startswith("- **P6 integrated startup CURRENT CLAIM")).replace("- **P6 integrated startup CURRENT CLAIM", "- **Phase 6 CURRENT FULL CLOSURE", 1) + " Canonical pointer only PR48 " + head + "."
for prefix in ("| Phase 6 full closure (", "| P6 actual Core installed pin factory |", "| P6 actual runner startup control composition |", "| P6 parallel IMAGE installed-provider projection |", "| P6 IR13 guarded Core clock |"):
    value = next(line for line in lines if line.startswith(prefix))
    positions = [i for i, line in enumerate(main) if line.startswith(prefix)]
    if positions:
        assert len(positions) == 1
        main[positions[0]] = value
    else:
        i = next(i for i, line in enumerate(main) if line.startswith("| Phase 6 full closure ("))
        main.insert(i + 1, value)
i = next(i for i, line in enumerate(main) if line.startswith("- 2026-10-30 (ROOT الحالي):"))
main[i] = next(line for line in lines if line.startswith("- 2026-10-30 (ROOT الحالي):"))
assert path.read_bytes() == original
path.write_text("\n".join(main) + "\n", encoding="utf-8", newline="\n")
for command in (["git", "add", "docs/HANDOFF.md"], ["git", "commit", "-m", "docs(p6): synchronize guarded clock finding and actual target lock refusal"], ["git", "push", "origin", "main"]):
    subprocess.run(command, cwd=root, check=True)
memory = Path("C:/Users/NSDAA/.claude/projects/C--Users-NSDAA-CRYPTO/memory/project_pr-workflow.md")
original = memory.read_bytes()
mlines = original.decode("utf-8").splitlines()
i = next(i for i, line in enumerate(mlines) if line.startswith("CURRENT2026-10-30 user transfer:"))
mlines[i] = "CURRENT2026-10-30 user transfer: " + next(line for line in lines if line.startswith("- **P6 integrated startup CURRENT CLAIM")).split("):** ", 1)[1]
assert memory.read_bytes() == original
memory.write_text("\n".join(mlines) + "\n", encoding="utf-8", newline="\n")
print(head, flush=True)
