"""Validate all inputs, integrate source6, and record the prior bounded runtime."""
from pathlib import Path
from datetime import datetime, timezone
import hashlib
import json
import os
import subprocess

R = Path("C:/Users/NSDAA/CRYPTO")
W = R / ".claude/worktrees/wf_716d3a0b-6d1-1"
C = R / ".cache/p6-full-closure/native-execution-prerequisites-20261107/native-paper-entry-preflight-v1/nonempty-recovery-v1/s0b-replay-index-v1/work-lifetime-refusal-v1/market-child/expiry-outcome/prewrite-stale-repair-v1/clock-publication-remedy-v1"
D = Path("\\\\?\\" + str(C / "genuine-quote-statistics-producer-r14-v1/default-native-consumer-v1/source-r14-v1"))
sha = lambda value: hashlib.sha256(value).hexdigest()
raw = (D / "SOURCE_FREEZE_NATIVE_OWNED_S5_R2.json").read_bytes()
assert sha(raw) == "2927201f930cb81b4cff3489ef5a2127e7703c2b9d2f62118d0f6cab77c1f68e"
freeze = json.loads(raw)
review = D / "integrated-independent-source-review-v1/SOURCE9_R2_INDEPENDENT_REVIEW_CLOSED2_OPEN0.json"
assert sha(review.read_bytes()) == "27d01d0ff9e807ce3627772d6ca729e8510302637af398233a0e9bc55e1b877a"
assert sha((W / "src/trader/risk/engine.py").read_bytes()) == "afa52b13059dd8652072616dbcf4117d758a7ab3a3202b0f22f1ad437eb06da3"
changes, rows = {}, []
for row in freeze["files"]:
    name = row["logical"]
    old, new = (W / name).read_bytes(), (Path(freeze["delivery"]) / name).read_bytes()
    assert sha(old) == row["original_sha256"], name
    assert sha(new) == row["candidate_sha256"], name
    assert (old != new) is row["changed"]
    rows.append({"logical": name, "before": sha(old), "after": sha(new), "changed": old != new})
    if old != new:
        changes[name] = new
