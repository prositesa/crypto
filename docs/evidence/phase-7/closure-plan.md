# Phase 7 continuation and proposed simplification plan

Status: **APPROVED by the user, 2026-11-24 — proceed with P7-S1–S5**.
Owner: Codex01a20b62 / win-naji, 2026-11-24. Existing branch/PR: `claude/p07-lane`, #204.

This is the Phase7-only revision of `.cache/brain-design/PLAN.md` B5/B6/B10/B12,
under SIMPLIFY-ALL-PHASES-BASELINE-20261124. It preserves every actual phase exit
and component obligation. Earlier-phase acceptance, source ownership and user-only
acts remain required. The current user instruction resumes independent Phase7
development and provides test capacity; it does not claim that dependencies passed.

## Approved concrete plan changes

| Item | Saved requirement/source | Revised Phase7 work | Protection and evidence retained |
|---|---|---|---|
| P7-S1: artifact staging | `trader_release.py` hunk `_CliResources`, `_CliIntakeFailure`, `_cli_failed`, `_cli_write`; obsolete inode/debt/HOLD staging | Apply the already approved RULES-REVIEW #325: create an exclusive owned temporary file, publish by durable rename and clean up our temporary file in `finally`. Remove staging-only inode tracking and HOLD/UNKNOWN states. | External path/no-follow/UID/mode validation, genuine concurrent ownership, byte bounds, artifact hash and fsync stay. Keep accurate failure reporting and partial-publication recovery. Inode observations with a real external/concurrency purpose are reviewed separately. |
| P7-S2: verify external bytes once | `brain_cli_install.py::_issued` checks the exact in-process `VerifiedBundle` type and rehashes this job's already verified artifact | Remove self-counterfeit checks and their forged-object/donor tests. Consume the result of `verify_bundle` within the same job. | Validate untrusted tar/manifest/artifact bytes at the verifier boundary, approved vendor/image hashes, filesystem custody and measured installed-tree hash. Keep useful producer/consumer contract assertions. |
| P7-S3: explicit root install | Cached `install-invocation` proposal adds immutable intent machinery, terminal `UNKNOWN_HELD` and a broad restart hold | Adapt the existing privileged invocation and lifecycle after the shared owner releases its paths. Do not import the old proposal wholesale. Use actual operation/process ownership and reconcile the measured install result after restart. | Explicit authenticated Root authority, no deploy-UID privilege expansion, no duplicate concurrent install, bounded child/reap/EOF handling, truthful partial failure, immutable approved executable tree and rollback. A concrete lifecycle design is required before implementation. |
| P7-S4: Linux and native rehearsal | Brain PLAN B12 still asks for ARM emulation; older reports say no closed native selector | Use Linux x86 Docker first, then official `scripts/linux_gate.py` router runners with `test/test2/test3`, one job per dedicated phase target, up to three concurrently after the measured288-pass probe, and contemporaneous router-load measurements. | Actual target OS/UID/process/no-tools/secret boundaries, genuine cancellation/cleanup and required root/container checks. No tests in trader-vps, no ARM emulation and no RouterOS changes by the assistant. |
| P7-S5: proportionate qualifying workflow | Older task wording requests whole A/B repeatedly and retains canceled self-tamper obligations | Use shared `qualify.py`: full B plus its required file-I/O A subset, all affected importers, exact frozen source, receipt/archive and owned cleanup. Reuse unchanged GREEN evidence and follow final-train/delta rules. | S01–S26 real behavior, T-S1–T-S7 actual OS/no-tools/secret controls, required genuine mutations, independent integrated review, whole-phase/native acceptance and exact-head merge/release remain. No test is retired merely because it fails. |

For each actual simplification, measure the current applied source first, retain the
failure/cost evidence, and demonstrate a causal control and a mutant. Report measured
before/after time or operation count; no performance gain is assumed by this plan.

## Evidence reused, with its original scope

