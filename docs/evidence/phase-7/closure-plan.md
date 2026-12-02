# Phase 7 plan (current pointer)

Phase 7 continues on PR204 under P7-CLOSURE-TEST2-20261201. Use trader-test2 (`--target test2`)
for native tests. Formal exit follows PHASE-EXIT-DEPENDENCY-ONLY-20261202: Phase 7
does not wait for Phase 6 or Phase 9 to close. Required component contracts and Phase 7
acceptance evidence remain necessary. Owner and state are in
docs/HANDOFF.md.

The plan is `.cache/brain-design/PLAN.md` (shared cache, mirrored through sync-state):

- section "APPROVED P7 PLAN REVISION — SIMPLIFY-ALL-PHASES-BASELINE-20261124" (P7-S1 to P7-S5,
  approved by the user on 2026-11-24), and
- section "AMENDMENT SIMPLIFY-P6-P7-P8-20261126", whose rows P7-CLOSURE/*, P7-BRAIN/* and
  P6-BRAIN/B10/*, P6-BRAIN/B12/* (item verdicts in `.cache/brain-design/SIMPLIFY-PROPOSAL-P7-20261126.md`
  and `SIMPLIFY-PROPOSAL-P6-P8-20261126.md`) win over the earlier text of each item they name.

## Done, reused and not rerun

| Item | Evidence (details in report.md) |
|---|---|
| P7-S1/S2: owned temporary staging; untrusted bundle bytes verified once | delivered at 5473b3f73b with three causal mutants and the quota control. PR217 carries the shared successor; its installer/intake/tests have since changed, so reuse is scoped to each unchanged subject and its consumers before final integration. |
| B5 parser/spec, S01-S26 with CAPTURED S01, S02, S10/S11 | on main (9956bf270b; merge 9777d0c02) |
| B10 "bundle builds twice with the same sha256" | Fresh build-only source46f proof: both Root-verified bundles, 110318926 bytes / aa1cb6e9662c6b91bf9a9ba39195f0d5905f69c61762fa4e785a3944f5a69568; archive38dd793c99f5a05e8340c8f60d7de484bf37390e5ba85ed011e4dd763879cfc3 read back and owned cleanup verified. Retain old 0eb40fd6b4 proof for its unchanged subject; no native/install acceptance. |
| Official native installer component (P7-CLOSURE/ITEM3) | 55 controls on test2 at e0c1066910; component evidence only |
| Unused Claude prep retired and quota precedence verified | 532 affected checks on x86 and 532 on test3 at 4f93f6fbd8. The quota test caught the intended regression on x86. |
| M68 password-prompt control after plural matching changed | x86 B baseline 132 passed at 18766041e4; one-line mutant 50799bf79d failed all 16 intended password-prompt assertions, including L25. Paired diagnostic and both archives verified. |
| M22 Claude no-tools argument control | x86 B baseline test passed at 2e109af0bc; isolated 3640a525c2 omitted only the --tools/empty-string pair and failed the intended captured argv assertion. Both archives and worktree cleanup verified. |
| M24/M28/M29 provider-spec controls | x86 B baseline4 passed at 9dd8bfe2be; update-off omission, forbidden --bare and effective OAuth-env allowance produced their 2/1/1 intended failures. Archives and owned cleanup verified. |
| M14/M60 and relay M63 controls | x86 B baseline3 passed at 77fc9db099. Stderr-drain and hard code-grammar faults were killed. The first partial M63 survived because the outer deadline remained effective; corrected 366ab0f5f8 removed both active-stream TTL guards and the existing bounded TTL test killed it. Native composed expiry remains open. |
| Supplemental helper timeout retired | A89/B89 on x86 and A89/B89 on test2 at 9393dd7e65, exact-source receipts and archives verified, four frozen worktrees removed. Original helper and account controls retained. |
| Official closed native-case entry point | qualify.py and run_with_receipt.py support the existing B/test2 cases with source/target/terminal/archive/cleanup binding. Linux workflow harness passed 61 assertions and integrated review closed0. Actual composed/vendor cases await the shared source. |
| B11 password, Dash-to-runner and CSRF controls | x86 diagnostic baseline 4 passed on 7083; each isolated mutant ran once and was killed: password versus text semantic control, Dash-to-runner: two IMP-1/AR-R-01 findings, and write-without-CSRF returned 200 versus required 403. Non-qualifying diagnostics, no phase credit; exact source restoration is verified at never-merge commit1aee2d4b, with separate source/control/archive associations. |
| OpenMausBot scoped reference (P7-CLOSURE/ITEM6) | COMPLETED, REFERENCE_ONLY on 6680ffb9fb (openmausbot-reference.md) |

## Implemented on the current component candidate; qualification open

The isolated `codex/p7-components-20261201` carrier includes released P6 source197e8700df,
PR2040b52 and main. Baseline `a545b4b38ba69f6cdd92cc856a6930d650743627` binds the integration
before the new P7 changes; it does not grant acceptance to inherited P6 work.

The candidate registers the nine P7 names plus the existing COMMON3, adds the non-grantable
SCOPE-PROVCRED/SCOPE-ENV rules and one providers-to-supervisor import contract, and prepares
the bounded retirement of the unused chatgpt/grok preparation copies. Claude account actions,
terms and honest account/status snapshots now reuse the paired-device/Core command path.
The separate SSE candidate adds a new-only private sign-in stream on the same native socket
and a coherent provider-wide QUOTA snapshot; its backend runtime checks remain pending.
A measured browser submit/resubscribe race is repaired by retaining the original stream.
A new-only code_submissions counter now advances at the original ordered runner
CODE_SUBMITTED event after its actual PTY write. Local Core queue/APPLIED and an old in-flight
WAITING_USER keep the previous counter; a coalesced genuine retry carries the next counter.
Core source 4d557 is TERMINAL RED: 29312 passed, 90 failed, 1 error, 1 skipped, 1 deselected;
archive SHA e546c656289c609ea2ee05292773675d21f93bfaae41dc7a725c0852cfc41cbf preserves
all 91 failed/error rows. It supplies no per-node TLS pass association. Current source 7083
passed its full pre-gate; B62 is running and required A10 has not run. Seventy old failure/error
rows outside that selected scope remain unresolved; its result cannot silently close them.
OWN2 test repair 0ade is static PASS, not yet Linux-proven. The measured portal-tripwire
repair is integrated C0 with Ruff/compile/strict-normal mypy PASS and actual socket/Unix
capability protection preserved; its affected Linux proof remains pending.
Browser qualification remains open on the separate candidate. The P9-released legacy
kernel 386, original d116 journal tail/optional single binding and new-only private
DTO/Core/paired-HTTP/UI consumers are implemented with source review C0 and strict
normal-import mypy PASS. Real-journal V1/V2/verified-empty/append-tail controls are present;
the current affected Linux result is pending. Physical JournalEntry count/tip/hash/order
remain authoritative. GlobalV3 admission stays held and is not required for this bounded list.
The closed SIGNIN_TTL test reuses the existing test-only clock-unit seam under UID1120, with real monotonic
expiry/process termination and production 900000/600000 unchanged. Late attestd failures retain
the original wait error and bounded metadata. These are source changes awaiting Linux checks,
not GREEN exits. Full pre-gate, affected B/required A, review and native component proofs remain.

## Remaining

1. Reconcile the terminal Core4d RED archive and every one of its 91 failed/error rows with
   actual successors and affected proof. Seventy old rows outside 7083 B62 remain unresolved.
   Preserve the first GATE-SI5-05 BASELINE_RED: Sender.ready/control ACK header receive timed
   out before accept or Admission, underlying broker/child cause UNKNOWN, mutant not run.
   Its bounded metadata proposal stays unapplied. Current7083 saved before/mutant/after
   XML shows PASS/expected call-phase kill/PASS with the same eight controlling inputs;
   outer terminal identity and exact evidence association remain pending. Historical4d
   cause stays UNKNOWN; no sender/timeout change or inferred repair follows. Finish held 7083 B62 and required
   A10 after its full pre-gate GREEN; do not mutate that frozen source. Qualify OWN2 repair 0ade
   and the static-GREEN/C0 portal-tripwire repair on the proper successor after the official
   workflow. Browser870 is now canonically adopted at qualify0228854d/receipt0fe704f8
   with pregatec38 unchanged; actual old-module consumer proof lets new closed jobs proceed
   while frozen7083 finishes unchanged. Keep the assigned focused-slot limits.
   OWN2 preserves the original sole activation writer and duplicate-activation refusal;
   fixture setup uses actual AccountBook current/waiting rather than reactivating the current
   account. The released aff6856 three-file offline source/test/example is now adopted byte
   for byte; the separate12 stale-risk fixture hunks in six tests are applied with C0/static
   GREEN. Their failed/affected Linux proof and the remaining45 risk failures stay OPEN.
   Measured discussion fixture failure creates its required private directory before original
   BrainJournal.open; constructor/refusal logic is unchanged. Combined ten-file static proof
   bd416ecc passes. Actual financial source successors remain open, with no formal Phase 6 wait.
   Released PAPER9 fixtures now reuse actual ACTIVE/S9 Store/Source/factory; H2 adds typed
   failure facts only. The original-owner import repairs the inherited type error. Current
   default-paper cleanup closes its actual status channel; H5 updates only the exact two
   mutation text fields. Combined six-file c1143e92 static proof passes; no Linux result yet.
   The tenth audited data-refusal now uses actual RESTORED service/Store and independent
   Writer economic predecessor, preserving CALC_FAILURE/no approval/receipt, one-decision
   revision delta and duplicate idempotence. A separate actual pre-S9 case proves the intended
   UNRESTORED HOLD/no-decision; pair static bcf5db17 GREEN, Linux unrun. Four more UNIT risk
   boundary fixtures are applied/static e4902d56 GREEN: local cap5 clipping and original
   typed venue gap100/60/40, with defaults50 and native fact validation unchanged. Current
   7083 also exposes actual quality/probe approval absence (cause UNKNOWN) and an NTC abnormal
   latency refusal before order submission (signal cause UNKNOWN); no guessed timing repair.
   Closed held-enum diagnostic2b8a7131 preserves the original approval assertion and is
   static GREEN, not a behavioral fix or runtime result. The closed browser component can
   now enter its actual pinned image/callback run after the full official pre-gate; it cannot
   supply ordinary pytest, native, whole-source or phase credit.
   Resolve the separate DIAG-P7-REPAIRS-917D-XB TLS child-retirement failure from actual cleanup
   facts; historical cause remains UNKNOWN. Observer 1/274 passes and absence from the 4d failure
   inventory are not per-node cure evidence. Keep the custody latch and original deadlines;
   qualify the bounded metadata change with original failed nodes, not an inferred cleanup fix.
   Reuse the reviewed four-file type adaptation, exact Guard successor and encoding/verifier
   diagnostics only within their unchanged source/consumer association. Then qualify the
   integrated component through the official workflow with affected importers, assets, pins,
   scripts and dynamic consumers. Run `brain-cli-approved-installed`, `brain-b6-composed`
   and `brain-b6-signin-ttl`, each on B/test2. Approved install requires same-head x86 B and
   required A through `--focused-proof`. Keep genuine RED/UNKNOWN and late attestd metadata;
   no component result supplies Phase 6 or Phase 7 acceptance.
2. Qualify the implemented common-builder handover from released P8/P6 lane6851d620c1:
   the composed C1 attempt stopped before Linux on two immutable historical P5 venue hashes
   misclassified as current pins. RootP6 adopted the reviewed c38 historical-provenance fix
   after 16 Linux controls; current 7083 full pre-gate is GREEN. Preserve both old RED and
   immutable P5 evidence, with no bypass/repin. Finish only the affected common-builder proof.
   Claude2.1.292 raw-ELF adapter, direct consumers and sole existing Root verifier are now wired;
   the two standalone tools are retired after the consumer search. Static/source review is C0. Official B on46 passed3742 with4 failures and1 approved skip
   (archive3c23012); the two stale Claude expectations are repaired, while measured VEN guards
   and measured export-closure rows are being qualified through their actual affected consumers.
   Fresh official build-only46 proof is COMPLETE: Root verifier passed twice, both110318926-byte
   bundles retained approved sha256 aa1cb6e9662c6b91bf9a9ba39195f0d5905f69c61762fa4e785a3944f5a69568,
   archive38dd793c99f5a05e8340c8f60d7de484bf37390e5ba85ed011e4dd763879cfc3
   was read back and owned container/worktree cleanup verified. This is producer reproducibility
   only, not installation/native acceptance; reuse it while builder/input/Root-verifier bytes hold.
   Installed S1/S2 and the explicit Root CLI lifecycle are present on4d/197e/b6cd; qualify the
   existing native judge and publish its measured tree pin through original release. Reuse
   unchanged S1/S2 controls; only changed install_tree needs its narrow extra-hash control if no
   exact owner successor proof exists (shared-runtime-integration.md).
3. P7-CLOSURE/ITEM5-CHAIN: prove the actual runner/attestd/spawn-helper composition, original
   S01-S26, environment rebuilding and real isolation/lifetime controls on the composed source.
   The newly implemented static credential/environment rules and single AR-B-11 import contract
   still need their affected Linux qualification and original mutation/evidence association.
   P6/P9 service composition remains a real dependency; no duplicate producer or queue is added.
4. P7-CLOSURE/ITEM4-INSTALL and ITEM4-ADMISSION: the approved-vendor case on test2 (baseline,
   install, restart) from a detached frozen worktree, once the pre-gate and focused legs are GREEN
   with a receipt on that head.
5. P7-CLOSURE/EXIT-TTL900 and P7-BRAIN/CP-TTL900: qualify the new closed 90-second TTL /
   60-second idle test conversion, heartbeat, Root expectation and strict judge together. It
   preserves the image values 900000/600000 and original real monotonic/process-group checks;
   native process termination is still unproved on this candidate. No helper-only PTY exit exists.
6. P7-BRAIN/B11: qualify the implemented Claude account/sign-in/code/cancel/activate/signout/
   remove/test/status/terms surface and its behavioral security/EOF tests. Complete the actual
   live SIGNIN_EVENT-to-portal stream and existing B9 read-only discussion integration. The
   draft SSE source reuses the original runtime row event, same core.sock and peer/custody
   checks, with no second producer or queue. Its new-only coherent snapshot includes the
   original provider-wide QUOTA fact. Qualify the runner-confirmed causal counter and
   coalesced retry control. The initial113PASS/4FAIL diagnostic measured immediate fixture
   disconnects before intended refusal; fresh keep-open negative fixtures repair that setup,
   preserving real disconnect priority and all cleanup failures. Legacy kernel 386, original
   d116 journal tail/binding and new-only private packet3833152a/paired UI are implemented,
   integrated source C0 and strict normal-import mypy GREEN. Qualify their real-journal/Core/HTTP
   controls after the official historical-pin tool correction and measured5-row export repair.
   Physical entry hashes/count/tip
   and source ordering remain authoritative; unavailable refuses, verified empty alone is[]/0.
   Legacy opening/publication/FINAL remain UNKNOWN. Keep globalV3 refusal; no second ledger
   or parallel cursor is introduced. Finish affected UI checks and prove browser
   interaction in an approved Linux browser environment. Current Python checks cover backend
   behavior and asset bytes, not execution of browser callbacks. The Arabic M80 recorded
   provider/account chips now use the original five-category display fact, original state time,
   QUOTA reset, terms source/date/stale warning and explicit unknown email; they add no
   readiness inference. B11's three isolated x86 mutants were each killed once after baseline 4
   PASS: password input versus text, direct Dash-to-runner: two IMP-1/AR-R-01 findings, and missing
   CSRF 200 versus required 403. These are non-qualifying diagnostics. Root verified every
   owned product path restored exact7083 at 1aee2d4b; separate associations retain the actual
   baseline, faulty source, causal failure and read-back archive, without phase credit.
7. B12 as in deploy/router/README.md, section "B12 dress rehearsal and rollout runbook"; Phase 7
   acceptance covers Claude only (P7-CLOSURE/B12-GEMINI-HALF). Its discussion-room dependency
   is the existing Phase 9 B7/B8/B9 protocol (closing amendment, PLAN line 1976).
8. Mutations: each mutant once on x86 leg B, recorded kills reused (P7-CLOSURE/EXIT-MUTATIONS,
   P7-BRAIN/B5-MUTATIONS, P7-BRAIN/B6-MUTATIONS). P7 requalifies once wave B removes the
   self-tamper fences (P7-BRAIN/CP-HYG8-DEBT).
   Independent M24/M28/M29 provider-spec faults, M14 stderr drain, M60 hard sign-in code
   grammar and relay-unit M63 expiry now have the paired evidence above. Retained M23 init/lockdown and
   M58a prompt-secret kills retain their recorded scope. Shared helper/process/image,
   static credential/environment rules and the changed installer `install_tree` subject
   need the P6 carrier's exact evidence association. The relay M63 control does not replace
   the composed native process-group expiry.
9. Final train: ONE x86 whole gate plus ONE test2 router A/B run on the same frozen commit, ONE
   integrated review, verified merge, release and deploy; the registered exit names of
   exit-checks-proposed.md shown at closure (EXIT-NAMES-P7-P8-20261113); the single portal
   sign-in session (BUILD-ALL-THEN-PORTAL-SIGNIN-20261126). Actual approved-browser/user portal
   interaction, release/deploy and verified owned cleanup remain obligations;
   no static check, mutation kill or component proof closes the whole phase.

Dropped by the amendment and no longer next steps: per-step ZIP/parent verifications, per-packet
SAME reviews, Root ONE decisions, cost pairs whose only subject is test runtime, the unknown-PID
witnesses, the JSONSTAT successor, the linux_gate same-check witness proposal, the
fsync-before-rmdir successor, the R5/R6b admission readers and Source0/Source17 certificates,
the 3 s property target and the real-time 900 s native job.
