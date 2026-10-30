import json
import pathlib
import subprocess
import sys

sys.stdout.reconfigure(encoding="utf-8")
ROOT = pathlib.Path("C:/Users/NSDAA/CRYPTO")
PR48 = ROOT / ".claude/worktrees/wf_9d669769-6a3-9"

def git(repo, *args):
    result = subprocess.run(["git", "-C", str(repo), *args], check=True, capture_output=True, text=True, encoding="utf-8")
    print(result.stdout, end="")
    print(result.stderr, end="")
    return result.stdout.strip()

proof = "Actual native B320PASS0other on b4e005c09cea9eb1fcbbb6d1d35d7d1a384c06c9 /1734/ZIP6bbd22a72ff9a619178bac86f33890900574f6fd3104d37dabe4be1ed0483c53, raw1b7abff0f24d9ac23de6ca080dffc68d55ffb29847362518ccd9d0f9c9f542b8; allsource/ZIP/imageb04/Python3.14.8 held. Scope newrunner/IMAGEstartup63 + previouslyfailedMANIFEST1 + affectedarchitecture/process/import/receivercontrols; no oldwholegate replay. Evidence .cache/p6-full-closure/runner-startup-v1/native-first/P6-RUNNER-STARTUP-FIRST-b4e-result.json."
pending = "SI6A pairedproducer/client4 staticREADY54/nativeUNRUN (ready-static at sbox-attest-producer-v1); actualSI5PR49 source060b76312 remainsOPEN, no handlerintegration accepted. Coreagent owns ONLY new scripts/deploy/build_image_context.py and tests/unit/deploy/test_image_context.py, ARMproducttarget actualrm.Target(cp314,manylinux_2_41_aarch64); x86 wheels are separatedevelopmentDATA, noL10targetexpansion. ROOT retainsDockerfile/allowlist/MANIFEST/grants/Git/gates. Helperagent read-only actualcomposition gapmap."
remaining = "Actual Coreinstalledpin/sharedstartup projection, officialaccountHOMEbinding, finiteIMAGEpolicy, SI5composition/SI7storedcharter/SI9confirmedpublisher+dbseq, fullstartup/control/signin, offlineimage/targetUID/container/router, integratedreview/fullauthoritativegates/mutations/verifiedmerges/release/deploy remainOPEN. Whole6 first, thenwhole7, thenwhole8; Kimiusage-stopped/no messages; Claude85437152 retains5."
current = "- **Phase 6 CURRENT FULL CLOSURE (ROOT Codex01a187fc / win-naji): ACTIVE FIRST, then7then8; Kimi usage-stopped/no messaging.** PR48 integratedsourceb4e005c09/docs54082a82b; Core/receiver/helper/IMAGE plus startup components, notmain/wholephase acceptance. " + proof + " IR06 atime falsepositive original94c1FAIL2PASS/rawc38 preserved; repairedpolicy1b7a75a0/testc9639fe1 ordinary13PASS within6279B45P1F andactualx86ROOT10PASS/e41a4f68. Attestdordinary24PASS inthatcohort plusactualUID1120listener2PASS/0affc9d4; onlyManifestfailedCRLFvsGitLF repaired27b, failedmanifest nowPASSwithin320. Oldarchitecture465ef B1461PASS1FAIL missing exacthelperNETrow -> fix4fe5036fd thenB4PASS/bae36f0c (1failed+3affected), no fresh1462claim. AllpriorREDsretained. Samebatchreview fiveoldIRclosedon82b/report279c retained, newruntime+IR06 reviewOPEN/report39662a9e; no merge-ready inference. " + pending + " " + remaining

summary = "- 2026-10-30: نجح فحص بدء المشغّل والصورة وحدود الربط:٣٢٠حالة بلا إخفاق، ومنها بصمة الملف المصلحة. نجحت أيضًا١٣حالة لإصلاح سياسة الملفات و١٠شواهدRoot وفحص مستمعattestdبهويته. بقي ربط المنتج الفعلي والقبول الشامل والمراجعة والنشر؛ السادسة مفتوحة، ثم السابعة فالثامنة."