| Evidence | Exact source | Scope and limit |
|---|---|---|
| Foundation A/B40919; merged `9777d0c02` | `1afc315856` | Accepted historical provider foundation, not current full runtime acceptance |
| PRE-lane-p7 A/B1521 | `0eb40fd6b4` | Architecture, offline bundle builder and verifier |
| Router1521 | `0eb40fd6b4` | Diagnostic only; never qualifying |
| Linux two-build proof | `0eb40fd6b4` | Same approved artifact and reproducible tar/gzip; executable neither installed nor run |
| Offline verifier A/B84 | `7a6b86a5e5` | Changed offline verifier test file |
| Assembled12-path pre-gate GREEN | `10e4d2f89a` | Static preparation; repaired installer/intake runtime is still UNRUN |

Original hashes, receipts and qualifications remain in `report.md` and canonical
`.cache/p7-claude-provider/continuation-20261117/`. A changed input receives the
tool-selected delta; an unchanged input does not receive another historical proof run.

## Remaining work and exit conditions

Formal Phase5/6 closure is a final Phase7 exit dependency, not a blanket pause on
independent work. Continue each ready P7 step using its actual source, review,
qualification and target prerequisites. A normal sync-lock wait is reported and
followed automatically while other ready work continues; it is not a stop request.

1. DONE: user approved P7-S1–S5; the answer is recorded in readme-answers and the canonical plan.
2. Measure and simplify the saved P7-only installer/intake/test hunks. Preserve the
   old reviewed bytes and failures. Resolve current-main and shared-owner integration
   before qualifying production paths; do not apply an old-base patch blindly.
   S1/S2 are complete on exact5473 with affected x86/native B2168/A350, source
   review0 and four killed causal mutants. Six exact files are released to P6
   for the current runtime join; shared integration is still open and those
   released P7 source/hunk bytes are frozen here. See the shared-runtime handoff.
3. The official native installer component is DONE on exact E0C1
   `e0c10669109c7e1dc6a8dc187b2ff7910f46bac0`: original55 controls passed on
   test2/aarch64 with actual Root UID/GID0, terminal clean unchanged source and
   official namespace/frozen cleanup. Archive
   `ffd1874660c6446d514a84ea4f41af3206996652ed30deb5b80a8d0f829bd9c8`;
   parent inspection `fa264dcc`. Its exact x86 B1598/A133 and review4ed8 are reused.
   This is component-only diagnostic evidence; production invocation and release
   acceptance remain in item4.

   The original81dd INFRA/UNQUALIFIED result remains immutable. Qualified DCD
   `dcd66fa6561e22b641e307cc4d10576fff30549a` (B1540/A40, source reviewbb714720,
   actual shared-tool review/13controls) produced fresh Census0db5 and Root ACK3c38.
   Guarded retirement D10F actually removed the old namespace; five owned host
   freezes/source inputs were then removed through official q.cleanup, with
   original archives unchanged (sidecar bundle13f9c90a). No old source, census,
   held-clock proposal or failed retirement is retried or relabeled.

   Previous progress wording is preserved in
   [the historical status archive](../../handoff-archive/P7-closure-plan-status-20261124.md).
   Production source ownership, full qualification and all other acceptance stay
   required. P7 uses dedicated test2, one job per target/up to3 concurrent native
   jobs under the measured capacity; no production tests or ARM emulation.
