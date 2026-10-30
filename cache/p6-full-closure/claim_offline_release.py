import pathlib
import subprocess

root = pathlib.Path("C:/Users/NSDAA/CRYPTO")
repo = root / ".claude/worktrees/wf_9d669769-6a3-9"
path = repo / "docs/HANDOFF.md"
lines = path.read_text(encoding="utf-8").splitlines()
ix = next(i for i,line in enumerate(lines) if line.startswith("- **P6 integrated startup CURRENT CLAIM"))
lines[ix] += " BEFORECODE narrow signedowner lease ONLY NEW tests/unit/deploy/test_brain_offline_release.py: actualnativeX86ROOT offlinevenv/full signedloader+installedruntimeidentity using frozenactualSafeBoxsource/MANIFEST and exact4lockedx86wheelDATA. TestfixturepublicRFCkeyonly; existingproductionloader/runtime/policy frozen, no producttarget/x86L10expansion. Ordinarynonrootnegativeguards and explicitstandalonerootcase, ROOTowns nativeharness ROmount of ownqualifiedwheelDATA. No ARMexecution/emulation, credentialread/providercall/network/productdeployment. Originalrecovery26runtime_buildUNRUN retained; newactualfull-loadacceptanceonlywhenexecuted/sourcebound. Missingfactory/charter/account/SI9stillOPEN."
first = next(i for i,line in enumerate(lines) if line.startswith("- 2026-10-30:"))
lines[first] = "- 2026-10-30: بدأ فحصLinuxلإيصال الحفظ الجديد. يُستكمل شاهد بناء بيئةSAFEBOXمن الحزم المقفلة داخلLinuxالتطوير، لمعالجة دين فحص الإصدار الكامل؛ هذا لا يحل محل قبولARMعلى الراوتر أو ربط مصادر التشغيل الفعلية."
row = "| P6 full offline SafeBox release runtime qualification | ROOT01a187fc / win-naji; signedowner test-only | CLAIM beforecode newtest_brain_offline_release.py ONLY, actualnativeX86ROOT own controlled subtree+4lockedx86wheelDATA/frozenactualpackage/syntheticpublicRFCsignature. No sourceguard changes, no ARM/production acceptance; historicalrecovery26 remainsruntime_buildUNRUN. Newroot/full-loadnativeUNRUN. |"
assert not any(line.startswith("| P6 full offline SafeBox release runtime qualification |") for line in lines)
ix = next(i for i,line in enumerate(lines) if line.startswith("| P6 SI6A durable attestation producer and client |"))
lines.insert(ix+1, row)
path.write_text("\n".join(lines)+"\n", encoding="utf-8", newline="\n")
for args in (("add", "docs/HANDOFF.md"), ("commit", "-m", "docs(p6): claim actual offline release runtime qualification"), ("push", "origin", "claude/p6-attestd-runkinds")):
    subprocess.run(["git", *args], cwd=repo, check=True)