def update(repo, canonical=False):
    path = repo / "docs/HANDOFF.md"
    lines = path.read_text(encoding="utf-8").splitlines()
    def replace(prefix, value, optional=False):
        matches = [i for i, line in enumerate(lines) if line.startswith(prefix)]
        if not matches and optional:
            return
        assert len(matches) == 1, (repo, prefix, matches)
        lines[matches[0]] = value
    replace("- 2026-10-30:", summary, optional=False) if sum(line.startswith("- 2026-10-30:") for line in lines) == 1 else None
    first = next(i for i, line in enumerate(lines) if line.startswith("- 2026-10-30:"))
    lines[first] = summary
    replace("- **Phase 6 CURRENT FULL CLOSURE", current)
    if not canonical:
        replace("- **P6 integrated startup CURRENT CLAIM", "- **P6 integrated startup CURRENT CLAIM (ROOT01a187fc / win-naji):** " + proof + " " + pending + " " + remaining)
        replace("- **P6 ordinary runtime integration CURRENT", "- **P6 ordinary runtime integration CURRENT (ROOT01a187fc):** Source82b ordinaryintegration retained plus attestd3121/IR066279/metadata27b/runnerb4e. Architecture initial1461PASS1FAIL exactgrantomission repaired4fe/B4PASS; startupsource/result qualifiesonlynamed scopes. " + remaining)
        replace("- **P6 helper IR01/IR04 causal source repair CURRENT", "- **P6 helper IR01/IR04 causal source repair CURRENT (ROOT01a187fc):** Actualc809 helperB29/rootcleanup2/lifecycle3/protocol5/PTY4PASS, source744d/989c held; original100PASS2FAIL preserved. IR06 newpolicy1b7a75a0 excludesONLYatime, allotheridentity/mtime/ctime+nolink checks held; ordinary13+actualROOT10PASS/e41a4f68. Original94c1FAIL2PASS/c38 andoldrootfixtureREDff67preserved; rootfixturefirstrepaired6PASS/7fef1065. No repeatpassed scopes; finalnewbatchreview/ARM/fullgates remainOPEN.")
        replace("- **P6 IMAGE transport/execution source CURRENT", "- **P6 IMAGE transport/execution source CURRENT (ROOT01a187fc, PR48):** Exacthelperadapter first65PASS/050fa093; IR03 realearlyEPIPE diagnostic4FAIL1PASS preserved thenfixedB23PASS/3c0fe37b. Actualfixedrootendpointpeer0beforebytes/strictv1FDs/exit/cleanup held; nofakeACK. Integratedsource/runtime samePR48, actualtrustedports/factory/account/target acceptance stillOPEN.")
    replace("| Phase 6 full closure (", "| Phase 6 full closure (ChatGPT provider and shared harness) | ROOT Codex01a187fc / win-naji; usertakeoverfromKimi2026-10-30 | PR48sourceb4e/docs54082; B320PASS0other/raw1b7abff0 source1734ZIP6bbd held; IR06B13/root10 andattestdB24/rootlistener2qualified. SI6A4staticREADY/nativeUNRUN; ARMcontext2active; factory/producers/dependencies/review/fullgates/target/merge/release/deployOPEN. Full6then7then8. |")
    replace("| P6 helper production runtime |", "| P6 helper production runtime | ROOT01a187fc / win-naji; integratedPR48 | IR06policy1b7a75a0/testc9639fe1 ordinary13PASS within6279B45P1F plusactualx86ROOT10PASS/e41a4f68. Original94c1FAIL2PASS/c38preserved; unrelatedstartupManifestnowPASSinb4eB320. EarlierhelperB29/rootcleanup2/lifecycle3/protocol5/PTY4reused. Newintegratedreview/target/fullgatesOPEN. |")
    runner = "| P6 runner and IMAGE startup observation | ROOT01a187fc / win-naji; integratedPR48 | Exact6source/staticGREEN receipt runner-startup-v1, actualnew63+failedManifest+affectedboundaries B320PASS0other onb4e/1734/ZIP6bbd/raw1b7abff0, identityheld. Guardedproviderboot/realVERSIONhelperUID1120/tree+version/deferredauthenticatedCoreaccount; Corepin/sharedprojection/finiteIMAGEpolicy/control/accountcredentialbinding/target/full6OPEN. |"
    if not canonical:
        replace("| P6 runner and IMAGE startup observation |", runner)
        replace("| P6 attestd production startup |", "| P6 attestd production startup | ROOT01a187fc / win-naji; integratedPR48 | Runtime24PASS within6279B45P1F; actualUID1120inheritedlistener2kernelcontrolsPASS/0affc9d4. NewtestLFmetadata27b fixedandManifestPASSinb4eB320. DefaultCLIHELD78 withoutgenuinefactory/charter/ACK/account/timing; nofullreleaseacceptance. |")
    elif not any(line.startswith("| P6 runner and IMAGE startup observation |") for line in lines):
        ix = next(i for i,line in enumerate(lines) if line.startswith("| P6 helper production runtime |"))
        lines.insert(ix + 1, runner)
    path.write_text("\n".join(lines) + "\n", encoding="utf-8", newline="\n")
    git(repo, "add", "docs/HANDOFF.md")
    git(repo, "commit", "-m", "docs(p6): record native startup and repaired manifest acceptance")
    git(repo, "push", "origin", "main" if canonical else "claude/p6-attestd-runkinds")

