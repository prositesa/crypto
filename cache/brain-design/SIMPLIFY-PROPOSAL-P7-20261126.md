# SIMPLIFICATION OF PHASE 7 (CLAUDE PROVIDER) (2026-11-26) - APPROVED

STATUS: APPROVED by the user 2026-11-26 («اعتمد»). Codex's APPROVED P7 PLAN REVISION (S1-S5) stays and is extended by AMENDMENT SIMPLIFY-P6-P7-P8-20261126 at the end of .cache/brain-design/PLAN.md. Also decided for Phase 7: retire providers/claude/prep.py, the runner's per-call env rebuild and the duplicated AR-B-11 module list as plan text for the code owner; in the single portal sign-in session the user signs Claude in through the portal into the brain account HOME, and the old trial Claude login is signed out and removed from trader-vps before any exchange key enters it (P17 LA-4).

Totals: ALREADY_DONE 8, DECIDED 3, KEEP 39, OBSOLETE 8, SIMPLIFY 27 (85 items).

## Approved P7 revision P7-S1..S5 and PR204's closure plan

This part covers the approved P7 revision (P7-S1..S5, brain PLAN 1883-1890) and PR204's closure plan (origin/claude/p07-lane:docs/evidence/phase-7/closure-plan.md, head d7b610564e, not merged). Codex has stopped Phase 7 and this review revises plans only. The five approved changes already remove the staging state machinery, the same-job re-verification and ARM emulation, so they stay. Two of them still carry older text: brain PLAN 1887 still says 'at most two jobs', and P7-S5 never writes down the standing changes approved later (ONE x86 whole gate plus ONE router A/B run in the final train, each mutant run once, the V-B verifier gate run once, no per-task arm64 or container leg). The heaviest remaining work is outside S1-S5 and grew after the approval. It is a multi-round, multi-review clean-up of a leftover test run folder on the throwaway trader-test2 container (CURRENT773, including the open DURABILITY-01 finding that asks for an fsync before each rmdir), plus three other heavy pieces: a custom R5/R6b admission reader, a chase after an 'about 3 s' runtime target for the account property test, and archive/review packaging after every small step. Cutting these unblocks Phase 7's native runs and loses no real protection. Kept unchanged: CLI output validation (the S01-S26 corpus is already on main), the official sign-in only through the portal, no credential reads or copies, bounded lifecycle, durable install with rollback, image and vendor hashes, and the prior Phase 5/6 acceptance.

Final verdicts: ALREADY_DONE 1, DECIDED 2, KEEP 16, OBSOLETE 2, SIMPLIFY 9

### Items that change the plan (approved)

