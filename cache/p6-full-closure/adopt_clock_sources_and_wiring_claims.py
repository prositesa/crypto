from pathlib import Path
import hashlib
import json
import subprocess

root = Path("C:/Users/NSDAA/CRYPTO")
repo = root / ".claude/worktrees/wf_9d669769-6a3-9"
base = root / ".cache/p6-full-closure/account-custody-v1"
packets = (
    ("clock-probe-v2/ready-static.json", "024c235f9e91fb6a61ccbce7fe2ba06c00f072a14c99bc9a8a506d40924724ec", "source"),
    ("helper-clock/ready-static.json", "32346dda768e4157d87140b7d5e72fb08982ed4e522a6efb3cbe71cbbe93aee0", "source_sha256"),
)
pins = {}
for name, pin, key in packets:
    path = base / name
    assert hashlib.sha256(path.read_bytes()).hexdigest() == pin
    packet = json.loads(path.read_text(encoding="utf-8"))
    for filename, value in packet[key].items():
        digest = value if isinstance(value, str) else value["sha256"]
        assert hashlib.sha256((repo / filename).read_bytes()).hexdigest() == digest, filename
        pins[filename] = digest
assert len(pins) == 6
claim = {
    "owner": "ROOT01a187fc / win-naji",
    "core_source_ROOT": ["src/trader/sys/service/brain.py", "src/trader/sys/service/brain_admin.py"],
    "core_test_coreworker": ["tests/unit/service/test_brain_account_production.py"],
    "IMAGE_factory_helperworker": ["deploy/router/brain_root_policy.py", "deploy/router/brain_startup.py", "tests/unit/deploy/test_brain_account_composition.py"],
    "scope": "Core mandatory actual ContextPublisher+nativeidentity+sameClock in soleproductionfactory, real Admin journaled sign-in publish before relay/mint-tip/currentrunner andcleanup beforetypeddebtreply. IMAGE RootPolicy.production_from_paths concrete same-loaded Home AccountHomes +ClockProbe adapter, no caller namespace/verified flags; brain_startup actualhelper path usesproductionfactory, inventoryfrom_paths remainsVERSIONonly. Missingactualprotectedartifactor nativeowner HELD, no dummynamespace.",
    "readonly": "No clockprobe/coordinator/Runtime/existingtests edits by wiring workers. Root modifies Docker/context/MF/grants. Source/static/native/target debt remains explicit.",
}
(base / "production-wiring-ownership.json").write_text(json.dumps(claim, indent=2) + "\n", encoding="utf-8", newline="\n")
(base / "clock-root-source-adoption.json").write_text(json.dumps({"source": pins, "new_unit_cases": 62, "static": "GREEN", "native": "UNRUN", "producer": "Root actual peer probe, not SAFEBOX ctypes"}, indent=2) + "\n", encoding="utf-8", newline="\n")
path = repo / "docs/HANDOFF.md"
original = path.read_bytes()
lines = original.decode("utf-8").splitlines()
i = next(i for i, line in enumerate(lines) if line.startswith("- **P6 integrated startup CURRENT CLAIM"))
lines[i] += " CLOCKROOT6 nowadopted probe91416e3f/newtestff3e658a +home55fcccbc/policya52790ed/helper2404dc3c/test947e0f8d, strictstaticGREEN; new62unitcases/nativeRoot3UNRUN. SourceportimplementsnativePeerStamp anddistinctmetadata-onlyreply, noRootcap/CLIcapacity/publicschema/TW2change. ROOTwiringclaim production-wiring-ownership.json: RootCore2+newtestcoreworker, helperworker concreteIMAGEproductionfactory/pinnedClockProbe/same-loadedHome+brain_startup2+newcompositiontest. RootCtxglue2currentlyWIPnotaccepted; firstnativeaccount139/23/9/Root14 remainsqualifiedec136. SourceClock6 firstnativepending."
row1 = "| P6 Core actual account production wiring | ROOT01a187fc source2; coreworker test1 / win-naji | CLAIM production-wiring-ownership.json: brain.py/brain_admin.py actualsameClock+Journal ContextPublisher/nativeidentity andLogin beforeR7relay; cleanupthen typeddebtrefusal. NEWtest_brain_account_production.py workeronly; RootsourceWIP, static/nativeUNRUN. No actualCore1001/mount/P0 claim. |"
row2 = "| P6 IMAGE actual account production wiring | ROOT01a187fc / helperworker / win-naji | CLAIM root_policy.py+brain_startup.py+NEWtest_brain_account_composition.py. Concrete protected ClockProbe+same-loaded Home AccountHomes adapter inproduction_from_paths, actualhelper startupconsumer; inventoryfrom_paths keepsVERSIONscope. Missingactualartifact/nativeownerHELD, no callerDIflags. Docker/context/mount/rootgrants ROOT. Source/static/nativeUNRUN. |"
for row in (row1, row2):
    prefix = row.split("|", 2)[0] + "|" + row.split("|", 2)[1] + "|"
    assert not any(line.startswith(prefix) for line in lines)
    i = next(i for i, line in enumerate(lines) if line.startswith("| Phase 6 full closure ("))
    lines.insert(i + 1, row)
