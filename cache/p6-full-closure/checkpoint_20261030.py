import json
import pathlib
import subprocess
import sys

sys.stdout.reconfigure(encoding="utf-8")
ROOT = pathlib.Path("C:/Users/NSDAA/CRYPTO")
INTEGRATED = ROOT / ".claude/worktrees/wf_9d669769-6a3-9"
HELPER = ROOT / ".claude/worktrees/wf_4fe4177d-746-2"
SUMMARY = "- 2026-10-30: نجح إصلاح المساعد في29فحصًا، ومعه شاهدان فعليان لتنظيف العمليات وثلاثة لتعطل العامل والمساعد وإعادة تشغيله داخلLinux. تجمّع كود السادسة فيPR48؛ بقي بدء الخدمات والربط والقبول الكامل والنشر."
PROOF = "Actual frozen c809/1647/ZIP2adac9f7 B29PASS0other raw9fbda431, source/image/Python3.14.8 held; IR01 native x86ROOT cleanup2PASS/raw5cd926b9, IR04 lifecycle3PASS/raw7ab41858 including prelaunchdisconnect/otherUIDisolation/killeddaemonrestartwithoutnewcall. Original100PASS2FAIL/95eb retained. Integrated source82b951c86 contains byte-exact helper744d/989c/policyb8bd/testa549. No ARM/production/wholephase acceptance; final independentreview and integratedarchitecture/fullgates remainOPEN."

def update(path, replacements, now=None, summary=SUMMARY):
    # Read immediately before mutation. Other sessions' unrelated rows stay intact.
    data = path.read_text(encoding="utf-8")
    lines = data.splitlines()
    first = next(i for i, line in enumerate(lines) if line.startswith("- 2026-10-30:"))
    lines[first] = summary
    for prefix, replacement in replacements.items():
        matches = [i for i, line in enumerate(lines) if line.startswith(prefix)]
        if len(matches) != 1:
            raise RuntimeError((str(path), prefix, matches))
        lines[matches[0]] = replacement
    if now is not None:
        marker = next(i for i, line in enumerate(lines) if line.startswith("## Now ("))
        lines[marker + 2:marker + 2] = [now, ""]
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")

def checked(repo, *args):
    return subprocess.run(["git", "-C", str(repo), *args], check=True, text=True, encoding="utf-8", capture_output=True)

mode = sys.argv[1]
if mode == "helper":
    update(HELPER / "docs/HANDOFF.md", {
        "- **P6 helper IR01/IR04 causal source repair CURRENT": "- **P6 helper IR01/IR04 CURRENT RESULT (ROOT01a187fc / win-naji):** " + PROOF,
        "| P6 helper production runtime |": "| P6 helper production runtime | ROOT01a187fc / win-naji; helper-policy-work | " + PROOF + " |",
    })
    checked(HELPER, "add", "docs/HANDOFF.md")
    print(checked(HELPER, "commit", "-m", "docs(p6): record qualified helper cleanup and restart evidence").stdout)
    print(checked(HELPER, "push", "origin", "helper-policy-work").stderr)