4. Original brain binder4177 is reviewed/qualified x86 B3065; A not required.
   Physical-channel and approved-vendor control source, measured IMAGE mode repair,
   shared lifecycle and later default/FD repairs have been adopted by their P6
   owners. Current coherent P6 carrier `5cdea2ae`/CODE83473 includes the returned
   source and current bootstrap references; normal static `f810e5d8` is GREEN0,
   Mypy670/fence0, selecting B180/A141. Same actual-context review `85860e4d` is
   scoped closed0, explicitly not whole-source closure. The eight prepared
   HYG/owned-lifetime paths remain the known affected-test debt awaiting their
   source owner; the additional three exit-registration paths are not a new
   prerequisite for a finite native installer/composed/TTL case.
   The older84e/Gate560 cohort and prepared vendor courier retain their exact
   original scope. A prepared courier is not current qualifying evidence.
   After actual current integrated
   review and official pre-gate/tool-selected B/requiredA/closure/pins are GREEN,
   execute the original approved-vendor brain Root channel on test2. Its one case
   includes baseline, install and restart/reconciliation; a second synthetic case
   is not a prerequisite and cannot prove vendor approval.

   Actual admission audit `6dac5589` finds that saved R5 binds4c and its review;
   three of13 current inputs changed. R6b `253cbbcd`/ZIP1828c518 completes the
   strict reader using the original b21→31bd→24e→858 component contract. The raw
   reviews and current Git/input coverage are verified; no new Source0 producer
   or whole-phase certificate is required. Inherited Source17 is9 exact inputs
   plus the manifest covered by31; seven package inputs and three dependency
   changes retain their published coverage. Root parent `7713b5c8` verifies22
   archive members, nine named helpers plus the renamed legacy codec, and the
   unchanged delivery B/A verification block. The delivery source-review adapter
   changes to read raw858; it is not claimed entirely AST-identical. SAME workflow
   review `de8b1814` closes this reader scope only. Actual PLANONLY launches no job
   and still reports missing exact-head qualifying B/requiredA. R5 and R6 remain
   frozen; R6's unpublished-producer condition is superseded, not a new gate.
   Neither formal Phase5/6 closure nor Source17 production None is a flag in that
   admission. Actual applicable source acceptance and qualifying receipts remain
   required; diagnostic unions or a scoped context review do not supply them.
   Original read-only role census on currenta730/test2 is recorded as `ad83324f`:
   Root/Root-only groups/caps/root-safe parents are observed; markers are ABSENT.
   Current S2 has no enforced field triples, so this recorded word is not an
   invented hard block. No test/install/deploy occurred and no result is credited;
   the real invocation still repeats its original S2 fresh recheck.

   Approved gzip `aa1cb6e9`/110318926 bytes is materialized; installed-tree truth
   must still come from the actual Root measurement. Confirmed-slot/start-check/SF1
   export, build/web composition, actual decider pin, activation and rollback remain
   required. An offline candidate digest never substitutes for those results.
