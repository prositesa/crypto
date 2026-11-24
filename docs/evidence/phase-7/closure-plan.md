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

1. DONE: user approved P7-S1–S5; the answer is recorded in readme-answers and the canonical plan.
2. Measure and simplify the saved P7-only installer/intake/test hunks. Preserve the
   old reviewed bytes and failures. Resolve current-main and shared-owner integration
   before qualifying production paths; do not apply an old-base patch blindly.
   S1/S2 are complete on exact5473 with affected x86/native B2168/A350, source
   review0 and four killed causal mutants. Six exact files are released to P6
   for the current runtime join; shared integration is still open and those
   released P7 source/hunk bytes are frozen here. See the shared-runtime handoff.
3. Complete the actual Root install invocation and official native installer runner,
   including their remaining payload/integration dependencies. Cached source-only
   reviews and unrun pure tests are not native acceptance.
   Current2bef joins the actual owned Root invocation with zero new defects in
   bounded source inspection, and all five fixed-path payloads are staged.
   Original courier and measured IMAGE-library/observer repair are integrated
   in reviewedb915; its exact x86B2552 is GREEN and selected A is not required.
   The atime-only host-boundary repair is now qualified on6680 (B1465/A12,
   review0 and killed causal mutant). Actual target preparation then refused
   before-mkrun at the old .3-only census. The selected-target repair is adopted
   on81dd, review0 and affected x86B2658/A1205 GREEN (one original native-only
   skip each); actual native55 then failed at a note-bearing error assertion and
   is unqualified. Its namespace/freeze are held because cleanup was unconfirmed;
   notes3 is now qualified on exacte0c1 (B1598/A133/review4ed8). Governed disposition
   exactb9 is x86B2705 GREEN/A NOT_REQUIRED, but its host central-Clock dependency
   cannot use the Windows SSH agent from Low-integrity virtualenvs. The frozen
   native-read-clock3 CACHE proposal cb7e4331/94bd79ae keeps stdlib transport and
   separates guest read-time metadata from canonical census/state/ACK. Actual P6
   adoption/same review/finite tool controls and new-source B/requiredA remain,
   then official fresh census/Root-ACKed retirement before another native job.
   The census-only glue is statically ready, not dispatched. The glue delegates validation
   once to the original courier. New P7 native jobs use dedicated `--target test2`,
   one per target/up to3 concurrently under measured capacity; source ownership
   and full runtime acceptance remain required.

   Update8a735b138a: the same privileged reviewer holds the native-clock3 proposal
   for a central-Clock mismatch. P6 now implements only Gate.source_clock's temporary
   read-only access to existing canonical public development dependencies for C314,
   without .pth/bytecode/install/integrity/ACL changes. Original helper72f/native5053
   and tool43acd2 remain. Await this actual reviewed source and qualify its affected
   B/requiredA; do not dispatch the held native-clock wire or rebind unchanged policy.
4. Actual brain binder4177 is reviewed/qualified x86B3065; A not required. Adopt
   the prepared physical-channel6 and the measured mode2 consumer repair, then
   qualify the actual install/tree/restart/reconcile through the original release
   authority. Original confirmed-slot/start-check/SF1 export and build/web
   composition are explicit implementation dependencies; actual decider pin,
   activation and rollback cannot be replaced by an offline candidate digest.
5. Integrate the Phase6 runner/attestd/helper chain and relevant B7/B8/B9/paired early
   portal producers. Complete S01–S26, genuine security controls and mutations.
6. DONE: P7 OpenMausBot scoped reference disposition is reconciled against exact6680;
   current source/control/license anchors, useful quota proof and killed mutant
   are retained. Actual runtime obligations stay in their own open rows.
7. After the prerequisite Phase5/6 acceptance, complete required exact-source whole
   gates, native/container acceptance and the B12 rehearsal. Schedule the one official
   portal sign-in/account/canary acceptance session only when the path is ready,
   under SIGNIN-AT-P7-P8-ACCEPTANCE-20261113.
8. Close the integrated independent review, verify the ordinary exact-head merge and
   required official release/deploy, show/register the exact existing phase exit names,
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