i = next(i for i, line in enumerate(lines) if line.startswith("| P6 native peer CLOCK and Frozen boundary |"))
lines[i] = "| P6 native peer CLOCK and Frozen boundary | ROOT01a187fc / three workers / win-naji | SOURCE Root6 adopted probe9141/home55fc/policya527/helper2404/testff3+947e; strictstaticGREEN/newunit62+Root3UNRUN. SBOXpureDATAidentity/helpercodec5 stillWIP; actualRoot/Core/attestd factory wiring active. Current-domain equality/rootnativepeer/fixed13fieldnonce+anchors; cachedpostconnect<=frame/no nestedRPC; no publicschema/TW2/CLIworkers/cap increase. Numericbeforepidfdrace explicitly notfullconnect-timebirthclaim. |"
i = next(i for i, line in enumerate(lines) if line.startswith("- 2026-10-30 (ROOT الحالي):"))
lines[i] += " مصدر قياسRootوالرد المحدود محفوظ، وفحصه التالي؛ يجري توصيل المصانع الإنتاجية الفعلية."
assert path.read_bytes() == original
path.write_text("\n".join(lines) + "\n", encoding="utf-8", newline="\n")
for command in (["git", "add", *pins, "docs/HANDOFF.md"], ["git", "commit", "-m", "feat(p6): observe peer clock through the bounded root metadata channel"], ["git", "push", "origin", "claude/p6-attestd-runkinds"]):
    subprocess.run(command, cwd=repo, check=True)
source_lines = path.read_text(encoding="utf-8").splitlines()
path = root / "docs/HANDOFF.md"
original = path.read_bytes()
main = original.decode("utf-8").splitlines()
i = next(i for i, line in enumerate(main) if line.startswith("- **Phase 6 CURRENT FULL CLOSURE"))
value = next(line for line in source_lines if line.startswith("- **P6 integrated startup CURRENT CLAIM"))
main[i] = value.replace("- **P6 integrated startup CURRENT CLAIM", "- **Phase 6 CURRENT FULL CLOSURE", 1) + " Canonical pointer only PR48."
prefixes = ("| Phase 6 full closure (", "| P6 real account context and per-account HOME |", "| P6 native peer CLOCK and Frozen boundary |", "| P6 cross-provider context cleanup |", "| P6 IR13 guarded Core clock |", "| P6 Core actual account production wiring |", "| P6 IMAGE actual account production wiring |")
for prefix in prefixes:
    value = next(line for line in source_lines if line.startswith(prefix))
    indexes = [i for i, line in enumerate(main) if line.startswith(prefix)]
    if indexes:
        assert len(indexes) == 1
        main[indexes[0]] = value
    else:
        i = next(i for i, line in enumerate(main) if line.startswith("| Phase 6 full closure ("))
        main.insert(i + 1, value)
i = next(i for i, line in enumerate(main) if line.startswith("- 2026-10-30 (ROOT الحالي):"))
main[i] = next(line for line in source_lines if line.startswith("- 2026-10-30 (ROOT الحالي):"))
assert path.read_bytes() == original
path.write_text("\n".join(main) + "\n", encoding="utf-8", newline="\n")
for command in (["git", "add", "docs/HANDOFF.md"], ["git", "commit", "-m", "docs(p6): synchronize real account proof and actual production wiring claims"], ["git", "push", "origin", "main"]):
    subprocess.run(command, cwd=root, check=True)
memory = Path("C:/Users/NSDAA/.claude/projects/C--Users-NSDAA-CRYPTO/memory/project_pr-workflow.md")
original = memory.read_bytes()
mlines = original.decode("utf-8").splitlines()
i = next(i for i, line in enumerate(mlines) if line.startswith("CURRENT2026-10-30 user transfer:"))
mlines[i] = "CURRENT2026-10-30 user transfer: " + next(line for line in source_lines if line.startswith("- **P6 integrated startup CURRENT CLAIM")).split("):** ", 1)[1]
assert memory.read_bytes() == original
memory.write_text("\n".join(mlines) + "\n", encoding="utf-8", newline="\n")