5. Integrate the Phase6 runner/attestd/helper chain and relevant B7/B8/B9/paired early
   portal producers. Complete S01–S26, genuine security controls and mutations.
   The reviewed e191 seven-path boundary is joined by P6; original Linux21
   controls pass and the real pipe-acquisition mutant is killed. Frozen R23
   and R4 proposals are byte-verified. Final R234 manifest97f6461e and contextual
   R5 manifest8807096d are frozen CACHE source; parentf9cb41cf verifies their
   combined29 paths and75/17 ZIP members. Explicit leaseb89 preceded contextual
   actual adoption `5f0516f2` after claim/sync; actual real-path static28 is GREEN,
   source delivery94a1/ZIP2e221/parent1fbb verify the committed29 and docs3.
   ALL29 are RETURNED to P6 for the same review and original Linux sequence.
   Generic fake behaviour, four IMAGE consumers and three safe-box manifest
   rows are corrected. Credential-open audit and synthetic original-path
   sign-in are included in R5. P6's actual ordinary scope passed243 on5f;
   updated31 grammar and seven controls passed251 on24aff (overlapping scope).
   Separate NEW
   account property file4 is actual6996b77 with original x86 diagnostic2PASS;
   dev100 initially took54.10s. After actual local real-schema reuse95c6dbe3,
   the same2 properties passed34.14s (account26.99s, runner0.19s); original
   validation/journal/fsync/examples/coverage remain. Delivery03b2/parent1b448
   bind the clean result and cleanup. The approximately3s target remains unmet;
   random traces/load are not controlled. The NEVER-MERGE causal pair is done:
   fixed2PASS and exact cost mutant2 intended count3vs1 failures after close,
   delivery71a9/parent e588; official RED stays preserved and owned temporary
   worktrees are removed. Durable bootstrap reuse is now actuale93095af /
   clean return18f92bba, source2/property4a4e+fixtured721 after explicit lease.
   Static2 and original Linux2PASS17.17s/account11.04s are GREEN; delivery5f0c /
   parent81278c98/archive814efe67 bind real recovery/fsync/fresh owners and cleanup.
   Sharedfixture RETURN P6, property Root P7. About3s remains unmet; the separate
   NEVER-MERGE causal pair is complete: fixed2PASS/actualfsync22vs17 and amended
   P7-only mutant1PASS/1 intended native-prefix0vs8 failure, deliveryed1e/parent4617.
   Full original bounded static is GREEN B19/Aempty, without architecture.
   Original qualifying B19 is RED501PASS/1FAIL: stale V2 reader expected set omits
   existing read-only health.py. After explicit owner release8f33c327, R11
   actual23d09/base18f9 adds only the expected reader, preserves208 otherasserts
   and passes original fullPG/tool-selected B12 x86263PASS/Aempty; archive83ca2b74
   and parentdb3d9558 prove actual source/receipt/ownedcleanup. Docs-only545a8090
   returns sharedtest P6; property Root P7. Native exact545/base18f9 then passed
   fullPG/B12 ontest2:263PASS503.91s/Aempty/archivec26c84bd/parentca5957a3.
   Source/index/officialownedcleanup and freshremote/scratchB/freezeabsence held;
   threepublicloadpoints recorded withoutpeak/timingcredit. test2 isreleased.
   OldR8WT removednormally afterarchive/remote/adoption proofs, dispositionea9ccc8c;
   refs/evidence remain. OldB19 staysRED. Wholecurrentnative/vendor/phase obligations
   remainOPEN, all writer/HUMAN guards stay held.

   Independent R12 attribution is complete on NEVER-MERGEcbf38dad with the exact
   old observer and original shared receipt:2PASS39.82s profiled, officialarchive
   f44e2c84/11members, delivery385f75eb/ZIP3768302c24, parentc8c63e33. In the x86
   account window1159 actual C-level fsync calls took18.407424s self; four directed
   edges are complete. Wait/profiler overhead is UNKNOWN and cumulative parents
   overlap; no unprofiled floor, impossible3s, optimization or speed credit is claimed.
   Its new owned worktree/freeze/containers are removed; refs and full profile remain.
   A subsequent source-contract read found one exact private own-seal reparse after
   strict public input validation. R13 old-source control5ae7a1f reached1PASS/1FAIL
   only at cost3vs1 after actual write/checkpoint/close/recovery; external persisted
   byte corruption is rejected. Archive61eb7afe is RED and remains so. Prepared
   packet6940cc40/ZIP98344cfc60 has one production assignment hunk and a genuine
   test, with private bound1656/387 below524288 and public normalization retained.
   P6 release3ff360f2 grants only that assignment on exacte6da23e769. Actualbb06
   adopts source2 only, with static/original boundedPG0 selecting B31/A1. AFTER
   x86 DIAG2PASS/archive0c0ca92f8CRC/parent694a7bae proves clean unchanged source
   and owned frozen cleanup. Same-image old-line mutant0a38 produced1PASS/1FAIL
   only at final cost3vs1 afterdurable recovery; archivefc7fe6d98CRC remainsRED.
   SAME actual source2 reviewd128 closes0 onbb06. Original qualifying requiredA1
   separately passed2 onexactbb06/basee6da with fullPG0/archiveab151cd712CRC and
   clean unchanged source/ownedcleanup. Parentd13b710a verifies allthree archives,
   actual reports/receipts/image parity/reviewpins. B31/currentnative/wholephase
   remainopen; operation count3to1 does not establish a timing gain. A hash-bound erratum corrects
   copied descriptive NEVER-MERGE metadata in the preserved raw AFTER wrapper;
   only the old proposal branch and counterfactual variant are NEVER-MERGE.
   Audit82a519b1/ZIP5b9204315CRC proves B31 intersects HYG8; all8before pins and
   seven causal ASTs are held, so the prepared owner adoption/release is needed
   before that original affected run. A1 does not replace B. R6b's36 knowninputs
   remain mode/blob-held tobb06, but actual contextual binding/current qualifying
   B+requiredA are open. No IO, Domain, Clock, other private method or3s target
   waiver is authorized. Clean pushed docs-only c3c43eee returns journal toP6,
   and Root P7 releases the NEW exactc37 test toP6 for actual contextual adoption;
   no P7 source writer remains on source2. The owned mutant worktree is removed
   normally after archived Ruff-cache byte/CRC proof; raw refusals/refs stay.
   Receiver update: journal2 and independent Defaultsetup5 are now ordinarily
   joined at CODE33136aab/clean73768959. SAME compositionreview91529f24 closes
   only the exact7 source composition, with2818 outside non-doc objects held;
   SOURCE7-DELIVERY0f600011 and originalPG0/B32A2/archive24e6bade are published.
   Original A1s remain source-bound, not a complete current B+A qualification.
   Owner HYG beforeproof5baf8776 remains matched on33136 and unadopted.
   Actual native TTL control was then attempted independently on737/test2:
   INFRA/UNQUALIFIED, receipt3/sourceheld, archive9e6b1bfa/resultd02689b0.
   Attestd failed required L atfixture3829 after accepted R; runner/TTL900 did
   not start and internal child cause is unrecorded. CleanupUNCONFIRMED holds
   test2/run28065dcd/dev27ino36966953/frozen. No retry/nextcomposed or extraSSH
   followed. Bounded diagnostic SOURCE3 is explicitly leased db90 byP6; guarded
   case-specific public observation/review/actualfacts must precede disposition.
   Bounded diagnostic source3 now returns at5db8185d/codef61ae: static3/PG0B12A4,
   Linuxcausal2PASS/archiveae4e3c90, no source writer remains and all3 go toP6.
   SAME source review is pending. Fixed readonly packetcdf18634/ZIP1da23ed148
   is reviewed separately beforefirstSSH; LinuxR2's5-member stdout archive has
   explicit missing-original-summary coverage, not a currentqual/native grant.
   SAME source3review6485 and fixedreadreviewbf4b are now CLOSED0/findings[].
   Root ONE actual fixedpublicread returned0/sourceheld at07:46, archiveb9c6d2a0:
   original6380 absent, B6prefix3 absent, DATAattrs matched; Root6394/6396 remain
   unclassified and legacy2hash/flock require freshchecks. Stage/uncertainty stay.
   Minimal fixeddisposition is preparing with SAMEeffectreview before any effect;
   no fresh900s/composed/currentqual/wholephase/deploy acceptance is inferred.
   Real900s
   TTL source proposalb5f10085/parent4775133f was explicitly released and
   contextually adopted at actual24aff872 from5f after claim/sync. Actual
   static30/TOML is GREEN, delta8/other23 held, deliveryac06/ZIP8b9e/parentae4c
   verify source31. All custody RETURNED to P6; SAME actual integrated review
   closes source31/current17bf context with zero findings. The real900s/native
   subject remains UNRUN. R8 is now actual clean pushed250a170b/codea7c7cc3e,
   source32 RETURNED to P6, preserving its direct RSS pin. Actual static31/TOML
   and original full bounded pre-gate are GREEN0; selected B18/A1 are UNRUN.
   Delivery335de0ca/ZIP3230e97c61/parentcf60a585 verify source and proofs.
   Three disclosed closed-control predicates extend383 otherwise exact baseline
   assertions; the same integrated reviewer and actual runtime remain pending.
   Protected projection findings still prevent whole gates/native acceptance.
   None is full26/native/B6 or phase acceptance.