elif mode == "claim":
    head = checked(INTEGRATED, "rev-parse", "HEAD").stdout.strip()
    now = "- **P6 integrated startup CURRENT CLAIM (ROOT01a187fc / win-naji):** source" + head + "; ordinary PR51/Core/helper/IMAGE integration complete, five repairs under SAME batch review. " + PROOF + " Narrow prerequisite: ROOT owns ONLY scripts/linux_gate.py /proc/stat encoding ASCII->UTF8 on this PR48 branch; exact whole-file result equals alreadyqualified09aeaf8179, no gate/runtime/limits/parsing waiver, original P8 ENC-3 failure retained. Before source changes: runner startup lease p6_core_invocation ONLY new src/trader_harness/supervisor/startup.py, __main__.py and tests/unit/brain/test_runner_startup.py; root-helper optional NEW deploy/router/brain_startup.py and its test only via explicit followup, existing helper/policy frozen. SAFE_BOX startup lease p6_signed_release ONLY new src/trader_safebox/attestd/__main__.py, runtime.py and tests/safebox/attestd/test_runtime.py, no new socket schema/authority/ACK guesses. Agents supply actual composition, preserve absent-producer HELD and report exact input producer needs, no fake success. ROOT retains MANIFEST/grants/pyproject/image glue. NEXT UTF8/input architecture precheck before expensive gate; startup source and actual sbox producer wiring; whole6OPEN before7before8."
    update(INTEGRATED / "docs/HANDOFF.md", {
        "| P6 helper production runtime |": "| P6 helper production runtime | ROOT01a187fc / win-naji; integratedPR48 | " + PROOF + " |",
        "| Phase 6 full closure (": "| Phase 6 full closure (ChatGPT provider and shared harness) | ROOT Codex01a187fc / win-naji; usertakeoverfromKimi2026-10-30 | INTEGRATED82b951c86; five repaired findings finalreviewOPEN; helperB29/root2/root3, IR03B23, recoveryB3/root26 qualified exactsource. Startup and narrowUTF8 prerequisite leases in Now; actual __main__/trustedports/SI9/wheels/target/fullgates/mutations/merges/release/deploy OPEN. Full6 then7 then8. |",
    }, now)
    claim_path = ROOT / ".cache/p6-full-closure/claim.json"
    claim = json.loads(claim_path.read_text(encoding="utf-8"))
    claim["integrated_head"] = head
    claim["leases"]["/root/p6_core_invocation"] = "PR48 NEW runner startup.py/__main__.py/test_runner_startup.py only; source/strictstatic, no Git/native/shareddocs. Actual RootPolicy startup producer NEW brain_startup.py/test_brain_startup.py only after explicit followup; no existing helper/policy edits."
    claim["leases"]["/root/p6_signed_release"] = "PR48 NEW attestd/runtime.py/__main__.py/test_runtime.py only; existing source frozen. Source/strictstatic, no Git/native/shareddocs; actual trusted composition, no invented sbox protocol/ACK/authority."
    claim["leases"]["/root/p6_helper_runtime"] = "completed/read-only; source744d and B29/root2/root3 qualified, finalreviewpending"
    claim["leases"]["ROOT"] = "Git/HANDOFF/gates/integration/MANIFEST/grants/pyproject/imageglue; narrow PR48 linux_gate procstat UTF8 exactly09aeaf qualified prerequisite"
    claim["latest_helper_proof"] = PROOF
    claim_path.write_text(json.dumps(claim, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    checked(INTEGRATED, "add", "docs/HANDOFF.md")
    print(checked(INTEGRATED, "commit", "-m", "docs(p6): claim integrated service startup and record native repairs").stdout)
    print(checked(INTEGRATED, "push", "origin", "claude/p6-attestd-runkinds").stderr)
elif mode == "expanded":
    update(INTEGRATED / "docs/HANDOFF.md", {
        "- **P6 integrated startup CURRENT CLAIM": "- **P6 integrated startup CURRENT CLAIM (ROOT01a187fc / win-naji):** integrated82b951c86 -> narrowUTF8465ef1f3a. ONE existing sourcebatch fiveIR CLOSED0/279c05a1, acceptance/merge/full6OPEN. Helper c809 B29/rootcleanup2/lifecycle3/protocol5(raw358a1db6)/PTY4(rawa1bba645) PASS; FIRST rootpolicy RED/rawff67e731 unresolved symlinkclassification, no acceptance. Native1726 frozenZIP29af6712 integratedarchitecture+linuxgate tests RUNNING53590; two earlier hostpreflight errors launchedzeroLinux and retained console. ExactUTF8script matches09aeaf file, mainPR54 later independentlyfixedsame cause. Additional BEFORECODE leases: helperowner ONLY tests/unit/deploy/test_brain_root_policy.py diagnosis/repair of actualfailed/unrunrootfixture, productionpolicyread-only; coreowner existingNEWstartup3 plus NEW IMAGE deploy/router/brain_startup.py and tests/unit/deploy/test_brain_startup.py (actual protected version/tree observation producer, never desiredpin-as-measurement, no authread); proposed sameauthenticatedCore firstaccount bind stays READONLY until exact producer/activation qualification and separateexistinginvocation lease. Signedowner NEWattestd runtime3 remainsactive; actualSI5 Seams.attest_handlers/rootsock extension exists but no charter/attest implementations/storage, no inventedACK. Actualcharterstore belongsSI7 and authorityhandler SI6A; recorddependency and implementunderactualowner afterscopeclaim. ROOT owns grants/MANIFEST/imageglue/config, no samefileoverlap. NEXT fixrootpolicycausalRED, architectureprecheck then startup/actualtrustedproducers. Whole6 then7 then8; Kimiusage-stopped/no messages.",
        "| P6 helper production runtime |": "| P6 helper production runtime | ROOT01a187fc / win-naji; integratedPR48; helperowner testpolicy-only repair | B29/rootcleanup2/lifecycle3/protocol5/PTY4 qualified c809; original100P2F retained. Rootpolicy FIRSTactualREDff67e731 symlinkclassification unresolved, explicittestpolicy-onlylease; productionguardsheld. FiveIRsourceclosed0/279c; fullscope/target/gates/acceptanceOPEN. |",
    }, summary="- 2026-10-30: أُغلقت ملاحظات المراجعة الخمس على المصدر، ونجحت شواهد الأنابيب والطرفية بهوياتLinuxالفعلية. فشل شاهد سياسة الملفات محفوظ ويُصلح؛ بدء الخدمات وربطها والقبول والنشر ما زالت مفتوحة.")
    claim_path = ROOT / ".cache/p6-full-closure/claim.json"
    claim = json.loads(claim_path.read_text(encoding="utf-8"))
    claim["leases"]["/root/p6_helper_runtime"] = "PR48 ONLY tests/unit/deploy/test_brain_root_policy.py actualrootpolicyRED repair; productionpolicy read-only"
    claim["leases"]["/root/p6_core_invocation"] += "; additional NEW IMAGE brain_startup.py/test_brain_startup.py actual protected observation producer nowclaimed; existinginvocation account bind stillread-only"
    claim["review"] = ".cache/p6-full-closure/integrated-review-20261030.json SOURCE_BATCH_REVIEW_CLOSED0_ACCEPTANCE_OPEN/279c05a1; rootpolicyRED OPEN"
    claim_path.write_text(json.dumps(claim, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    checked(INTEGRATED, "add", "docs/HANDOFF.md")
    print(checked(INTEGRATED, "commit", "-m", "docs(p6): record closed findings and claim causal startup producers").stdout)
    print(checked(INTEGRATED, "push", "origin", "claude/p6-attestd-runkinds").stderr)
elif mode == "canonical":
    current = "- **Phase 6 CURRENT FULL CLOSURE (ROOT Codex01a187fc / win-naji): ACTIVE FIRST, then7then8; Kimi usage-stopped/no messaging.** Ordinary integrated PR48 source82b951c86 plus narrowUTF8 prerequisite465ef1f3a/docs34dcc9e27; Core/receiver/helper/IMAGE source preserved exact. Fivecausal reviewIR CLOSED onsource82b, same1724 product/fixture/config/grant inputs at465ef; ONEreport279c05a1 SOURCE_BATCH_REVIEW_CLOSED0_ACCEPTANCE_OPEN, merge_ready=false. Actualfocused: helperB29/raw9fbda431; native x86ROOT cleanup2/raw5cd926b9, lifecycle3/raw7ab41858, protocol5/raw358a1db6, PTY4/rawa1bba645; IR03 old4FAIL1PASS thenfixed23PASS/raw3c0fe37b; loader ordinary3/rawdfc445ed+ROOTrecovery26/rawd1266341. Allsource/ZIP/image/Python3.14.8 held, no overlappingcohortsum/fullgateclaim. Rootpolicy FIRSTactualRED/rawff67e731 unresolved: symlinkclassification in newnativefixture; helperowner ONLYtestpolicy repairclaim34dcc9e27, productionpolicyfrozen. Integrated1726 frozen465ef/ZIP29af6712 architecture+linuxgate nativeB RUNNING53590 afterhostpreflightdirs/import errors launchedzeroLinux. Newsourceleases samePR48: coreagent NEWrunnerstartup3+IMAGEobservation2, signedagent NEWattestdruntime3; ROOT ownsGit/grants/MANIFEST/imageglue, samebatchreviewerreturnedreadonly. ActualSI5 extension Seams.attest_handlers exists inClaude work-si5c4c7e7329, genuinecharter/attest handlers+charterstore stillabsent; no inventedACK/schema/activation/account. Fullstartup/wheels/SI9confirmedexport+dbseq/container/ARMrouter/authoritativegates/mutations/verifiedmainmerge/release/deploy/formalexit stillOPEN. P5 remainsClaude currentNow below; update producer dependencies fromlatestmergedmain beforefullgate. P7/P8source/merge DEFERRED. Sync53801 LOCK_BUSY respected, ordinarypushescomplete."
    update(ROOT / "docs/HANDOFF.md", {
        "- **Phase 6 CURRENT FULL CLOSURE": current,
        "- **Phase 8 continuation CURRENT": "- **Phase 8 continuation CURRENT (ROOT01a187fc / win-naji): DEFERRED until6then7 fullycomplete.** Previouslyrunning921 gate51370 COMPLETED GREEN A41100+B41100PASS0other/tools0/32contracts on frozen1636/ZIPdc5d5cc5/source/imageheld; rawc94e04c2, result artifact-20261030/P8-ARTIFACT-GATE-921-result.json. Recordedactualdocs e337e85d5, PR53DRAFT/unmerged; no newP8source/merge/deploy. PriorJSONrepair/RED/INFRA receipts retained; unchanged921 evidence isbounded historicalacceptanceonly foritsactualtree, futuredependencychange requiresinputqualification. Whole8OPEN/runtime/target/release stillrequired after6then7.",
        "| Phase 6 full closure (": "| Phase 6 full closure (ChatGPT provider and shared harness) | ROOT Codex01a187fc / win-naji; usertakeoverfromKimi2026-10-30 | PR48ordinaryintegrated82b/sourceplus465UTF8/docs34dcc9; fiveIRsourceCLOSED0/279c, acceptanceOPEN. Nativehelper29/root2/3/5/4 andIR03B23/recoveryB3+root26 qualified, rootpolicyFIRSTREDff67 unresolvedunderclaimedowner. Startupagents/exactleases/currentgate53590 inNow; fullscope/target/wholegates/release/deploy before7then8. |",
        "| P6 helper production runtime |": "| P6 helper production runtime | ROOT01a187fc / win-naji; integratedPR48; helperowner testpolicy-only | B29/rootcleanup2/lifecycle3/protocol5/PTY4 qualified c809; original100P2F preserved. Rootpolicy FIRSTREDff67e731 symlinkclassification unresolved, test-onlyrepairclaim34dcc9e27/guardsfrozen. FiveIRsourceclosed0/279c; fulltarget/gates/acceptanceOPEN. |",
        "| Phase 8 Gemini provider continuation |": "| Phase 8 Gemini provider continuation | ROOT01a187fc / win-naji; PR53/source921/docs e337e85d5 | DEFERRED untilfull6then7. Alreadyrunninggate51370 COMPLETED GREEN A41100+B41100PASS0other/tools0/32contracts/sourceZIPimageheld/rawc94e04c2. Preserve existingB53/ARM51/officialartifact/review921CLOSED0; no newP8source/merge/deploy, whole8OPEN. |",
    }, summary="- 2026-10-30: تجمّع كود السادسة وأُصلحت ملاحظات المراجعة الخمس؛ شواهد التنظيف والطرفية والأنابيب ناجحة، وشاهد سياسة الملفات الفاشل قيد الإصلاح. السابعة والثامنة محفوظتان؛ بوابة الثامنة السابقة انتهت ناجحة، ولا دمج أو نشر جديد لها قبل٦ثم٧.")
    memory = pathlib.Path("C:/Users/NSDAA/.claude/projects/C--Users-NSDAA-CRYPTO/memory/project_pr-workflow.md")
    lines = memory.read_text(encoding="utf-8").splitlines()
    matches = [i for i,s in enumerate(lines) if s.startswith("CURRENT2026-10-30 user transfer:")]
    assert len(matches) == 1
    lines[matches[0]] = "CURRENT2026-10-30 user transfer: ROOT01a187fc WHOLE6 first fromusage-stoppedKimi/no messages, thenfull7then8; Claude85437152 retains5. Samebranches/cache/THISmemory. PR48 integrated82b951c86 thennarrowUTF8465ef1f3a/docs34dcc9e27; originalCore/runner/helper/IMAGE sourceheld. SamefiveIRsourceCLOSED0 report279c05a1, acceptance/merge/full6OPEN. ActualhelperB29/rootcleanup2/lifecycle3/protocol5/PTY4 PASS; IR03 old4FAIL1PASS thenfixed23PASS; loaderB3/rootrecovery26 PASS. Separatecohorts/ROOTruns notARM/wholephase. Rootpolicy FIRSTREDff67e731 unresolvedunderhelpertest-onlyclaim; guardfrozen. IntegratedarchB53590 running1726/ZIP29af6712, startup3+IMAGEobservation2/coreagent andattestdruntime3/signedagentactive; ROOTGit/grants/MANIFEST/imageglue. ActualSI5extensionavailable4c7e7329 butcharter/attesthandlers/storageabsent. No ACK/authority/account/versionfabrication. Fullstartup/SI9/wheels/rootARM/container/fullgates/mutations/verifiedmerges/release/deploy stillOPEN. P8old921 gate51370 completed A41100+B41100/toolsGREEN rawc94e04c2/docs e337e85d5, preservedDEFERRED withPR53unmerged until6then7; no replay. LatestcanonicalHANDOFF is authoritative. Sync53801 LOCK_BUSY respected."
    memory.write_text("\n".join(lines) + "\n", encoding="utf-8")
    checked(ROOT, "add", "docs/HANDOFF.md")
    print(checked(ROOT, "commit", "-m", "docs(p6): synchronize integrated repairs and retained gate status").stdout)
    print(checked(ROOT, "push", "origin", "main").stderr)
else:
    raise RuntimeError("unknown mode")