**P7-CLOSURE/P7-S3: Explicit original Root install and lifecycle, without the cached UNKNOWN_HELD proposal** (plan closure-plan 18; brain PLAN 1887) -> **SIMPLIFY**
- Why: KEEP (already simplified): the terminal UNKNOWN_HELD state, the immutable-intent machinery and the broad restart hold are already dropped. One clarification: 'bounded child/reap/EOF handling' should be read as RULES-REVIEW #333's four sentences (no lock while waiting on the database; cancellation finishes its cleanup; errors are never swallowed; every child process is closed). #333 dropped the separate EOF, reap, empty-group and owner-recheck proofs.
- Change: Wording only: replace 'bounded child/reap/EOF handling' with '#333: every child process is closed, cancellation finishes its cleanup, errors are never swallowed'. Do not add separate EOF/reap/empty-group proof obligations.
- Protection that remains: Explicit authenticated Root authority, no deploy-UID privilege expansion, no duplicate or concurrent install, deadline plus group kill, truthful partial failure and restart reconciliation, immutable approved tree, rollback.
- Evidence: closure-plan 56-63: the native installer component is DONE on E0C1 (55 controls, test2, Root UID/GID 0), component-only; production invocation remains in item 4. readme-answers origin/main RULES-REVIEW-20261120 row #333.
- SKEPTIC CORRECTION (KEEP -> SIMPLIFY): The draft proposes a text change (replace 'bounded child/reap/EOF handling' with the four sentences of #333), so the verdict is SIMPLIFY, not KEEP. The change is right: readme-answers main row #333 drops the separate pipe-EOF, reap and empty-group PROOFS. Guard to add: #333 drops only those extra proof obligations, not B6's real behaviour tests (brain PLAN 931-932: grandchild survivor killed, SIG_IGN fake killed after 5 s, 10 MB on stderr without deadlock) or mutants M14-M16. Those are real orphan-kill and deadline protections and must stay. Also keep 'a concrete lifecycle design before implementation' (closure-plan 18) as one design, not a per-step gate.

**P7-CLOSURE/P7-S4: Linux x86 first, then native router targets: the 'at most two jobs' clause** (plan brain PLAN 1887 ('at most two jobs'); closure-plan 19, 76-77) -> **OBSOLETE**
- Why: The approved change itself stays: no ARM emulation, and native runs only through the closed --target selector. Only the job ceiling in the brain PLAN text is overtaken. The measured three-container probe (288 passed) set normal capacity to THREE simultaneous native jobs, one per phase, with Phase 7 on test2. The closure plan already says 'up to three'. The branch-only decision P7-FULL-CLOSURE-20261124 still says 'two-native-job ceiling'.
- Change: In brain PLAN 1887 replace 'at most two jobs' with 'one native job on Phase 7's dedicated test2 (never test/test3), three phases in parallel per ROUTER-THREE-CONTAINER-CAPACITY-20261124'. Keep the x86-first order and the current load observation per run.
- Protection that remains: Real target OS/UID/process/no-tools/secret boundaries on native hardware, official runner locks, real deadlines, trader-vps never a target, no RouterOS change by an assistant.
- Evidence: readme-answers origin/main 2324-2328 (ROUTER-THREE-CONTAINER-CAPACITY-20261124 measured outcome) and ROUTER-PHASE-DEDICATED-TARGETS-20261124 (Phase 7 = test2). origin/main scripts/linux_gate.py ROUTER_TEST_TARGETS includes test2/test3 (line 418).

**P7-CLOSURE/P7-S5: Proportionate qualifying workflow: write down the later standing changes** (plan closure-plan 20; brain PLAN 1887; brain PLAN section 6 lines 508-510; V-B 1325-1331; HB1 1337; HB5 1385-1388) -> **SIMPLIFY**
- Why: P7-S5 already uses full leg B plus the leg-A subset, the affected importers and reuse of GREEN results. It does not override the brain-plan text that Phase 7 still inherits: a whole gate per task plus arm64 for B6/B10 and container for B10/B12 (section 6); V-B 'strict gate twice; arm64; container; all mutations re-run'; HB1 'Re-run T-S1..T-S8 and C8-C14'; HB5 'run twice in container runs'. The approved P17-P20 and P9 amendments cut exactly these, but only for their own phases.
- Change: Add to P7-S5 the standing changes of AMENDMENT SIMPLIFY-P17-P20-20261126. (1) Per task: pre-gate plus import-graph focused legs with a receipt. (2) ONE x86 whole gate plus ONE router A/B run on test2 in the Phase 7 final train, started together on the same frozen commit (ROUTER-AND-LAPTOP-TOGETHER-20261121). This replaces the per-task arm64/container legs and V-B's 'twice/arm64/container'. (3) Each genuine mutant runs once on x86 leg B; recorded kills are reused; a mutant is rerun only when its subject, killing test, affected set or refusal path changed. (4) HB1: T-S1..T-S7 and C8-C14 are not re-run once green; canaries are planted only in sinks Phase 7 adds. (5) HB5: the P7 subset once on x86 (no second container run). M82-M84 run as x86 synthetic image controls plus the native image trial (owned by B10).
- Protection that remains: S01-S26 real behaviour, T-S1..T-S7 OS/no-tools/secret controls, every genuine mutation (once), the scope scan, ONE independent integrated review, the whole final-train gates on x86 and the router, exact-head merge/release.
- Evidence: .cache/p17-design/PLAN.md line 2130 (standing changes); brain PLAN AMENDMENT SIMPLIFY-P9-20261126 rows P9-CROSS/S6-MUTATIONS, P9-PROV-HOOK/V-B, P9-CROSS/HB5 (Phase 9 only); README origin/main line 222 (Phase 7 gate: B5 matrix, B6 fake-CLI tests with mutations, gates (a) and (b), B12 router acceptance).

**P7-CLOSURE/P7-PRIOR56: Formal Phase 5/6 closure is a final Phase 7 exit dependency, not a pause on independent work** (plan closure-plan 43-46, 241) -> **OBSOLETE**
- Why: Real phase-order dependency (CLOSE-IN-ORDER-5-THEN-6-20261119, AGENTS section 2). It fits the later AUTO-CONTINUE-ON-SYNC-WAIT-20261125, which allows independent Phase 7 work before formal 5/6 closure.
- Change: None.
- Protection that remains: No Phase 7 closure before actual full Phase 5 and 6 acceptance.
- Evidence: readme-answers origin/main 2137 (CLOSE-IN-ORDER-5-THEN-6-20261119) and the AUTO-CONTINUE-ON-SYNC-WAIT-20261125 section.
- SKEPTIC CORRECTION (KEEP -> OBSOLETE): The dependency half stays: formal Phase 5/6 closure before Phase 7 closure (CLOSE-IN-ORDER-5-THEN-6-20261119, readme-answers main 2137). The clause 'not a pause on independent work; continue each ready P7 step' (closure-plan 43-46) is overtaken. The draft relies on AUTO-CONTINUE-ON-SYNC-WAIT-20261125, but the later P5-REMAINING-BEFORE-ANY-PHASE-20261126 (on main) says Phase 5 remains the active task, Phase 6 starts after complete closure, and a phase is resumed only after an evidence-linked remaining-work ledger. Codex has also stopped Phase 7. Replacement: Phase 7 work resumes only on the user's word, first records that ledger, and formal 5/6 closure stays a final exit dependency.

**P7-CLOSURE/ITEM4-ADMISSION: R5/R6b strict admission reader (Source0/Source17 review chain b21-31bd-24e-858, 13/36 input coverage) before the one native vendor case** (plan closure-plan 96-111; status 294, 298) -> **SIMPLIFY**
- Why: A custom per-case reader that re-audits review records and Git input coverage before allowing one native run is a per-packet readiness gate. The user rejected such gates on 2026-11-25 ('Do not add per-packet readiness, independent-review, PLAN, archive packaging or rebuild gates'). AGENTS already requires the pre-gate plus focused legs with a source receipt before a native run. The reader is currently UNREADY and blocks the case (status line 294).
- Change: Run the vendor case from a detached frozen worktree on test2 once the standard pre-gate plus tool-selected focused legs are GREEN with a receipt on that exact head. Drop the R5/R6b reader, Source0/Source17 production and review-chain audits as prerequisites. Source review is covered by the ONE integrated review.
- Protection that remains: Run only from a frozen, pre-gated, receipted exact head (golden rules 4 and 6). ONE integrated review. All install/hash/rollback checks of ITEM4-INSTALL.
- Evidence: readme-answers origin/main 2377 ('Reaffirmed reuse and progress during Phase6 closure'); AGENTS section 4 'Independent review ... per-slice peer review is NOT a blocking requirement'; closure-plan 106-107 ('PLANONLY launches no job').

**P7-CLOSURE/EXIT-MUTATIONS: Genuine B5/B6 mutations (M01-M04, M27, M31, M61, M68; M14-M29, M35-M37, M58-M68, M73) and HB5** (plan brain PLAN 850, 941, 1385-1388; exit draft genuine_mutations_green) -> **SIMPLIFY**
- Why: All listed mutants test real behaviour (parsing, process kill, env leak, auth method, URL allow-list, PR_SET_DUMPABLE, server uid). None is a self-tamper donor. Only the repetition is heavy: HB5 runs them twice in container runs.
- Change: Each mutant once on x86 leg B. Reuse the recorded kills (S1/S2's four causal mutants included). Rerun only when its subject, killing test, affected set or refusal path changed. Check the restore by clean-tree identity, not by a gate rerun.
- Protection that remains: Every genuine mutant is killed once on the current subject.
- Evidence: .cache/p17-design/PLAN.md line 2130; brain PLAN P9-CROSS/S6-MUTATIONS (same rule, Phase 9).

**P7-CLOSURE/EXIT-PROPERTY4: Property file 4 (account changes only on USER_SWITCH) and the 'about 3 s' dev runtime target with its R12/R13 profiling chain** (plan closure-plan 136-151, 166-199; brain PLAN 935) -> **DECIDED**
- USER 2026-11-26: Property file 4 stays with all its examples and assertions; the 'about 3 s' time target is dropped from Phase 7, no further profiling or cost pairs unless the measured gate leg exceeds its own time limit.
- Why: The property is a real behaviour obligation and stays. The 'about 3 s' target is a test-runtime estimate, not a protection. Pursuing it produced NEVER-MERGE profiler runs, an fsync attribution (1159 calls), cost mutant pairs and fixture reuse work. The module already runs in 17.17 s, well inside the leg budget. The one source finding of that chain (private own-seal reparse in journal._append after strict validation) is a baseline REMOVE item ('re-verifying what the same owner just wrote') and its fix stays.
- Change: Keep property file 4 at the dev profile with all its examples and assertions. Drop the 'about 3 s' target from Phase 7. No further profiling, attribution or NEVER-MERGE cost pairs unless the measured gate leg exceeds its time limit. Keep the journal._append reparse removal (P6-owned file, one causal control).
- Protection that remains: Runner never selects an account; active account changes only on USER_SWITCH; real journal/fsync/recovery in the test.
- Evidence: origin/claude/p07-lane report.md 256-307 ('approximately3s dev target is NOT MET'; 54.10 s, then 34.14 s, then 17.17 s). closure-plan 173-199 (R13 own-seal reparse, P6 release 3ff360f2). Baseline origin/main line 16.
- SKEPTIC CORRECTION (SIMPLIFY -> NEEDS_USER): Dropping the 'about 3 s' target conflicts with a later approved decision. The '3 s at dev' cap is the standing law at brain PLAN 538. The user-approved P9 revision (PLAN-SIMPLIFY-P9-APPROVED-20261126) KEEPs it in row P9-CROSS/S6-PROPFILES ('a cost cap and adds no work ... the fourth (test_account_properties.py) belongs to B6 (Phase 7)'), and P9-SCORE-POOL/B3/ACCEPTANCE keeps the 3 s budget measured on the quiet x86 leg. Applying the approved form consistently means keeping the cap, while measured file 4 runs 17.17 s (closure-plan 147). So the 'adds no work' premise is false for file 4, and only the user can waive a cap he just approved. Recommended default: keep property file 4 with all its examples and assertions, record its measured dev time as an accepted exception (the cost is the real journal fsync it exercises), stop the R12/R13 profiling, attribution and NEVER-MERGE cost work, and keep the journal._append reparse removal with its causal control.

**P7-CLOSURE/EXIT-TTL900: Real 900 s sign-in TTL / 600 s idle control run natively (TTL900 case on test2)** (plan closure-plan 206-212, 224-229; brain PLAN 900, 934) -> **SIMPLIFY**
- Why: The plan's own test is 'TTL expiry kills the group' with fake CLIs. Proving the kill does not need 15 real minutes on the router. This native case started the test2 incident below and is still UNRUN.
- Change: Prove TTL and idle expiry at the runner boundary with the injected deadline (a real process-group kill of the fake login). Pin the configured values 900 s and 600 s with a static or equality test. Run that short case once in the final-train native run on test2. No real 900 s native wait.
- Protection that remains: Bounded sign-in session: expiry kills the whole group, the code is never logged, a second session gives BUSY.
- Evidence: brain PLAN 900 ('TTL 900 s, idle 600 s') and 934. closure-plan 224-229 ('real900s/native subject remains UNRUN').

**P7-CLOSURE/TEST2-DISPOSITION: Clean-up of the leftover test2 run folder (incident 737/run28065, CURRENT773 R1/R2/R3, finding CURRENT773-DURABILITY-01, unknown root PID absence checks, JSON-stat repair, same-call ancestry witness for linux_gate.py)** (plan closure-plan 206-223, 274-298; HANDOFF origin/main 181-216) -> **SIMPLIFY**
- USER 2026-11-26: Approved: one root-by-hand clean-up of the held test2 run folder after the usefulness proof (ROOT-IN-TEST-CONTAINERS-20261123); CURRENT773-DURABILITY-01 closed as not applicable to scratch folders; if it cannot be removed, the user restarts trader-test2 (RouterOS act).
- Why: trader-test2 is a throwaway test container holding only test runs and a test venv. Its leftover run folder carries no money, product data or secret risk. The procedure still requires: an fsync before every rmdir (DURABILITY-01), 2 s/30 s staged resume rounds (R2 stopped at 2236 removals), certified absence of unknown root PIDs 6394/6396/6404/6414/6416, a SAME review and a fresh Root decision for each effect, and a proposed change to the shared linux_gate.py. That is disproportionate (LEGENDARY-HOME-ROUTER-20261120), and it keeps test2 HELD, which blocks Phase 7's native runs.
- Change: Close DURABILITY-01 as not applicable: deleting scratch folders in a test container needs no durability, because a power cut that leaves part of the folder means the next clean-up removes the rest. Remove the leftover run folder once through the runner's ordinary owned clean-up of that exact recorded path (stay inside the run root, do not follow links, after that run's own processes are gone), with no fsync and no staged rounds. If that fails, record INFRA and ask the user once to restart or recreate trader-test2 (his RouterOS act). Drop the PID certification, per-effect reviews and Root decisions, and the same-call witness change to linux_gate.py.
- Protection that remains: trader-vps is never a target; deletion stays inside the owned run root without following links; real runner locks; any real runner defect (the attestd failure) is still diagnosed under its owner.
- Evidence: HANDOFF origin/main line 185 (DURABILITY-01: 'not observed P7 corruption'), 181 (R2 partial: removals 2236, 2 s expiry, namespace HELD). closure-plan 294-298 (unresolved 6414/6416, linux_gate.py witness request). AGENTS: test containers are throwaway; RouterOS acts are the user's.

**P7-CLOSURE/PER-PACKET-PROCESS: Per-step delivery manifests, ZIP/CRC and parent verification, SAME review per packet or effect, Root ONE decisions, NEVER-MERGE causal pairs as acceptance steps** (plan closure-plan 125-237, 274-298) -> **SIMPLIFY**
- Why: These are acceptance steps added on top of each small step. The user rejected per-packet readiness, review, archive packaging and rebuild gates on 2026-11-25, and AGENTS cancelled per-slice blocking review (2026-10-24) in favour of ONE integrated review. Golden rule 8 (reuse, do not repeat) applies. No real protection is lost: source identity is proved by the run receipt (lesson 12), and code quality by the one integrated review.
- Change: Keep a source receipt for each run that can support a merge and ONE integrated review before merge. Stop producing per-step ZIP/parent verifications, per-packet SAME reviews, Root ONE decisions and extra NEVER-MERGE cost pairs as conditions for the next step.
- Protection that remains: Exact frozen-source receipts, ONE integrated independent review, final-train gates.
- Evidence: readme-answers origin/main 2377; AGENTS section 4 'Independent review (user, 2026-10-24)'; AGENTS golden rule 8.
- SKEPTIC CORRECTION (REMOVE -> SIMPLIFY): Mostly right: per-step ZIP/CRC/parent verifications, per-packet SAME reviews and Root ONE decisions as gates fall under readme-answers main 2377 and the AGENTS cancellation of per-slice blocking review. But the bundle also removes the 'NEVER-MERGE causal pairs'. For a real source change (for example the journal._append reparse removal), that pair is the baseline's required 'causal control and one mutant' (baseline 22; NO GUESSING) and must stay. Corrected: keep one causal control plus one mutant per source change, recorded with its source receipt (lesson 12), and the ONE integrated review. Drop only the per-packet packaging, reviews, Root decisions and cost pairs whose only subject is test runtime.

**P7-CLOSURE/ITEM7-GATES: Exact-source whole gates, native/container acceptance and the B12 rehearsal after Phase 5/6 acceptance; one official portal sign-in/account/canary session** (plan closure-plan 241-244; brain PLAN 1202-1236) -> **SIMPLIFY**
- Why: 'Whole gates' and 'native/container acceptance' should follow the standing changes. The sign-in session is real and already decided. B12's dress rehearsal is native, not emulated (P7-S4). Account e-mail display follows RULES-REVIEW #142.
- Change: Whole gates = ONE x86 whole gate plus ONE router A/B run on test2 in the final train. Container checks = the read-only C8-C14 subset on the router plus B10's x86 synthetic image controls; no separate container leg. B12 rehearsal runs natively on test2 with real VmHWM measured. Prepare the sign-in/canary path so it runs in the single session of SIGNIN-AT-P7-P8-ACCEPTANCE-20261113. The tile shows the e-mail from 'claude auth status' each time or «غير معروف» (#142). The Claude canary/status feeds the single AI-health source (no separate P7 producer).
- Protection that remains: Official sign-in only through the portal relay, no credential copy, a real account check and first canary, truthful M§80 status, read-only C8-C14 on the router, market data unaffected.
- Evidence: readme-answers origin/main 2033 (SIGNIN-AT-P7-P8-ACCEPTANCE-20261113); RULES-REVIEW-20261120 #142; README origin/main line 222.

**P7-CLOSURE/B12-GEMINI-HALF: B12 router acceptance requires 'PREDICTION records from Claude, then Gemini' (Gemini is Phase 8)** (plan brain PLAN 1228, 1233; exit draft b12_read_only_shared_cycle_green) -> **DECIDED**
- USER 2026-11-26: Phase 7's B12 router acceptance covers Claude only (containers RUNNING, read-only C8-C14, one Claude PREDICTION record through the real core cycle, Claude tile, brain-only rollback, market unaffected); the Gemini PREDICTION record and tile move to Phase 8 acceptance.
- Why: This makes Phase 7 closure wait for Phase 8's Gemini producer, which Phase 8's own acceptance proves again. Moving it changes a phase exit, which needs the user's word (SPEEDUP item 11).
- Change: Recommended default: Phase 7's B12 acceptance covers Claude only (containers RUNNING, read-only C8-C14, one Claude PREDICTION record through the real core cycle, Claude tile, brain-only rollback, market unaffected). The Gemini PREDICTION record and tile move to Phase 8 acceptance on the same rollout. The core-cycle (B7/B8) dependency stays.
- Protection that remains: Real core cycle, read-only brain, rollback and market isolation are all still proven in Phase 7. Gemini is proven in Phase 8.
- Evidence: README origin/main line 222 (Phase 7 = Claude; B12 router acceptance) and the Phase 8 row (Gemini). origin/claude/p07-lane exit-checks-proposed.md row b12_read_only_shared_cycle_green ('Requires the real shared Gemini ... dependencies').

**P7-CLOSURE/B10-TWOBUILD: B10 acceptance: 'bundle builds twice with the same sha256'** (plan brain PLAN 1132; closure-plan 33 (Linux two-build proof at 0eb40fd6b4)) -> **SIMPLIFY**
- Why: The draft put this inside P7-EVIDENCE as KEEP, but it changes B10's acceptance. Consistent with approved P20/FN30-build: reuse the existing 0eb40fd6b4 two-build proof, and rerun it only if the bundle builder or its inputs change (golden rule 8). The protection that remains: record the tar sha256 and check it at receive and again before activation, plus the approved vendor hash.
- Added by the skeptic (missed by the draft).

### Unchanged or already delivered

| Item | Verdict | Note |
|---|---|---|
| P7-CLOSURE/P7-S1: Artifact staging: exclusive owned temp file, durable rename, clean up only our own temp (R | KEEP | KEEP (already simplified). This is exactly the simpler form the user chose in #325: no inode tracking, no HOLD/UNKNOWN states. |
| P7-CLOSURE/P7-S2: Verify the untrusted bundle bytes once at verify_bundle; drop same-job counterfeit checks  | KEEP | KEEP (already simplified). It applies the baseline REMOVE items: same-job re-verification and the in-process VerifiedBundle type/counterfeit checks with their donor tests. |
| P7-CLOSURE/P7-MEASURE: Measure before each simplification, with a causal control and one mutant | KEEP | The same rule as the baseline's 'measure before changing; each change gets a causal control and one mutant' (NO GUESSING). |
| P7-CLOSURE/P7-EVIDENCE: Reused evidence table (foundation A/B40919, PRE-lane, Router1521 diagnostic, Linux two-bui | KEEP | Reuse within each row's original scope, no replay. The Linux two-build proof already covers B10's 'bundle builds twice with the same sha256' (brain PLAN 1132). The later P17-P20 decision (FN30-build SIMPLIFY) drops any further two-build acceptance run. |
| P7-CLOSURE/ITEM1: User approval of P7-S1..S5 recorded | KEEP | The approval is real and sits in the canonical brain plan. But the decision records P7-FULL-CLOSURE-20261124 and P7-SIMPLIFICATION-APPROVED-20261124 exist only in readme-answers on PR204's branch, not on main. AGENTS requires decisions and rules to land on main. |
| P7-CLOSURE/ITEM2: Measure and simplify the P7-only installer/intake/test hunks; shared runtime integration | KEEP | KEEP (already simplified). S1/S2 are done. The six exact files are released to P6 for the runtime join; the remaining step is that owner's integration. |
| P7-CLOSURE/ITEM3: Official native installer component (55 controls on test2, E0C1), DCD census, Root ACK, gu | KEEP | Component evidence already obtained: reuse it and do not re-run it. Production invocation and release acceptance stay in item 4. |
| P7-CLOSURE/ITEM4-INSTALL: Approved-vendor brain Root channel on test2: baseline, install, restart/reconciliation; in | KEEP | This is the real durable install with rollback and the image/vendor hash protection the user asked to keep. One case covering baseline, install and restart is already the minimal form (no second synthetic case). |
| P7-CLOSURE/ITEM5-CHAIN: Integrate the Phase 6 runner/attestd/spawn-helper chain and the B7/B8/B9 and early-portal  | KEEP | Real: CLI output validation and a truthful runner across the actual composed chain. It depends on the P6 owner and PR31. The native attestd failure at fixture 3829 (child cause unrecorded) is a real defect in this chain: it needs a measured cause under its owner. |
| P7-CLOSURE/EXIT-S01-S26-PARSER: S01-S26 Claude parser/spec fixture matrix with CAPTURED S01, S02, S10/S11 (B5) | ALREADY_DONE | origin/main tests/fixtures/brain/claude_cli/s01..s26 (s01/s02/s10/s11 provenance CAPTURED), tests/unit/brain/test_cli_parsers.py, test_specs.py, test_login_corpus.py; commit 9956bf270b; foundation merge 9777d0c02. |
| P7-CLOSURE/EXIT-T-S1-T-S7: T-S1..T-S7: poisoned env, env allow-list, fds 0-2, fresh cwd, no-tools argv goldens, no cr | KEEP | Real OS isolation, no-tools and secret controls on the shipped invocation (no credential copy; OS isolation). Parts exist at unit level on main. The composed end-to-end run and the native UID /proc check (T-S7) on test2 remain. |
| P7-CLOSURE/ITEM6-OPENMAUSBOT: Allocated external-component obligation: OpenMausBot scoped reference (OMB-P6-01/02, 09, 1 | KEEP | Completed as REFERENCE_ONLY on exact 6680 with the useful quota comparison control, in line with the later phases' 'REFERENCE_ONLY with one recorded comparison'. It lives on the branch, not on main. Brain PLAN 1889 still says it 'stays OPEN'. |
| P7-CLOSURE/ITEM8-CLOSE: Integrated independent review, verified exact-head merge, official release/deploy, report/ | KEEP | Real phase-completion requirements (AGENTS section 2), done once in the final train. |
| P7-CLOSURE/ITEM8-EXIT-NAMES: Phase 7 exit-name draft: 14 phase names plus 3 common names | KEEP | SKEPTIC CORRECTION (SIMPLIFY -> KEEP): Refuted. Names are only labels, so trimming saves no work. The draft's list also silently drops router_native_container_green (native Root/UID/process checks and the read-only C8-C14 subset, a real OS-isolation group) beyond the five names its reason explains:  |
| P7-CLOSURE/HYG8-DEBT: Eight prepared HYG/owned-lifetime paths carried as Phase 7 affected-test debt; B31 interse | KEEP | Added by the skeptic (missed by the draft). |
| P7-CLOSURE/R8-CLOSED-CONTROL: R8 TTL source: 'three disclosed closed-control predicates extend 383 baseline assertions' | KEEP | Added by the skeptic (missed by the draft). |
| P7-CLOSURE/B12-RUNBOOK-BR5: B12 runbook section in deploy/router/README.md and BR5 memory numbers from measured VmHWM | KEEP | Added by the skeptic (missed by the draft). |

### Open questions raised by the reader (settled by the approval note or left to the phase owner)

- B12-GEMINI-HALF (NEEDS_USER): should Phase 7's B12 router acceptance cover Claude only, with the Gemini PREDICTION record and tile moved to Phase 8 acceptance? Recommended: yes; the core-cycle dependency stays.
- If the runner's ordinary owned clean-up cannot remove the leftover test2 run folder, the remaining step is a restart or recreation of trader-test2. That is the user's RouterOS act and should be asked once (no new decision; existing rule).
- The 'eight prepared HYG/owned-lifetime paths' (closure-plan 85-87) are carried as Phase 7 affected-test debt. If they are closed-owner or lifetime-registry fences, they fall under the baseline REMOVE list (P6's fence removal) and are not P7 debt. The P6 owner should confirm by reading the paths.
- The two P7 decision records (P7-FULL-CLOSURE-20261124, P7-SIMPLIFICATION-APPROVED-20261124) exist only on origin/claude/p07-lane. When Codex resumes Phase 7 they should land on main docs-only, with the 'two-native-job ceiling' wording marked superseded.
- The trimmed exit-name list (ITEM8-EXIT-NAMES) takes effect only with the user's word at Phase 7 closure, under EXIT-NAMES-P7-P8-20261113.

## Claude parts of brain plan tasks B5, B6 and B11 (plan lines 814-949, 1140-1201)

This part covers the Claude pieces of the brain plan: B5 (parsers, spec, fixtures), B6 (runner and Claude provider) and B11 (portal sign-in and account switch). It also checks whether the approved P7-S1..S5 revision and PR204's closure plan still agree with the later decisions. B5 is already delivered on origin/main: the CAPTURED S01, S02, S10 and S11 cells are there and all 8 B5 mutants are recorded KILLED. AMENDMENT 6 moved B6's process half (spawning, slots, PTY sign-in, sweep, tree probe) into attestd and the IMAGE helper, and that code is on main, so the runner-side spawner text and the SCOPE-PROC grant rows are obsolete. B11 has not been built anywhere; P7 only needs its Claude sign-in, account and status surface for the one acceptance session. The main cuts: retire test-only duplicates (the providers/claude/prep.py parity copy, the runner's per-call env rebuild, and an AR-B-11 module list that repeats the SCOPE-PROC/SCOPE-NET rules); dedupe the mutants and run each once on x86; run ONE whole x86 gate plus ONE test2 router A/B in the final train (three native jobs, P7 on test2 only); and drop the 3 s property chase, the real-time 900 s TTL job and the test2 incident ceremony (root cleanup is allowed in test containers; one integrated review). Every real protection stays: no-tools lockdown, the secret and env allow-lists, never reading credential files, the URL and password refusals, no retry, no automatic account switch, kernel peer checks, uid separation, image and tree pins, canary health and recovery.

Final verdicts: ALREADY_DONE 7, DECIDED 1, KEEP 23, OBSOLETE 6, SIMPLIFY 18

### Items that change the plan (approved)

**P7-BRAIN/B5-MUTATIONS: Mutations M01-M04, M27, M31, M61, M68** (plan 853) -> **SIMPLIFY**
- Why: All eight are recorded KILLED, each by its intended named test.
- Change: Reuse the kills. A mutant reruns once on x86 leg B only when its subject, killing test, import-graph affected set or refusal path changes (lesson 46).
- Protection that remains: Recorded kills for an API-key sign-in accepted, a throttle read as quota, the URL allow-list removed and a password prompt not refused.
- Evidence: .cache/brain-impl/B5/results.json: M01 5 failed, M02 17, M03 6, M04 42, M27 8, M31 4, M61 7, M68 6, all KILLED.
- SKEPTIC CORRECTION (ALREADY_DONE -> SIMPLIFY): .cache/brain-impl/B5/results.json records all 8 KILLED, but on 2026-10-19 source. M68's subject (_PASSWORD_PROMPT in brain_cli.py) changed in 6183eda965 on 2026-10-29, after that record (plural password/passphrase). Under the standing rule M68 therefore runs once on x86 leg B, counted once with the B6 overlap. Reuse the other seven only after git log shows their subject and killing test unchanged since 2026-10-19. The later brain_cli commits b3ab9a91dd, 2d9dc1dc94, ee60b0f184 and bbe6167f79 touch other providers or add functions.

**P7-BRAIN/B6-EXEC-FILES: Runner-side spawn.py, pty_signin.py, slots.py, accounts.py, probes.py, sweep.py; CallSpawner, SlotPool, AccountDirs, probe_static, sweep_orphans** (plan 861-869) -> **OBSOLETE**
- Why: Brain AMENDMENT 6 makes attestd (uid 1120) and the root IMAGE spawn helper the execution owners: spawn, slots, run dirs, PTY sign-in, tree check and orphan retirement. The runner only admits, correlates and talks to core over the link. That code is on main (Phase 6 owner).
- Change: Rewrite the B6 file and name list as: runner = admission, correlation, link, status relay. For Claude, P7 keeps only the deciders.toml claude_cli row and the end-to-end proof through the real chain.
- Protection that remains: All the process protections stay, at attestd and the helper: setpriv/prlimit wrapper, slots (max_concurrent 3, per_provider 1), RSS cap, outer timeout, group kill, account-dir lstat.
- Evidence: PLAN l.1568-1570 (AMENDMENT 6 B6/B10); origin/main runner.py docstring l.1-10; src/trader_safebox/attestd/{slots.py,signin.py,spawn_profile.py,live_watch.py}; deploy/router/brain_spawn_helper.py; deciders.toml [limits].

**P7-BRAIN/B6-ENV-ASSERT: Step 4: build_env then assert ENV_FORBIDDEN absent, per call** (plan 882) -> **SIMPLIFY**
- Why: Under AMENDMENT 6 attestd's frozen launch profile builds the real child env. The runner rebuilds a constant-only env on every call and throws it away, only to catch a bad path. That duplicates checking constants the same owner just produced.
- Change: Validate the forbidden-name rule once, where the spec and profile are defined (test_specs plus the attestd profile load), and drop the per-call runner rebuild and assert. To settle: confirm in one read that attestd's profile load refuses an env row with a forbidden name.
- Protection that remains: Constant-only env with no parent env (SCOPE-ENV), the ENV_FORBIDDEN names/prefixes/suffixes, T-S1/T-S2, mutants M18/M19/M29; the API-key and OAuth-token envs never reach the CLI.
- Evidence: origin/main runner.py l.145-148; supervisor/env.py docstring ('AMENDMENT 6 keeps the actual CLI environment under attestd's frozen launch profile'); brain_specs.py l.261-296; deciders.toml claude env row.

**P7-BRAIN/B6-EXEC-PIPELINE: Steps 3, 5, 6, 7, 10: stage run dir, setpriv/prlimit spawn, drain caps, lockdown/RSS watch, outer timeout and group kill, delete run dir** (plan 881, 883-885, 888) -> **OBSOLETE**
- Why: These are no longer runner work: AMENDMENT 6 gives them to attestd and the root helper, and that code is on main.
- Change: Point these steps at attestd and the helper. For Claude, P7 proves them only end to end (S01-S26 through the real chain).
- Protection that remains: Unchanged at the executor: no-tools lockdown watch on the init event, output caps, RSS cap, deadline, group kill with SIGKILL escalation, fresh cwd.
- Evidence: PLAN l.1570; origin/main attestd/live_watch.py, tool_watch.py, drain.py; deploy/router/brain_spawn_helper.py (pdeathsig/prlimit).

**P7-BRAIN/B6-SCOPE-GRANTS: EARLY_BRAIN_GRANTS 'exactly 3 rows' incl. SCOPE-PROC spawn.py; one pinned restricted row; Must-NOT 'second SCOPE-PROC row'** (plan 906-909, 913-916, 947) -> **OBSOLETE**
- Why: The spawner lives in attestd/helper (AMENDMENT 6). On main the table has 12 exact SCOPE-NET rows (attestd, core link, sign-in relay, STATUS) and no restricted row.
- Change: Replace with: the harness holds no SCOPE-PROC row at all; new rows only for the exact named endpoints, as on main.
- Protection that remains: Tripwire tables still grow only by named rows; package docstring check stays.
- Evidence: origin/main tests/architecture/rules/scope_brain.py docstring ('The spawner remains held; no SCOPE-PROC row or restricted grant is added'), EARLY_BRAIN_GRANTS l.39-145, PINNED_BRAIN_RESTRICTED = () l.147.

**P7-BRAIN/B6-AR-B-11-SPAWN: Import contract AR-B-11-SPAWN (providers may not import supervisor, subprocess, multiprocessing, pty, socket, ssl, websockets)** (plan 917-920) -> **SIMPLIFY**
- Why: The module list repeats the existing scope rules: SCOPE-PROC already flags subprocess, multiprocessing and pty, and SCOPE-NET flags socket, ssl and websockets, everywhere without a grant. Providers have no grant. Only the providers-to-supervisor layering edge is new.
- Change: Keep at most one contract line forbidding trader_harness.providers from importing trader_harness.supervisor; drop the duplicated module list and its extra violating fixture.
- Protection that remains: SCOPE-PROC/SCOPE-NET findings for any provider import of process or network modules; AR-R-01, SW-4, AR-B-01-NOCRED and AR-T-NOKEYRING unchanged.
- Evidence: origin/main tests/architecture/rules/scope.py l.120-122 (net modules), l.163 (subprocess, multiprocessing, pty); scope_brain.py (no provider grant).

**P7-BRAIN/B6-CLAUDE-PREP: providers/claude/prep.py (Claude pre-call metadata check)** (plan 863) -> **SIMPLIFY**
- Why: On main, prep.py has no production consumer: only tests import it, as a 'reference oracle' kept in parity with attestd spawn_profile. The real pre-call check before spawn is attestd's, driven by the deciders.toml account rows. That is two implementations of one check.
- Change: Keep one implementation: attestd spawn_profile, tested directly. Move any genuine case from test_prep_claude.py into the attestd tests, then retire prep.py and its parity tests. Keep providers/claude/status.py, the runner's status report, which item 5 wires.
- Protection that remains: Before every spawn the helper/attestd lstat-checks .claude as 0700, the credential file as 0400/0600 and the owner, with no symlinks and no content read.
- Evidence: git grep on origin/main: providers.claude prep imported only by tests/unit/brain/test_prep_claude.py:19, tests/unit/brain/test_account_matrix.py:26, tests/safebox/attestd/test_spawn_profile.py:25; providers/claude/__init__.py ('reference oracle of the privileged pre-call check'); attestd/spawn_profile.py l.38, l.389; deciders.toml claude account row.

**P7-BRAIN/B6-PROPERTY-4: Property file 4 (active account changes only on USER_SWITCH; runner never selects) and its ~3 s dev-runtime target** (plan 935; standing law 535) -> **SIMPLIFY**
- Why: The property is a real protection: no automatic account switch, under the vendor terms and the user's rule. The ~3 s runtime is a convenience budget, not a protection, yet the closure plan spent rounds of profiling and NEVER-MERGE causal pairs chasing it.
- Change: Keep the property as it is. It passes on correctness; record its measured time as information only. Do no more timing attribution or causal-pair work for this budget. The thorough profile runs once at the verifier, and only if the subject changed.
- Protection that remains: No automatic account switch; the runner never chooses an account.
- Evidence: closure-plan.md l.137-153 (54.10 s, then 34.14 s, then 17.17 s; 'About 3 s remains unmet'), l.167-200 (R12/R13 attribution), on origin/claude/p07-lane, not merged; exit-checks-proposed.md property_file_4_green ('adds no new statistical threshold'); PLAN l.1955 (P9-CROSS/S9-GATE-COST).
- SKEPTIC CORRECTION (SIMPLIFY -> SIMPLIFY): The draft's 'record time as information only' conflicts with an approved later decision. The P9 item file (approved by PLAN-SIMPLIFY-P9-APPROVED-20261126) marks P9-CROSS/S6-PROPFILES 'Exactly four property files, each about 3 s at the dev profile' as KEEP and names test_account_properties.py (B6/Phase 7) explicitly. P9 B3 acceptance keeps the 3 s cap, measured on the quiet x86 Linux leg. Consistent form: keep property file 4 and its ~3 s cap, measured once on the quiet x86 Linux leg. Drop further NEVER-MERGE causal pairs, profiling and archive rounds. Fix the gap from the cause already measured (R12: 1159 real fsync calls, 18.4 s self in the account window, closure-plan l.166-171). If the cap cannot be met without changing what the property protects (only USER_SWITCH changes the active account), take it to the user.

**P7-BRAIN/B6-MUTATIONS: Mutations M14-M29, M35-M37, M58-M68, M73** (plan 937) -> **SIMPLIFY**
- Why: M27, M61 and M68 are in both the B5 and B6 lists and are already killed under B5. Under AMENDMENT 6 most process subjects now live in the helper or attestd.
- Change: Count M27, M61 and M68 once (reuse the B5 kills). Run each remaining mutant once on x86 leg B against its current subject: helper/attestd for M14-M21, M25-M26, M60, M63; spec/attestd for M22-M24, M29; runner for M35, M36, M73; static rules for M66-M67. Reuse kills Phase 6 already recorded. Rerun only on changed input. No container run and no second run.
- Protection that remains: Every listed fault still has a killing test.
- Evidence: PLAN l.853 vs l.937 (overlap); .cache/brain-impl/B5/results.json; AMENDMENT SIMPLIFY-P17-P20-20261126 standing changes; PLAN l.1946 (P9-CROSS/S6-MUTATIONS).

**P7-BRAIN/B6-ACCEPTANCE: GATE (a) and (b) GREEN; (b) = arm64 leg** (plan 939; 510) -> **SIMPLIFY**
- Why: Emulated arm64 is forbidden. main's arm64 command already runs natively, the Phase 7 target is test2, and the final train runs once.
- Change: Per change: the pre-gate plus import-graph focused legs (full leg B plus the leg-A subset) with a receipt. Final train: ONE whole x86 gate plus ONE router A/B run on --target test2, started together on the same frozen commit, with the arm64 spot check inside that router run.
- Protection that remains: Native target-hardware proof, receipts, exact source identity.
- Evidence: P17 proposal CROSS/GATE-B-ARM64 (main linux_gate.py l.5784 native); ROUTER-PHASE-DEDICATED-TARGETS-20261124; ROUTER-AND-LAPTOP-TOGETHER-20261121; AGENTS FINAL TRAIN.

**P7-BRAIN/B11-SIGNIN-ACCOUNT-ROUTES: Portal write routes for Claude: add account, signin start/code/cancel, activate, signout, delete, enable/disable, test (canary); paired device, Host/Origin/CSRF, 1:1 brain.* verbs** (plan 1142, 1146-1147) -> **SIMPLIFY**
- Why: The user signs in once 'through the portal's official sign-in path' at the acceptance session, so P7 needs these routes. They are built nowhere yet, but the core-to-runner-to-attestd relay they call is on main.
- Change: None. Reuse the main relay; do not add a new socket module (EARLY_PORTAL_GRANTS stays empty).
- Protection that remains: Paired-device writes, Host/Origin/CSRF checks, no state-changing GET.
- Evidence: origin/main src/trader_dash holds only __init__.py and py.typed; no '/api/v1/brains' in src on main or any origin branch (searched); relay on main: supervisor/control_worker.py, account_control.py, attestd/signin.py, sys/service/brain_admin.py; PLAN l.1866-1870 (PORTAL-REACT-TS).
- SKEPTIC CORRECTION (KEEP -> SIMPLIFY): The draft's evidence 'built nowhere yet ... no /api/v1/brains on any origin branch' is wrong. origin/claude/p6-portal (head 586da4d173, not merged) has src/trader_dash/app.py, security.py, pairing.py and server.py: paired-device HTTP composition with Host/Origin/Sec-Fetch/X-Trader-CSRF checks, GET /api/v1/brains/{p} and POST /api/v1/brains/{p}/disable. P7 should add only the Claude account, signin start/code/cancel, activate, signout, delete and test (canary) routes on that composition after it merges, with no second pairing/CSRF layer. Paired-device writes, Host/Origin/CSRF, no state-changing GET and 1:1 brain.* verbs all remain.

**P7-BRAIN/B11-TESTS: Route auth, Host/Origin/CSRF, no type=password, code never logged, SSE relay, Arabic RTL, no external URL, QUOTA warning, UNAVAILABLE byte-exact** (plan 1181-1189) -> **SIMPLIFY**
- Why: Real web-attack and secret tests, and cheap.
- Change: None.
- Protection that remains: Unchanged.
- Evidence: PLAN l.1181-1189.
- SKEPTIC CORRECTION (KEEP -> SIMPLIFY): The generic portal tests (route auth, Host/Origin/CSRF, pairing, SSE relay, no external asset URL, Arabic/RTL) are P6 portal work on origin/claude/p6-portal (tests/unit/dash/test_security.py, test_app.py, test_pairing.py, test_assets.py, test_http_static.py; not merged). Reuse them; do not write them twice. P7 adds only the sign-in-specific tests: template scan for type=password in the new sign-in/switch templates, code never in logs, sign-in SSE relay, QUOTA warning text, and the byte-exact UNAVAILABLE sentence.

**P7-BRAIN/B11-MUTATIONS: M80, 'portal route reaches a runner', 'write route without CSRF'** (plan 1191) -> **SIMPLIFY**
- Why: Same standing change as P17/P9.
- Change: Each runs once on x86 leg B; rerun only when its subject, killing test, affected set or refusal path changes.
- Protection that remains: Each fault still has a killing test.
- Evidence: AMENDMENT SIMPLIFY-P17-P20-20261126 standing changes.

**P7-BRAIN/B11-ACCEPTANCE: GATE (a), (b) and (c) GREEN** (plan 1193) -> **SIMPLIFY**
- Why: No emulated arm64. The container leg belongs to B10/B12 image checks (standing law l.510 lists container only for B10/B12, and the Phase 9 revision deleted it for its tasks).
- Change: Per change: the pre-gate plus focused legs with a receipt. ONE whole x86 gate plus ONE test2 router A/B run in the final train. No separate container leg for B11. Acceptance also needs the user's single official portal sign-in.
- Protection that remains: Native proof in the final train; the user's own sign-in act.
- Evidence: PLAN l.510, l.1944 (P9-CROSS/S6-GATE-ARM64-CONTAINER); SIGNIN-AT-P7-P8-ACCEPTANCE-20261113.

**P7-BRAIN/HB-CLAUDE: HB1-HB5 hardening round as applied to Claude (HB5 'run twice in container runs')** (plan 1200; 1334-1381) -> **SIMPLIFY**
- Why: Apply the approved P9 form: no separate round.
- Change: HB1: plant canaries only into the sinks P7 adds (PTY sign-in relay, status report, portal sign-in JSON/SSE, argv/env). HB3: S01-S26 once at the parser boundary (B5, done). HB4: belongs to the P9 AAL suite. HB5: each Claude mutant once on x86, not twice in container runs. One independent reviewer maps each HB case to an existing test before closure.
- Protection that remains: Secret canaries, injection corpus, the ABSTAIN rule and storm bounds all remain covered.
- Evidence: PLAN l.1379; l.1948-1953 (P9-CROSS/S8-HEADER, HB1, HB3, HB4, HB5).

**P7-BRAIN/P7-S4: Linux x86 first, then official closed test/test2/test3 targets, 'at most two jobs'** (plan 1887; PR204 closure-plan l.20) -> **OBSOLETE**
- Why: The brain-plan wording is overtaken. Phase 7 uses test2 only, with no borrowing. Normal capacity is now three simultaneous native jobs, one per phase. The final train's x86 gate and router run start together. PR204's closure plan already says 'up to three'; the two P7 sources disagree.
- Change: Rewrite as: x86 focused legs per change; native only on --target test2, one P7 job at a time beside P5's and P6's own containers; the final-train x86 whole gate and test2 A/B start together on one frozen commit; no emulation, no trader-vps, no RouterOS act.
- Protection that remains: Native target proof, runner locks, production isolation, measured load from the runner.
- Evidence: readme-answers ROUTER-PHASE-DEDICATED-TARGETS-20261124; ROUTER-THREE-CONTAINER-CAPACITY-20261124 measured outcome (288 passed; 'Normal capacity is now THREE'); ROUTER-AND-LAPTOP-TOGETHER-20261121.

**P7-BRAIN/P7-S5: Proportionate qualifying workflow (qualify.py, full B plus file-I/O A, affected importers, reuse GREEN)** (plan 1887; PR204 closure-plan l.21) -> **SIMPLIFY**
- Why: Consistent with LEGENDARY-HOME-ROUTER, but it lacks the later standing changes.
- Change: Add: ONE x86 whole gate plus ONE test2 router A/B in the final train; each mutant once on x86 leg B, rerun only when its subject, killing test, affected set or refusal path changed; the verifier runs the gate once, not twice; HB5's second container run is cut.
- Protection that remains: S01-S26, T-S1-T-S7, genuine mutations, integrated review, exact-head merge and release.
- Evidence: .cache/p17-design/PLAN.md AMENDMENT SIMPLIFY-P17-P20-20261126 standing changes; brain PLAN AMENDMENT SIMPLIFY-P9-20261126 l.1895.

**P7-BRAIN/CP-PARALLEL-CONTINUE: Closure plan: 'Formal Phase5/6 closure is ... not a blanket pause on independent work. Continue each ready P7 step'** (plan PR204 closure-plan l.44-47) -> **OBSOLETE**
- Why: Overtaken by the order rules: Phase 5 is the active task and Phase 6 starts after its complete closure. The user stopped Phase 7 on 2026-11-26, as this task relays (no separate readme heading found), and only plan revision runs now.
- Change: Replace with: P7 code work resumes after Phases 5 and 6 close in order; until then only this plan revision.
- Protection that remains: Phase order and dependencies.
- Evidence: readme-answers P5-REMAINING-BEFORE-ANY-PHASE-20261126, CLOSE-IN-ORDER-5-THEN-6-20261119, PLANS-TOP-DOWN-CLAUDE-20261126.

**P7-BRAIN/CP-TEST2-DISPOSITION: test2 incident 737/CURRENT773 disposition machinery (fresh flock, unknown root PID witnesses 6394/6396/6404/6414/6416, JSONSTAT successor, linux_gate same-check witness proposal, CURRENT773-DURABILITY-01 fsync-before-rmdir, SAME reviews)** (plan PR204 closure-plan l.207-237, l.275-299; HANDOFF origin/main l.183-216) -> **SIMPLIFY**
- Why: trader-test2 is a throwaway test container holding only test runs and the test venv. The held namespace is test scratch, so durability of removing it protects no trade data. The user allows root by hand in the test containers for cleanup, after proving the item is useless, and requires every run's leftovers to be removed.
- Change: Do one root-by-hand cleanup of the held run namespace after the usefulness proof the decision requires (not referenced in HANDOFF, receipts or .cache; not a mount or root-dir). Close CURRENT773-DURABILITY-01 as not applicable. Drop the same-check witness proposal for scripts/linux_gate.py. Diagnose the original product failure (attestd refused at fixture 3829 after accepted R; runner/TTL never started) by measurement in the next normal run.
- Protection that remains: No tests in trader-vps, receipts, the measured-cause rule; the product's durable-commit rules are untouched.
- Evidence: readme-answers ROOT-IN-TEST-CONTAINERS-20261123, CLEAN-AFTER-EVERY-RUN-20261123, LEGENDARY-HOME-ROUTER-20261120; AGENTS router list (trader-test2 holds only /data/test-runs and /data/test-venv); HANDOFF l.185 (CURRENT773-DURABILITY-01 concerns the disposition helper).
- SKEPTIC CORRECTION (OBSOLETE -> SIMPLIFY): OBSOLETE needs a later overriding decision, but ROOT-IN-TEST-CONTAINERS-20261123 and LEGENDARY-HOME-ROUTER predate the 2026-11-25 machinery. That makes the machinery disproportionate, not overtaken. The draft's cleanup step also breaks the decision's own condition: the namespace IS referenced in HANDOFF (held run28065/dev27ino36966953), and its attestd child logs may hold the unrecorded cause of the 737 failure (refused at fixture 3829), which matters under NO GUESSING. Safer form: copy its logs and receipt compactly into canonical .cache (CLEAN-AFTER-EVERY-RUN), release the HANDOFF hold, then one root-by-hand removal. Drop the PID witnesses, JSONSTAT successor, linux_gate same-check witness proposal, fsync-before-rmdir successor and SAME reviews. Close CURRENT773-DURABILITY-01 as not applicable (test scratch, no trade data).

**P7-BRAIN/CP-EVIDENCE-CEREMONY: Per-step SAME reviews, 'Root ONE decision' records, Root-parent CRC/byte re-verification of own archives, admission readers R5/R6/R6b and Source0/Source17 cohort certificates** (plan PR204 closure-plan l.79-122, l.123-238) -> **SIMPLIFY**
- Why: Per-slice review is not blocking; one integrated review closes. Re-checking archives the same owner just wrote is the baseline's REMOVE item. Reuse is already decided by the pre-gate import graph and the FINAL TRAIN delta rule.
- Change: Keep receipts before and after each run (golden rule 4, lesson 12), detached frozen worktrees, one compact archive in the canonical .cache, and ONE integrated review at the final train. Remove the per-read and per-packet SAME reviews, the ONE-decision records, the Root-parent re-verification of own archives, and the bespoke admission readers and cohort certificates.
- Protection that remains: Exact source identity, honest RED/INFRA records, one independent integrated review before merge.
- Evidence: AGENTS section 4 'Independent review (user, 2026-10-24)' and 'Lean agent use'; simplification-baseline.md 'Re-verifying what the same owner just wrote in the same job'; AGENTS FINAL TRAIN delta rule.

**P7-BRAIN/CP-TTL900: Native real-time 900 s sign-in TTL control on test2** (plan PR204 closure-plan l.207-212, l.225-235; PLAN l.900, l.934) -> **SIMPLIFY**
- Why: The TTL is a real protection, but a 15-minute real-time native job is heavy. Its earlier attempt grew into the 737 incident. Expiry behaviour can be proven without waiting the real value.
- Change: Prove 'TTL expiry kills the group' on x86 with the fake CLI and an injected clock. Run one native group-kill-on-expiry case on test2 through a test profile with a short ttl_ms on the same code path. Pin the 900 s / 600 s values with a constant test. No separate real-time 900 s native job outside the final train.
- Protection that remains: Sign-in sessions still expire at 900 s / idle 600 s and the group is killed.
- Evidence: deciders.toml claude login ttl_ms 900000, idle_ms 600000; AGENTS golden rule 3.

**P7-BRAIN/CP-EXIT-NAMES: Proposed 14 Phase 7 exit names plus 3 common** (plan PR204 docs/evidence/phase-7/exit-checks-proposed.md; closure-plan l.246-249) -> **SIMPLIFY**
- Why: EXIT-NAMES-P7-P8-20261113 draws names from B5, B6, B12, M79 and M80 and creates no new gate. Four proposed names restate general closure conditions that every phase already needs.
- Change: Keep the product names (parser, runner, os/no-tools/secrets, tree install, install/restart/rollback, portal account/canary/status, router native, B12 cycle). Fold property_file_4_green into runner_scenarios_green. Drop prior_phase_5_6_green, openmausbot_reference_complete, integrated_source_review_green and verified_merge_release_deploy_green as exit rows; they stay closure conditions under the AGENTS phase-complete rule and COMPONENT-PHASE-EXIT.
- Protection that remains: Prior-phase, review, merge, release and component obligations still block closure.
- Evidence: readme-answers EXIT-NAMES-P7-P8-20261113; exit-checks-proposed.md table (on branch PR204, not merged).

**P7-BRAIN/CP-HYG8-DEBT: P7 qualification waits on the unadopted HYG8/owned-lifetime overlay ('B31 intersects all HYG8 ... owner adoption needed before that original affected run')** (plan PR204 closure-plan l.85-87, l.191-193, l.205; HANDOFF origin/main ~l.318, l.340) -> **OBSOLETE**
- Why: WAVE-B-AND-START-MARGIN-TO-CODEX-20261123 says removing the self-tamper fences with their tests 'also removes the risk<->store import cycle and the inherited HYG findings'. P7 should not hold its B31 qualification for HYG8 adoption; it requalifies once wave B lands. To settle, read the HYG8 delivery manifest (fac9b711) and confirm its paths are in wave B's removal set; any path that is not stays KEEP.
- Added by the skeptic (missed by the draft).

**P7-BRAIN/B11-READ-ROUTES: B11 read routes GET /api/v1/brains, /brains/stream (SSE), /brains/{p}; enable/disable; POST .../{p}/cli/activate** (plan 1145-1146) -> **SIMPLIFY**
- Why: GET /api/v1/brains/{p} and POST .../disable already exist in P6's portal on origin/claude/p6-portal (not merged). Reuse them; do not rebuild. P7 keeps only the Claude routes it needs, including cli/activate if activation of the installed CLI version is portal-initiated (this ties to the install/activation/rollback exit). PUT roles/cycle are Phase 9 routing.
- Added by the skeptic (missed by the draft).

**P7-BRAIN/B11-COMPARE-DISCUSSION-LOG: B11 compare page, discussion room, decision log** (plan 1168-1179; AMENDMENT PORTAL-REACT-TS l.1866-1870) -> **DECIDED**
- USER 2026-11-26: Phase 7 builds only the Claude sign-in/account/status/test-canary surface plus the read-only brain tiles and discussion list the B12 rehearsal reads; the compare page and the decision log move to Phase 17 (portal).
- Why: None exists on main or on the P6 portal branch. PORTAL-REACT-TS assumes 'B11 early brain pages keep their existing working implementation', which they do not have. Recommended default: P7 builds only the tiles and read-only discussion list that the B12 rehearsal reads; the compare page and decision log are built once in P17 React.
- Added by the skeptic (missed by the draft).

### Unchanged or already delivered

| Item | Verdict | Note |
|---|---|---|
| P7-BRAIN/B5-FILES-NAMES: B5 files and public names (ProviderSpec, SPECS, parsers, classify, parse_reset, strip_term | ALREADY_DONE | origin/main src/trader_domain/brain_cli.py (parse_claude_stream l.572, parse_claude_auth_status l.953, classify l.1302, parse_reset l.1451, strip_terminal l.1489, extract_login l.1574); brain_specs.py CLAUDE_SPEC l.483-528; src/trader_safebox/attestd/data/deciders.toml claude_cli profile; tests/unit |
| P7-BRAIN/B5-BEHAVIOUR: Evidence order and the Claude error-text table | ALREADY_DONE | origin/main brain_specs.py CLAUDE_ERROR_TEXTS l.440-478 (Not logged in CAPTURED, others DOC); fixtures tests/fixtures/brain/claude_cli/s13-s15, s03, s04. |
| P7-BRAIN/B5-LOGIN-HOSTS: Claude LOGIN_URL_HOSTS and the login screen rows | KEEP | Real protection against phishing during sign-in. The hosts (claude.ai, claude.com), the paste prompt and the success line are still UNVERIFIED because no Claude login transcript exists. Under SIGNIN-AT-P7-P8-ACCEPTANCE-20261113 none is captured early. |
| P7-BRAIN/B5-TESTS: S01-S26 matrix with provenance, conformance, reset, token, password and phishing tests | ALREADY_DONE | origin/main tests/fixtures/brain/claude_cli/s01-s26, k01, k02, login/l01-l26 (54 files); README.md provenance section. |
| P7-BRAIN/B5-ACCEPTANCE: GATE GREEN with CAPTURED cells | ALREADY_DONE | origin/main tests/fixtures/brain/claude_cli s01/s02/s10/s11 provenance CAPTURED; .cache/brain-impl/B5/gate2.out. |
| P7-BRAIN/B5-MUSTNOT: No unredacted transcript, e-mail or token fragment shipped | KEEP | Secret protection. |
| P7-BRAIN/B6-START: Runner start: process_guard, sweep, L0 static probe, SO_PEERCRED uid 1001, hello with star | ALREADY_DONE | origin/main src/trader_harness/supervisor/startup.py l.100-116, l.136, l.446-457; link.py l.39, l.97; deciders.toml claude tree_sha256 "" ('tree pins remain UNKNOWN/HELD'). |
| P7-BRAIN/B6-PRESEND: Admit and pre-send guard (SECRET_IN_PROMPT, PROMPT_TOO_LARGE) | ALREADY_DONE | origin/main runner.py l.126, l.131; src/trader/agent/brain/runtime.py l.1996; brain_wire.py l.194-195. |
| P7-BRAIN/B6-NO-LOG-NO-RETRY-ONE-CALL: Classify/extract, raw output never logged, runner never retries, one call per account (max | ALREADY_DONE | origin/main src/trader/config/brain_keys.py l.94 (max_parallel 1..1); agent/brain/settings.py l.64; runner.py docstring ('never retries or switches accounts'); commit 8747fb3e6f. |
| P7-BRAIN/B6-SIGNIN: PTY sign-in relay rules (one session, code-only input, password/URL/unexpected-prompt refu | KEEP | These protect the user's real Claude account: phishing, password capture, dangling sessions. Under AMENDMENT 6 the relay runs in attestd signin.py on main. For Claude only the UNVERIFIED login-screen rows remain. |
| P7-BRAIN/B6-SIGNOUT-CANARY: Official 'claude auth logout'; remove HOME only after sign-out; canary schedule with 15 mi | KEEP | AI health and account hygiene; the backoff stops canary loops. |
| P7-BRAIN/B6-SCOPE-PROVCRED-ENV: New restricted rules SCOPE-PROVCRED (credential-file literals) and SCOPE-ENV (os.environ u | KEEP | Real secret protection (PRV-02). On main PRV-02 is still a Deferred row with a stale reason ('the harness is empty'), so P7 must still enforce it. |
| P7-BRAIN/B6-TEST-S01-S26: S01-S26 end to end through the runner with fake CLIs | KEEP | Real behaviour proof of the composed path. Still open: it must run through the real runner, attestd and helper chain, not the parser alone. |
| P7-BRAIN/B6-TEST-TS: T-S1..T-S7 (poisoned env, allow-list env, fds 0-2, fresh cwd, argv goldens with --tools "" | KEEP | These are OS, no-tools and secret controls on the shipped invocation, not self-tamper checks. Approved P7-S5 already preserves them. |
| P7-BRAIN/B6-TEST-PROCESS-SIGNIN: Grandchild kill, SIG_IGN kill after 5 s, 10 MB stderr no deadlock; sign-in fakes (code-onl | KEEP | Real races, process cleanup and account-credential protection. |
| P7-BRAIN/B6-MUSTNOT: Must NOT: read os.environ, open a credential file, retry, choose an account, use pty/subpr | KEEP | Real secret, quota and no-tools rules. |
| P7-BRAIN/B11-TILE-CLAUDE: Claude tile: M80 state chip (Arabic words), terms chip with source/date and WARN when stal | KEEP | The M80 status is a P7 exit and the terms chip is vendor-terms honesty; both are cheap. The n_eff, latency and weight chips are Phase 9 data and outside this part. |
| P7-BRAIN/B11-EMAIL: Account e-mail on each account row | KEEP | Already simplified by RULES-REVIEW-20261120 #142: read each time from the official status command, otherwise «غير معروف». |
| P7-BRAIN/B11-SIGNIN-MODAL: Sign-in modal: vendor link, code with countdown, paste field type=text, no password field, | KEEP | Protects the user's credentials. It matches the approved P17 default: secrets are typed only on the safe-box page, provider sign-in uses the official CLI flow, and 8443 has no password field. |
| P7-BRAIN/B11-SWITCH-DIALOG: Account switch dialog with reason, QUOTA terms warning and terms chip | KEEP | Vendor-terms honesty that pairs with property file 4 (no automatic switch); cheap. |
| P7-BRAIN/B11-MUSTNOT: No vendor branding, no simulated balance, no GO LIVE | KEEP | Real authority and honesty rules. |
| P7-BRAIN/P7-S1: Artifact staging: exclusive temp file, durable rename, own-temp cleanup | KEEP | Already simplified and consistent with RULES-REVIEW #325 and the baseline. |
| P7-BRAIN/P7-S2: Verify external bundle bytes once at verify_bundle; remove same-job counterfeit/rehash and | KEEP | Already simplified; it is exactly the baseline's 'validate once, no self-distrust'. |
| P7-BRAIN/P7-S3: Explicit Root install and lifecycle without UNKNOWN_HELD machinery | KEEP | Already simplified; this is B10 scope and still open. |
| P7-BRAIN/CP-INSTALLER-COMPONENT: Native installer component COMPONENT_GREEN55 (E0C1) on test2 | KEEP | Valid component evidence; reuse it while its inputs are unchanged. It is not phase acceptance. |
| P7-BRAIN/CP-VENDOR-CHANNEL: Approved-vendor Root channel case (baseline, install, restart/reconciliation); measured in | KEEP | Real image/vendor hashes, install, recovery after restart and rollback. |
| P7-BRAIN/CP-OPENMAUSBOT: P7 OpenMausBot scoped reference obligation | KEEP | Already COMPLETED_REFERENCE_ONLY, with a useful quota-precedence control. |
| P7-BRAIN/CP-ACCEPTANCE-SESSION: After 5/6: exact-source gates, native acceptance, B12 rehearsal, and the one official port | KEEP | The user-only sign-in, real canary and read-only rehearsal are real acceptance. |
| P7-BRAIN/P7-REV-CLOSING: Approved revision closing paragraphs: measure before each source change with causal contro | KEEP | Added by the skeptic (missed by the draft). |
| P7-BRAIN/CP-REUSED-EVIDENCE: Closure-plan 'Evidence reused, with its original scope' table | KEEP | Added by the skeptic (missed by the draft). |

### Open questions raised by the reader (settled by the approval note or left to the phase owner)

- B11 scope: build only the Claude sign-in/account/status/test-canary surface and the read-only tiles and discussion list that the B12 rehearsal reads? The compare page (Brier, BSS, reliability, regime heatmap) and the decision log would then be built once in P17 FN8 React rather than twice; no early B11 page exists on main. Recommended default: yes.
- If the root-by-hand cleanup of the held test2 namespace finds live root processes of unknown origin, the proportionate step is to ask the user to restart trader-test2 (a RouterOS act, about one minute) rather than build PID witnesses. Recommended default: yes.
- Retiring providers/claude/prep.py, the runner's per-call env rebuild and the AR-B-11 module list changes Codex-owned code on main. Approve them as plan text for Codex to carry out when Phase 7 resumes? Recommended default: yes.
- Should the single acceptance session also do P17 LA-4 for Claude: sign in through the portal into the brain account HOME, then sign out and remove the trial Claude login in trader-vps before any vault key enters it? Recommended default: yes.
- The 2026-11-26 Codex stop of Phase 7 relayed by this task has no readme-answers heading of its own; CP-PARALLEL-CONTINUE cites P5-REMAINING-BEFORE-ANY-PHASE-20261126 instead. Record it as its own decision? Recommended default: record it in the same commit as the plan amendment.