6. DONE: P7 OpenMausBot scoped reference disposition is reconciled against exact6680;
   current source/control/license anchors, useful quota proof and killed mutant
   are retained. Actual runtime obligations stay in their own open rows.
7. After the prerequisite Phase5/6 acceptance, complete required exact-source whole
   gates, native/container acceptance and the B12 rehearsal. Schedule the one official
   portal sign-in/account/canary acceptance session only when the path is ready,
   under SIGNIN-AT-P7-P8-ACCEPTANCE-20261113.
8. Close the integrated independent review, verify the ordinary exact-head merge and
   required official release/deploy, present/register the exact Phase7 exit names from
   the existing requirements under EXIT-NAMES-P7-P8-20261113 (not yet registered),
   and update the report, HANDOFF and existing canonical memory.

The final phase remains OPEN until all required items actually pass. A previous
component gate, a prepared patch, or a deployment proposal cannot stand in for closure.
If a shared producer remains owned elsewhere, continue independent work and preserve
the dependency explicitly. User-only sign-in, credentials, paid calls, RouterOS and
LIVE actions are never inferred from the available test space.

## Allocated external-component obligation

Phase7 has one scoped OpenMausBot comparison obligation within the seventeen-project
allocation. It does not inherit the other projects' future-phase obligations.

