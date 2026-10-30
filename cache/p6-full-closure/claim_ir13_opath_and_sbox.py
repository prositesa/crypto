from pathlib import Path
import hashlib
import json
import subprocess

root = Path("C:/Users/NSDAA/CRYPTO")
repo = root / ".claude/worktrees/wf_9d669769-6a3-9"
base = root / ".cache/p6-full-closure/installed-projection-v1/router-clock-domain/ir13-guard"
result = json.loads((base / "native-baseline/P6-IR13-GUARDED-BASELINE-4f2-result.json").read_text(encoding="utf-8"))
assert result["exit"] == 1 and not result["qualified"] and result["after"] == []
assert result["summary"]["steps"]["pytest-B"]["report"]["outcomes"] == {"failed": 1}
log = (base / "native-baseline/P6-IR13-GUARDED-BASELINE-4f2.log").read_text(encoding="utf-8")
assert result["log_sha256"] == "15fc85dd6a80dee26d051e6356b3b0e9d9f695b344c70bd11261243cfe16e74a"
reports = [json.loads(line) for line in log.splitlines() if line.startswith('{"after":') and '"namespace_directory":' in line]
assert len(reports) == 1
observed = reports[0]
assert observed["uid"] == observed["euid"] == 1000
assert observed["protected"] == observed["protected_after"] == {"dumpable": 0, "umask": 63, "core": [0, 0]}
assert observed["namespace_directory"] == {"owner": 0, "mode": 329, "readonly_errno": 13}
assert observed["before"]["core"] == observed["before"]["image"] and "domain" in observed["before"]["core"]
assert observed["after"] == {"core": {"refused": "InstallationUnavailableError"}, "image": {"refused": "InstallationHeldError"}}
(base / "baseline-causal-proof.json").write_text(json.dumps({"original_RED_preserved": True, "qualified": False, "causal_preconditions_all_observed": True, "raw_sha256": result["log_sha256"], "head": result["head"], "archive": result["archive_sha256"], "observed": observed, "no_Core_UID1001_or_target_P0_claim": True}, indent=2) + "\n", encoding="utf-8", newline="\n")
paths = ["src/trader/sys/service/brain_installation.py", "deploy/router/brain_startup_coordinator.py"]
(base / "production-repair-ownership.json").write_text(json.dumps({"owner": "ROOT01a187fc/win-naji", "paths": paths, "scope": "ONLY _clock_domain ns directory open flags|os.O_PATH; preserve all other functions, constants, process/proc descriptors, guard, custody/openat2/fstatfs/identity/mount/read protections and all test bytes. No fallback.", "before": {name: hashlib.sha256((repo / name).read_bytes()).hexdigest() for name in paths}, "causal_raw": result["log_sha256"]}, indent=2) + "\n", encoding="utf-8", newline="\n")
source_row = "| P6 real account context and per-account HOME |"
for checkout, prefix in ((repo, "- **P6 integrated startup CURRENT CLAIM"), (root, "- **Phase 6 CURRENT FULL CLOSURE")):
    path = checkout / "docs/HANDOFF.md"
    original = path.read_bytes()
    lines = original.decode("utf-8").splitlines()
    i = next(i for i, line in enumerate(lines) if line.startswith(prefix))
    lines[i] += " ActualIR13baseline4f231/1950/ZIP743aa561 B1FAIL/raw15fc85dd provesguardedUID1000/non-dumpable0/umask077/core0/rootns0511/EACCES thenbothclockreadersHELD, allpreconditionspassed; originalREDqualifiedfalse preserved. ROOT claims minimal clock2 _clock_domain namespace descriptor flags|O_PATH ONLY; allguards/oldtests unchanged. Signedworker nowreleased reservedSAFE_BOXaccountsource4, disjointfromRootIR13; accountLOGINexact12/stagingclarificationcache retained."
    i = next(i for i, line in enumerate(lines) if line.startswith("| P6 IR13 guarded Core clock |"))
    lines[i] = "| P6 IR13 guarded Core clock | ROOT01a187fc / win-naji; test34ea79a7 frozen | Actualbaseline4f231/1950/ZIP743aa561 B1FAIL/raw15fc85dd (RED/qualifiedfalse) afteractualguard0/077/core0/nonroot1000/rootns0511/EACCES, preguardCore+IMAGEsameclock andpostguardbothHELD, parentunchanged. ROOTproductionlease ONLY clock2 _clock_domain ns flags|O_PATH; otherAST/constant/protection/guards/testbytes held. RepairnativeUNRUN, IR13OPEN; no target/P0/UID1001acceptance. |"
    i = next(i for i, line in enumerate(lines) if line.startswith(source_row))
    lines[i] = lines[i].replace("signedworker afterIR13", "signedworker / IR13repair ROOT").replace("reserved afterIR13", "nowreleased afterIR13testhandoff")
    i = next(i for i, line in enumerate(lines) if line.startswith("- 2026-10-30 (ROOT الحالي):"))
    lines[i] = "- 2026-10-30 (ROOT الحالي): ثبت فشل قراءة الساعة بعد حمايةCoreداخل طفلLinuxحقيقي وحُفظ؛ يبدأ إصلاحO_PATHدونتخفيفالحماية. ثلاثة مسارات برمجية تربط السياق المحمي وHOMEلكل حساب وattestdبملفات منفصلة. فحص الراوتر السابق لم يبدألانشغالالقفل؛ السادسة كاملة مفتوحة."
    assert path.read_bytes() == original
    path.write_text("\n".join(lines) + "\n", encoding="utf-8", newline="\n")
    branch = "claude/p6-attestd-runkinds" if checkout == repo else "main"
    for command in (["git", "add", "docs/HANDOFF.md"], ["git", "commit", "-m", "docs(p6): preserve real guarded clock failure and release exact repairs"], ["git", "push", "origin", branch]):
        subprocess.run(command, cwd=checkout, check=True)