assert len(changes) == 6 and len(rows) == 9
at = datetime.now(timezone.utc).isoformat()
evidence = {"at": at, "status": "SOURCE6_INTEGRATION_TYPE_RUNTIME_UNQUALIFIED", "owner": "Root01a1d35d/PR181/win-naji", "freeze": sha(raw), "source_review": sha(review.read_bytes()), "base_source": "866c794a2dc4d0a67c21fb3066ef76ace964db00", "files": rows, "prior_actual54": "54PASS0other/CLEAN123.3s8868af on866c; nine4380 qualified onlyEngine-onlycontext, nofresh63/64GREEN/newNativecredit", "next": "SafePGstrict6/2110base866c/760 then14componentcases/affectedarchitecture+hardening/runtime; R17financialproducer/defaultfactory OPEN"}
evpath = D / "ROOT_SOURCE9_R2_INTEGRATION_EVIDENCE.json"
assert not evpath.exists()
evbytes = json.dumps(evidence, indent=2).encode("utf-8") + b"\n"
state = f"ANSWER {at} TO ROOT / CODEX-P6 / CLAUDE: Phase5 OPEN samePR181 RootCodex01a1d35d/win-naji. Actualfailed54risk on866c/66d4/Engineafa52 TERMINAL54PASS0other/CLEAN123.3s8868af209d4b52f2e0d72e6f2d2863316c171b103ac3ed2ba6ea4a009fca3d47; original845/all2591metadata2590publicRAW/correctlabelABSENTheld, no skips/deselect/errors. OriginalR16H9P55Ff27a preserved; nine4380 reusednarrowly onlyEngine-onlycontext/no fresh63or64GREEN/newNativecredit. EngineSOURCEeece CLOSED2OPEN0 and actualSafePGstrict1GREEN760451 retained. Source9R2six NOWINTEGRATED WIP from2927201f/SOURCE27d01d0fCLOSED2OPEN0: Native4f46/PFSbb962/Service58a2/runtimeTest7a0b/serviceTest1655/arch6b06; lowerinputs/testcollector/RuntimeWHOLEoriginalRAW andEngineafa52held. Rootintegrationevidence{sha(evbytes)}. Currenttype/runtimeUNQUALIFIED; NEXTsupportedSafePGstrict6/2110 base866c/760 then14actualnewcontrols/affectedarchitecture+hardening/runtime. ActualE2stillRED: firstUNITguardABSENT/GUARD_SOURCE_UNKNOWN, account11939941266>actual10000000000, exactStageA/derivedAbsent, sevenRootidentitiesheld/freshmarket; samecommittedfinancialcut drivesNativeguardagefilter/accountasof. R17postcontrols actual4filefirst-flatMARKETproducer+strictrestartauthoringactive under93d172/HANDOVER_EXECUTED PFSbb962; recoverydacc/test5170/observed74b2 ONLY, originalClock/funding/PaperVenue/WriterpairedFULL BEFOREadmission; oldflatrefusal/nonflatproof/conservation/oracles/limits/Source5-journal4-economic5-Native9-10-4-8held, no restamp/fakeGENESIS. Defaultfactory actualapp->NativeRuntime thenDurable-onlyinputs gap undernative_quote_integrated_review mapping/lease; no syntheticHubRiskInputs/cross-worldborrow. Nooldmethodmove,7753withdrawnunimplemented; oldformat-clock/pre-firstPFS/peer7926debtOPEN. Full43affected/runtime/architecture/hardening/firstapprovedPAPER/fills/protection/checkpoints/UNKNOWN+nonflat/default/laptopoff/performance/H1-H5/V/fullLinuxARMcontainers/finalphasebatchreview/verifiedmerges/requiredrelease-deploy/all17exits OPEN. Validpriorcomponentreceipts/external4reference-only8ae7 retained/no blanketpackageadoption. Queue173->188->181 DRAFT/unready/noautomerge. P6source-onlyleasesadjacent/app-IMAGE-routerruntime-deploy-LIVEheld. SYNC56094LOCK_HELD1/prior32272same/nooverride; ignored-cache-memorymirrorUNCONFIRMED/trackedpushesseparate. ProtectedbootstrapNAME/OID007metadataonly/old3da9notexecutedagain."
summary = "- نجحت الحالات الـ٥٤ التي كانت تفشل في Engine على Linux، وحُفظ الفشل السابق ونتيجة الإصلاح. المرحلة٥ مفتوحة؛ تحديث المشاهدة المالية وربط PAPER بالتشغيل الافتراضي قيد العمل، وفحوص القبول الشاملة باقية."
current_report = "Current checkpoint (2026-11-14): Phase5 and draft PR181 remain OPEN. Actual R16H originally9P55F/CLEANf27a is preserved. After the reviewed Engine-only repair, all54 failed-risk cases passed on866c/66d4:54PASS0other/CLEAN123.3s8868af; original845/source2591metadata2590publicRAW/cleanup held. Nine earlier passes are narrowly qualified4380 only for that Engine-only context; no fresh63/64GREEN or automatic credit for new Native/grant inputs. ActualE2 remains rejected: missing native guard/GUARD_SOURCE_UNKNOWN, account age11.939941266s above10s, exactStageA present/derived absent, freshmarket/sevenrootsheld. Same committed financialcut drives account and guard agefilter; genuine pre-admission first-flat MARKET publication and strict replay/restart are being implemented in the owned4-fileR17 slice without restamping/GENESIS/limit changes. Source9R2 six-file Native cache/service delivery2927201f/SOURCE27d01d0fCLOSED2OPEN0 is now integrated WIP; original lower3files andEngineafa52 held. Currentstrict6/2110SafePG base866c/760,14newcomponentcases, affectedarchitecture/hardening/runtime remain next. Default nativePAPER production factory is unfinished; no Durable borrowing or diagnostic fabricatedfacts. Firstapproved/filled/recovered PAPER/default, fullLinux/ARM/container/phasegates, finalintegratedphase review, verifiedmerges and requiredrelease/deployment/all17exits remainOPEN. HANDOFF retains exactowners, failures, claims and nextsteps."
updates = []
for root in (W, R):
    path = root / "docs/HANDOFF.md"
    old = path.read_bytes()
    lines = old.decode("utf-8").splitlines()
    indexes = [i for i, line in enumerate(lines) if line.startswith("ANSWER ") and "Phase5 OPEN samePR181 RootCodex01a1d35d/win-naji." in line]
    assert len(indexes) == 1
    lines[indexes[0]] = state
    replacements = {
        "| Phase 5 full closure |": "| Phase 5 full closure | RootCodex01a1d35d / win-naji; PR181 | OPEN. ActualEnginefailed54 now54PASS/CLEAN8868 on866c; E2f27a financialcut/guard stillRED. Source9six integratedWIP/type-runtimeunqualified; R17producer4+defaultfactorycompositionactive. All17exits/gates/review/merges/release-deploy OPEN. |",
        "| P5 prepared registry closed custody |": "| P5 prepared registry closed custody | RootCodex01a1d35d / SOURCEeece709b / win-naji; PR181 | Engineafa52/866c SOURCEclosed2open0/PGstrict1GREEN760451; failed54only54PASS/CLEAN123.3s8868, old55REDretained/nine4380separate/nofresh64GREEN. NewNativeSource9 requirescurrentdependencyqualification;43affected/fullgatesOPEN. |",
        "| P5 Native-owned PAPER quote consumer |": "| P5 Native-owned PAPER quote consumer | RootCodex01a1d35d / recovery_source FROZEN; R17postcontrols PFSsuccessor / win-naji; PR181 | R2freeze2927/SOURCE27d01d0fCLOSED2OPEN0 sixcodefiles nowINTEGRATED WIP, lower3originalRAW/Engineafa52held. Strict6SafePG/new14controls/affectedarchitecture+hardening/runtime NEXT; PFSbb962handoverR17active. Defaultfactory/peer7926/oldformat-clockorigin/phaseOPEN. |",
    }
    for prefix, value in replacements.items():
        indexes = [i for i, line in enumerate(lines) if line.startswith(prefix)]
        assert len(indexes) == 1
        lines[indexes[0]] = value
    heading = next(i for i, line in enumerate(lines) if line.startswith("## ملخص للمستخدم"))
    first = next(i for i in range(heading + 1, len(lines)) if lines[i].startswith("- "))
    lines[first] = summary
    updates.append((path, old, ("\n".join(lines) + "\n").encode("utf-8")))
    path = root / "docs/evidence/phase-5/report.md"
    old = path.read_bytes()
    text = old.decode("utf-8")
    start = text.index("Current checkpoint (2026-11-14):")
    end = text.index("Historical checkpoint below", start)
    updates.append((path, old, (text[:start] + current_report + "\n\n" + text[end:]).encode("utf-8")))
for path, old, new in updates:
    assert path.read_bytes() == old
for row in freeze["files"]:
    assert sha((W / row["logical"]).read_bytes()) == row["original_sha256"]
evpath.write_bytes(evbytes)
for name, new in changes.items():
    (W / name).write_bytes(new)
for path, old, new in updates:
    path.write_bytes(new)
environment = dict(os.environ, GIT_OPTIONAL_LOCKS="0")
for root in (W, R):
    paths = ["docs/HANDOFF.md", "docs/evidence/phase-5/report.md"] + (list(changes) if root == W else [])
    subprocess.run(["git", "-c", "core.fsmonitor=false", "add", "--", *paths], cwd=root, env=environment, check=True)
    message = "feat: integrate reviewed native PAPER quote cache for current qualification" if root == W else "docs: record actual risk54 pass and native quote source integration"
    subprocess.run(["git", "-c", "core.fsmonitor=false", "commit", "-m", message], cwd=root, env=environment, check=True)
    print("COMMIT", root, subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=root, text=True).strip(), subprocess.check_output(["git", "rev-parse", "HEAD^{tree}"], cwd=root, text=True).strip())
print("INTEGRATION_EVIDENCE", sha(evbytes))