Reuse pinned upstream `5e3b992` and existing source/license/comparison evidence in
`.cache/external-components-20261107/current-phase56/p6-openmausbot/`: 14 comparison
cases,16 existing selectors and28 retained capture-prefix matches. P7-relevant rows
are OMB-P6-01/02 (Claude quota/errors),09 (no-tools),10 (cleanup),12 (egress),13
(tree/activation) and14 (license). The P7 owner must link a useful completed finding
to the actual P7 consumed paths/controls and current exact source, qualify any changed
input and record the reviewed final disposition. The P6 evidence alone does not close
this Phase7 obligation. Status: **COMPLETED_REFERENCE_ONLY** on exact6680 after
current-source reconciliation; see [final disposition](openmausbot-reference.md).
Actual native security/installation/activation/account and whole-phase acceptance
remain OPEN; upstream runtime/dependencies were not selected.


- **P7 GUARDED DISPOSITION PREPARATION COMPLETE / SAME EFFECT REVIEW PENDING, 2026-11-25:** Sole CACHE writer returned custody to Root; exact core7583f127/host8ccc150b/program5b742a1e, manifest4be9c2ca/localZIP433ae58f/49 byteverified members in continuation-20261124/p7-test2-ttl-disposition-20261125. Actual static AST/Ruff/format/Mypy GREEN5; original Linux9/b42dd21e reused only unchanged exercised AST, new exact unknown-pair projection3/8def46d4 GREEN. Both original Gate summary/run.log/receipts archived before owned freshfreeze cleanup; Root parent01319d10 verifies all49 payloads and both8-member archives. Procedure requires fresh actual named flock, dead original6380, explicit absence of unknown6394/6396, all other post-case Root refusal with numeric facts, observer ancestry, current DATA legacy2 metadata hash, absent prefixes, FD-anchored staging plan and real deadlines; only owned namespace entries/uncertainty-last/namespace-last effects. No prefix deletion or DATA restoration. Resource30s/namespace2s unchanged; full post-entry kernel_guard duration on native UNMEASURED, refusal retained. SAME complete-effect review requested on exact final packet; no effect/extra target read/signal/native retry occurred. Incident737/test2/run28065/dev27ino36966953 and original INFRA remain HELD. Source3 already adopted P6 CODE1c6ce335; next original TTL900 readiness prepared independently, not a backend fix/pass. Actual900/composed/vendor/current full B+requiredA/HYG/PAPER/recovery/prior5+6/finaltrain/release/deploy remain OPEN.