update(PR48)
update(ROOT, canonical=True)
memory = pathlib.Path("C:/Users/NSDAA/.claude/projects/C--Users-NSDAA-CRYPTO/memory/project_pr-workflow.md")
lines = memory.read_text(encoding="utf-8").splitlines()
matches = [i for i,line in enumerate(lines) if line.startswith("CURRENT2026-10-30 user transfer:")]
assert len(matches) == 1
lines[matches[0]] = "CURRENT2026-10-30 user transfer: ROOT01a187fc closeswhole6first fromusage-stoppedKimi/no messages, thenwhole7then8; Claude85437152 retains5. PR48b4e/docs54082 integratedCore/receiver/helper/IMAGE/startup; actualB320PASS0other source1734ZIP6bbd/raw1b7abff0. IR06causalRED94c1F2P/rawc38repairedpolicy1b7/testc963:ordinary13+actualx86ROOT10PASS/e41a4f68; attestd24+UID1120listener2PASS/0affc9d4; soleManifestCRLFfailure8e65fixed27b/PASSwithin320. Initialarchitecture1461P1F repairedexactNETrow4fe/B4PASS, nofreshwholegateclaim. AllREDsretained; fiveoldreviewIRclosed279c butnewIR06/runtime integratedreviewOPEN3966. SI6Apaired4staticREADY54/nativeUNRUN; SI5PR49OPEN060bdependency. ARMofflinecontexttool2activeactualTargetARMonly; x86wheelDATAseparatedevelopment. MissingCorepin/sharedprojection/accountHOMEbinding/finitepolicy/SI7charter/SI9confirmedrelease/fullstartup/fullgates/mutations/ARMroot/container/router/verifiedmerges/release/deploy explicitOPEN; full6notcomplete. P7foundationverifiedmerged9777, P8source921gateA41100+B41100/toolsGREEN retaineddeferredPR53/nochangesuntil6then7. LatestcanonicalHANDOFFauthoritative; ordinarypushescomplete, sync53801LOCK_BUSYrespected."
memory.write_text("\n".join(lines) + "\n", encoding="utf-8", newline="\n")
claim_path = ROOT / ".cache/p6-full-closure/claim.json"
claim = json.loads(claim_path.read_text(encoding="utf-8"))
claim["latest_startup_proof"] = proof
claim["leases"]["/root/p6_helper_runtime"] = "read-only composition gap map; IR06source returnedROOT/native13+root10PASS"
claim["leases"]["/root/p6_signed_release"] = "completedsource4SI6AreturnedROOT; receiptstatic54/nativeUNRUN"
claim_path.write_text(json.dumps(claim, ensure_ascii=False, indent=2) + "\n", encoding="utf-8", newline="\n")
