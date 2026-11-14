"""Record the zero-test infrastructure failure and the paired host-path remedy."""
from pathlib import Path
from datetime import datetime, timezone
import hashlib
import os
import subprocess

R = Path("C:/Users/NSDAA/CRYPTO")
W = R / ".claude/worktrees/wf_716d3a0b-6d1-1"
C = R / ".cache/p6-full-closure/native-execution-prerequisites-20261107/native-paper-entry-preflight-v1/nonempty-recovery-v1/s0b-replay-index-v1/work-lifetime-refusal-v1/market-child/expiry-outcome/prewrite-stale-repair-v1/clock-publication-remedy-v1"
N = Path("\\\\?\\" + str(C / "DIAG-NATIVE-GRANT-AH-R17H-A"))
for name, expected in [
    ("ROOT_INFRA_ACTUAL_RESULT.json", "a17c8615ffa2861dafe2cd8ebce061fb8b5fe57749d33c8df995a219207fbbbd"),
    ("DOCKER_HOST_INTERPRETER_PAIRED_PROOF.json", "807fc26fdae518feff1b0b5709233f233b0e01cada385a0e2fae006eb0847fb7"),
]:
    assert hashlib.sha256((N / name).read_bytes()).hexdigest() == expected
updates = []
for root in (W, R):
    p = root / "docs/HANDOFF.md"
    before = p.read_bytes()
    lines = before.decode("utf-8").splitlines()
    idx = next(i for i, s in enumerate(lines) if s.startswith("ANSWER ") and "Phase5 OPEN samePR181 RootCodex01a1d35d/win-naji." in s)
    old = lines[idx]
    start = old.index("NEXT actual governedLinuxA")
    end = old.index("HistoricalPG35", start)
    lines[idx] = old[:start] + (
        "ActualDIAG-NATIVE-GRANT-AH-R17H-A TERMINAL INFRARED3 beforeANYpytest, archiveda17c8615/845receipt3f971/source2591metadata2590RAWheld/CLEAN, 0testbodies/no report or inventedoutcomes. "
        "Rootorchestrationwronghost .venvPython deniedDockerpipe; _image_exists swallowednonzero and attemptedbuild, thenbuildxlockAccessDenied. "
        "Pairedsamecwd/env/argvproof807fc26f: AGENTS C:/Python314/python.exe Dockerimageinspect0/b04f0459, .venvpython1/pipeDenied; bothHOST3.14.6, notcontainerpolicy. Imagec4c2alreadyexists; no source/image/locks/packages/gate/env/ACL/HOME/credentials changes. "
        "Nextretry ONLYneverexecutedmandatoryAH underNEWDIAG-NATIVE-GRANT-AH-R17I-A usingC:/Python314host, samefrozencdae/72d4/2dirs; metadataRootrecovery, notRUNNINGyet. "
        "Original1185 remainsREDimpactmap despiteactualstatic9tool0; union19staysblockeduntilrealAH0+static0 additivequalification, no Mypy/54replay. "
    ) + old[end:]
    for i, value in enumerate(lines):
        if value.startswith("| P5 Native-owned PAPER quote consumer |"):
            lines[i] = "| P5 Native-owned PAPER quote consumer | RootCodex01a1d35d / recovery_source retrymetadata / win-naji; PR181 | Actualstrict9/staticPASS/cdae;1185impactmapRED forhardeningomission. AH_HattemptINFRARED3/a17c beforeANYtest/CLEANallsource. Paired807f identifies wrong .venvhostDockeraccess; AGENTS C:/Python314 host seesexactexistingimage. RetryAH_I native2dirs thenrealqualification+new19, no source/gate/env/configchanges. |"
        if value.startswith("| Phase 5 full closure |"):
            lines[i] = "| Phase 5 full closure | RootCodex01a1d35d / win-naji; PR181 | OPEN. Source9cdae strict9/statictool0; requiredactualAH attemptH infraRED3 beforetests/a17c. Hostinterpreterremedy807f validated; retryI thennew19. OriginalEngine54PASS/allsourcefailures retained. Default/full17exits/gates/ARM/review/merges/release-deploy OPEN. |"
    updates.append((p, before, ("\n".join(lines) + "\n").encode("utf-8")))
    p = root / "docs/evidence/phase-5/report.md"
    before = p.read_bytes()
    text = before.decode("utf-8")
    marker = "التالي تشغيل العمارة والتحصين صراحة علىLinuxA، ثم ربط دليلهما الفعلي بالفحص الثابت؛"
    assert marker in text
    replacement = (
        "محاولة تشغيل العمارة والتحصين AH_H انتهت بفشل بنيةتحتية قبل أي اختبار (a17c8615، خروج3، إيصالCLEAN وتطابقالمصدر). "
        "استخدم المنسق مسار .venv غير المناسب لتشغيلDocker؛ أثبتت مقارنة فعلية807fc26f أن مسار C:/Python314 المعتمد يصل إلى نفس صورة الاختبار الموجودة، بينما .venv يرفضDockerAPI. "
        "المساران علىالمضيف3.14.6؛ لا خلط مع نسخةLinux المطلوبة. لا تغيير للكود أو الصورة أو الحزم أو حدودالاختبار أو ملفاتالصلاحيات والإعدادات. "
        "التالي إعادة العمارة والتحصين اللذين لمينفذا تحتAH_I بالمشغل الصحيح، ثم ربط دليلهما الفعلي بالفحص الثابت؛"
    )
    updates.append((p, before, text.replace(marker, replacement, 1).encode("utf-8")))
for p, before, after in updates:
    assert p.read_bytes() == before
for p, before, after in updates:
    p.write_bytes(after)
environment = dict(os.environ, GIT_OPTIONAL_LOCKS="0")
for root in (W, R):
    subprocess.run(["git", "-c", "core.fsmonitor=false", "commit", "--only", "-m", "docs: preserve zero-test Docker failure and verified host remedy", "--", "docs/HANDOFF.md", "docs/evidence/phase-5/report.md"], cwd=root, env=environment, check=True)
    print("COMMIT", root, subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=root, text=True).strip())