- **P7 SAME EFFECT REVIEW OPEN2 / NEXT TTL SOURCE READY, 2026-11-25:** SAME p6_integrated_review read whole final4be9 effect procedure and published immutable review132cd648 with two P2 findings: fresh deadline check missing immediately before namespace timer rearm; failure-output exception can replace initiating refusal. No other substantive source finding in full read; original raw9+3 review was still pending at publication. Sole CACHE writer p7_finish_disposition fixes only these2 with actual Linux timerfd/broken-stream causal controls, preserving original4be9/433ae/7583 and real30s/2s. No effect/target access permitted before SAME successor CLOSED0 and Root decision; incident remains HELD. Separately next TTL e919 readiness manifestd60834ae/ZIP4f4bb4c7/5 bytes verified by Root89558ca7: original73 inputs71held+2exactsource3reviewed, command prepared only; original737 cause and TTL900 still UNPROVEN. Whole current qualification/composed/vendor/PAPER/recovery/prior5+6/train/release/deploy remain OPEN.



- **P7 P2 SUCCESSOR MEASURED / SAME FINAL EFFECT REVIEW PENDING, 2026-11-25:** Source92835f36/host8ccc unchanged, exact manifestba05c7ad/program5393d2fa/P2ZIP6e540280/27 byteverified by Root8ae4ddb8. Only OPEN132cd two findings repaired: fresh fast check immediately before timer rearm and primary/cause preservation when refusal output fails. Actual original Linux DIAG causal2/3bba1641 GREEN2 in0.003s with eight original archive members, clean737 receipt and owned freshfreeze cleanup. Same real timerfd before clears expiry/rearms2s and reaches ownleaf deletion; after DISPOSITION_DEADLINE retains leaf/readable expiry/remaining0. Actual closed-reader pipe before raises BrokenPipe instead of exit; after keeps initiating refusal/priorcause plus BrokenPipe secondary and exit3. Original9+unknown3 retained by exact AST reuse; old7583/4be9/433ae/OPEN132cd remain immutable. Static7 GREEN; native full post-entry kernel_guard2s still UNMEASURED and refusal unchanged. SAME successor review requested, no effect/new target read/native retry. test2/737 incident still HELD; nextTTL e919 readinessd608 remains unexecuted. Whole phase/prior5+6/currentfullQA/vendor/composed/PAPER/recovery/train/release/deploy OPEN.



- **P7 ACTUAL ONE DISPOSITION PRECHECK REFUSED / SOURCE STAT CONTRACT DEFECT, 2026-11-25:** Root read SAME successorC0 b6bdd2d7 on exactba05/core9283/host8ccc and recorded ONE decisioncf35fd38. Actual09:13:52.681-53.142 UTC remoteexit3/hostshell1/source737held, archive62a6204e/6CRC+byteverified by Root6dabe1c7. Prior6394/6396 explicitly ABSENT; freshRoot6404/PPID69/PGID=SID6404/birth33203044/UID0 caused ROOT_PROCESS_SINCE_CASE_UNRESOLVED at PRECHECK, before ALL_PREFLIGHT_COMPLETE or deletion. Namespace not removed; marker-retention UNCONFIRMED, exact secondary reason not emitted and not inferred. No extra target read/retry/signal/cleanup. Separately Root offline source read proves read_record.stat returns tuple while expected JSON stat is list: two direct equality consumers in public-record guard and retain_marker always reject identical records. This is a concrete additional source bug, not a claimed measured secondary cause or original737 backend fix. Same CACHE writer owns only bounded stat comparison/secondary-diagnostic successor and faithful real-record JSON Linux controls; disjoint fixed6404 public-read preparation reuses actual P6v5 generic mechanics without P6 facts. SAME specific reviews and new Root decision precede any future read/effect. test2/737 originalINFRA/frozen remain HELD; original900/composed/vendor/currentqualification/PAPER/recovery/wholephase/finaltrain/prior5+6/release/deploy OPEN.



