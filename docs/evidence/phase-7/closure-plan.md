# Phase 7 plan (current pointer)

Phase 7 continues on PR204 under P7-CLOSURE-TEST2-20261201. Use trader-test2 (`--target test2`)
for native tests. Phase 6 acceptance is required at formal exit. Owner and state are in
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
| B10 "bundle builds twice with the same sha256" | Linux two-build proof on 0eb40fd6b4; rerun only if the builder or its inputs change (P7-CLOSURE/B10-TWOBUILD) |
| Official native installer component (P7-CLOSURE/ITEM3) | 55 controls on test2 at e0c1066910; component evidence only |
| Unused Claude prep retired and quota precedence verified | 532 affected checks on x86 and 532 on test3 at 4f93f6fbd8. The quota test caught the intended regression on x86. |
| M68 password-prompt control after plural matching changed | x86 B baseline 132 passed at 18766041e4; one-line mutant 50799bf79d failed all 16 intended password-prompt assertions, including L25. Paired diagnostic and both archives verified. |
| M22 Claude no-tools argument control | x86 B baseline test passed at 2e109af0bc; isolated 3640a525c2 omitted only the --tools/empty-string pair and failed the intended captured argv assertion. Both archives and worktree cleanup verified. |
| M24/M28/M29 provider-spec controls | x86 B baseline4 passed at 9dd8bfe2be; update-off omission, forbidden --bare and effective OAuth-env allowance produced their 2/1/1 intended failures. Archives and owned cleanup verified. |
| M14/M60 and relay M63 controls | x86 B baseline3 passed at 77fc9db099. Stderr-drain and hard code-grammar faults were killed. The first partial M63 survived because the outer deadline remained effective; corrected 366ab0f5f8 removed both active-stream TTL guards and the existing bounded TTL test killed it. Native composed expiry remains open. |
| Supplemental helper timeout retired | A89/B89 on x86 and A89/B89 on test2 at 9393dd7e65, exact-source receipts and archives verified, four frozen worktrees removed. Original helper and account controls retained. |
| Official closed native-case entry point | qualify.py and run_with_receipt.py support the existing B/test2 cases with source/target/terminal/archive/cleanup binding. Linux workflow harness passed 61 assertions and integrated review closed0. Actual composed/vendor cases await the shared source. |
| OpenMausBot scoped reference (P7-CLOSURE/ITEM6) | COMPLETED, REFERENCE_ONLY on 6680ffb9fb (openmausbot-reference.md) |

## Remaining

1. Integrate the shared production-chain source from PR217 with current main. PR217 already
   carries the approved Claude install/restart case. Use the official qualifier's
   `--native-case` for `brain-cli-approved-installed`, `brain-b6-composed` and
   `brain-b6-signin-ttl`, each on B/test2. The approved install takes same-head x86 B and
   required A receipt labels through `--focused-proof`. The workflow repair is verified.
   Capture the attestd terminal result during the next composed run.
2. Phase 6 owner, on PR217: one bundle format, one builder and one verifier/installer for every
   provider (P6-BRAIN/B10/CLI-BUNDLES), including the rest of P7-S1/S2 in the installer (no
   inode ledger, no post-rename re-measure), and the P7-S3 root install lifecycle
   (shared-runtime-integration.md).
3. P7-CLOSURE/ITEM5-CHAIN: the Phase 6 runner/attestd/spawn-helper chain and B7/B8/B9 plus the
   early portal; the Claude parts follow the P7-BRAIN/B6-* rows, including the per-call env
   rebuild and duplicate AR-B-11 module list retirement. PR217's composed B6 gate still
   pins test2, the assigned target for proving S01-S26 end to end. The shared B6 change also
   owns the credential-read and inherited-environment rules (P6-BRAIN/B6/SCOPE-RULES).
   PRV-02 remains deferred in `tests/architecture/rules/contracts.py` on current main and
   PR217. SCOPE-PROVCRED, SCOPE-ENV and the one provider-to-supervisor import contract remain
   part of that owner-coordinated edit, as scheduled by the approved closing amendment.
4. P7-CLOSURE/ITEM4-INSTALL and ITEM4-ADMISSION: the approved-vendor case on test2 (baseline,
   install, restart) from a detached frozen worktree, once the pre-gate and focused legs are GREEN
   with a receipt on that head.
5. For P7-CLOSURE/EXIT-TTL900 and P7-BRAIN/CP-TTL900, `test_signin.py` already checks the
   configured 900 s / 600 s values and relay expiry with a fake process. The composed
   `brain-b6-signin-ttl` case on PR217 at `e5c7c9ecaa` still waits for 900 s. Its test profile
   and the corresponding gate expectation must agree on a short deadline before the final
   native run can prove that expiry terminates the real process group. The supplemental
   helper-only PTY mode has no separate exit requirement.
6. After the PR217 portal lands, reuse its paired-device routes, Core admin verbs and existing
   provider/account projection for the Claude sign-in, account, status and test-canary surface
   (P7-BRAIN/B11-*). The existing UI already reads accounts and disables a provider. It still
   needs the Claude account actions and a read-only discussion list from B9. PR217 already
   projects the terms source/date and stale warning; carry that projection into the Claude
   surface. The compare page and decision log belong to Phase 17.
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
   integrated review, verified merge, release and deploy; the exit names of
   exit-checks-proposed.md shown at closure (EXIT-NAMES-P7-P8-20261113); the single portal
   sign-in session (BUILD-ALL-THEN-PORTAL-SIGNIN-20261126).

Dropped by the amendment and no longer next steps: per-step ZIP/parent verifications, per-packet
SAME reviews, Root ONE decisions, cost pairs whose only subject is test runtime, the unknown-PID
witnesses, the JSONSTAT successor, the linux_gate same-check witness proposal, the
fsync-before-rmdir successor, the R5/R6b admission readers and Source0/Source17 certificates,
the 3 s property target and the real-time 900 s native job.