- **P7 JSON STAT REPAIR GREEN6 / FIXED6404 READ PREPARED, 2026-11-25:** New exclusive sibling p7-test2-ttl-disposition-jsonstat-r1-20261125 has manifest06e53f08/core2ec95080/host1b04c03b/program9dbaf3a2/ZIP79b2f0b4(32bytes), Rootparent7cffb5bf. Exactly two record-stat comparisons normalize expected JSON list to tuple; all9 metadata fields/hash/freshFD remain, closed retention secondary emitted without replacing primary; actual6404pair added to explicit previous-unknown absence checks. Actual original Linux6/6aaf4bfe GREEN6/0.006s proves old real-record JSON mismatch and new positive/tamper refusals/retention secondary/known3; UID1000, not nativeRoot. Static5 GREEN; originalba05 ALL manifested files restored and verified, old62a refusal/reviews/logs immutable. Separate fixed6404 public-read packetbf463414/ZIPcc812099(18bytes), Rootparent471967e3, probe9ae7/host66dd/programbe69: exact P6v5 generic helpers/dependencies and actualLinuxdeb67 reused, original P7 facts retained. Fixed6404birth33203044 plus69 freshbirth, sameboot/ns/2s/15s; public executable/socket metadata only, no classification/ownership effect. SAME specific read review and SAME JSONSTAT successor review requested; no additional target read/effect occurred. Next composed e919 readiness547ceb3b/ZIPca475d83 keeps original32cells/Root180host480 with14of15 savedAST held, changedworker covered6485; prepared only. test2/737 remains HELD; TTL900/native32/vendor/currentwholeQA/PAPER/recovery/prior5+6/finaltrain/release/deploy remain OPEN.



- **P7 ACTUAL6404 READ / SAME-CHECK TRANSPORT ASSOCIATION GAP, 2026-11-25:** SAME readonly29fd/RootONE4f8b produced actual09:31:49.776-50.781 exit0/source737held, archive4594366a/7bytes and Rootparenta1c5890f. PID6404 absent; parent69/birth1083 owns stableSSHDbinary27:35786384 andTCP/TCP6LISTEN22. NEW outside-observerRoot6414/birth33310753 and6416/birth33310762 remain UNRESOLVED; observer6423 chain6422/6420/69/1. Publicrecords/DATAstat equal old snapshot; currentlegacy2hash unmeasured. No inference from timing/name/parent, signal/flock/delete/retry/native. Offline source confirms originalcheck_target validates hostname/UID/paths and returnsNone, no same-call remote ancestry; repeated newPID reads cannot repair association. Helper prepares minimal opt-in official owner-leased same-check numeric witness proposal, no CACHEproxy/commandrewrite/thirdSSH/defaultchange. JSONSTAT06e53/79b2 successor review remains pending; no effect before actual association/freshguards. R6b currente919 audite51d is UNREADY:source36=32held/4changed, oldreaderfc65 pinsA730/current13mismatch and realcurrentqualifyingB+requiredA/HYG missing. New bounded current-reader preparation only; no inventedSource0 or vendorinstall. test2/737 held and all actual900/composed/vendor/phase/train/release/deploy obligations OPEN.



- **P7 JSONSTAT SAME REVIEW CLOSED / TWO-PATH OFFICIAL TOOL REQUEST, 2026-11-25:** SAME reviewa26c4ae4 closes exact06e53/core2ec/host1b04/program9dba and actualLinux6/6aaf, no effect grant; Root read full artifact. No blind retry on fresh unresolved6414/6416. Concrete same-check witness proposal97dcbdca/ZIP09b747c8 preserves original command/default/validation/SSH/120s and adds only internaloptin closed2s self+recheckedancestry in the SAME remote call, no CLI/thirdSSH/CACHEproxy/argvrewrite/PIDwhitelist. Root requested actual P6 adoption or exclusive bounded release of linux_gate.py133d7f7d and test_linux_gate_router.pyd446f019 onCODE1c6; no tracked edits or retrospective association. Incident737 and future tested tool source W must have separate exact before/after identities. R6b current reader successor is independently being prepared with oldlegacy36/reviewchain retained, fixede919 current deltas and original fullqualification requirements; default stays NOT_READY until actualB+requiredA/HYG. Target remains HELD; all current native/phase/release/deploy obligations OPEN.

