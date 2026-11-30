# Phase 6 evidence and remaining acceptance

Status: **OPEN, RESUMED 2026-11-30**. Owner: Root Codex d4ff / win-naji, successor to
Codex01a20b61. Phase 5 is formally closed at PR216/69fb46ff018b; the user directs Phase 6
through final closure (P6-RESUME-TO-FINAL-CLOSURE-20261130). This report states
only the current position; git history keeps every earlier dated entry. A component pass, a
diagnostic or a merge is never whole-phase acceptance: each exit needs its own evidence on the
final source, and the phase closes only through the final train of AMENDMENT
SIMPLIFY-P6-P7-P8-20261126 (pre-gate plus focused legs per change, then ONE x86 whole gate and
ONE router A/B run on the Phase 6 test container, one integrated review).

## Exit status

The eleven effective requirements come from the retained audit
`.cache/p6-full-closure/canary-schedule-20261113/startup-vertical-source-lease-v1/phase6-effective-exit-audit-20261117-v1/RESULT.json`
(SHA256 `36aefa1ac9ddf3b595385b6735850cfee26a74204c4af1b2dd5c6a8ac6ae1c11`); their proposed
result names are in `exit-checks-proposed.md`.

| Exit | Requirement | Current disposition and evidence |
|---|---|---|
| P6-01 | الاعتماد على مسار Phase5 الكامل والتشغيل الافتراضي | OPEN. P5 CLOSED18/18 at PR216/69fb46ff018b, product e529 accepted x86/test3 A140+B1677. P6S-34 still requires the same P5S-39 E2E nodes to pass natively on the final P6 head. |
| P6-02 | المتطلب العام203 وتمكين حاويات الاختبار206 | SOURCE RECONCILIATION CLOSED: the delivered PR203/206 ancestors were verified at d134/e5c31 and are inherited unchanged. |
| P6-03 | Core/Market SchemaFact الأصلي وربط retained startup | OPEN acceptance; producer 30b9211b9b is adopted on main through P5. Do not reapply the historical READY.json. Reconcile its actual startup consumers and prove the native release observation with P6-07 in P6S-27. |
| P6-04 | بوابة مبكرة حقيقية: HTTP/HTTPS، pairing، CSRF/revoke، health/private reads | OPEN. Mechanism evidence below (native942c, source98632 A/B); the 2026-11-27 audit changes need requalification. |
| P6-05 | market SSE +واجهة Trade READ-ONLY وبيانات24h | OPEN. native942c covered SSE/24h reads; the market-pagination fix passed at component level only. The Trade page now shows perpetual groups only (COIN-M-REMOVED-20261127, FUTURES-ONLY-BUILD-20261127). |
| P6-06 | آليات المزوّد: HUMAN TEST، automatic canary/debt، current STATUS/private projection | OPEN. Account-free mechanism evidence and mutation kills below. Real sign-ins, captures and real-account canaries are deferred to the Phase 7/8 acceptance session (SIGNIN-AT-P7-P8-ACCEPTANCE-20261113), never Phase 6 evidence. |
| P6-07 | VERSION/cohort/schema compatibility +native release observation | OPEN. No accepted current evidence. |
| P6-08 | Root/Core/SafeBox native roles، الصورة والتركيب والإصدار | OPEN. Installed-role native evidence below; IMAGE/init/slot acceptance and the H3 native run are not done. |
| P6-09 | إضافات GitHub المختارة والاستفادة المطلوبة منها | OPEN. Follows the Phase 10-13 default (RULES-SIMPLIFY-ALL-APPROVED-20261126 (5)); see "External components". |
| P6-10 | الناقل النهائي والقبول المستقل المتكامل | OPEN. The final train has not run. |
| P6-11 | نشر/تشغيل النسخة المعتمدة وتوثيقها ومزامنتها | OPEN. No approved-source release or deployment. |

## Evidence retained for acceptance

Each line is one real result. Archives live under `.cache/integration/run-logs/` and
`.cache/integration/diagnostics/`; every one was byte-verified and its owned worktree removed.

- x86 affected scope on `98632d9da499b2ce39e69dac3a424396fcd31a38`: pre-gate GREEN; leg B GREEN 13100 (archive `a266ac7fa77b4018d4f1906335ff286205c593261f5e228597c7386f0dd7779b`); leg A GREEN 3428 (archive `82790c24bd91974e43afe110cf49b8e5b6e1484a94052d725d8fd5497edd81b6`); integrated source review CLOSED0. Later source changes (including this audit) mean the final train must requalify it.
- Native Core→Hub→Portal on the dedicated test target (native942c): reads, two Portal restarts, one Hub restart, revocation across restart, DefaultCA watch/cancel with the production 5 s/1 s values and role/FD retirement passed (archive `65f9d46d`); the saved report replays on the host with empty findings (HOST_REPLAY88e93). The wrapper exit 1 came from a Windows-only host metadata call after native success and is kept as recorded.
- Installed-role native B346: 18 passed (archive `8d738b23`); IMAGE/init/slot flags remain false.
- Current STATUS and canary recovery: repair `b5f7f9c1de03fc066591df8713aee36136a3e783`, DIAG-P6-STATUSFIX-B 139 passed on Linux x86_64/Python 3.14.8 (diagnostic, not qualifying); integrated review found no issue.
- Timer mutant `483bb0036942212c8c332eb2f25eabdc9bdb767f` (old legacy-receipt restriction) killed by the current-STATUS backoff control (archive `79733e86f0bb3c6ccf7ec281644632bdd6546484fa97ff4032d23f8f2fa32dee`).
- Verified-journal reads (Source7, production `15021c0db7fd05561770e19679078a1fb6eb31d5`): integrated review CLOSED0; deadline mutant `25a627652eef593733e65aee5f70bfa5e4da35e6` killed, MUT-P6-JOURNAL-DEADLINE-B RED2 (archive `e72bf9e34702fac12484c587b8b4a10c841523ec4601c5f241c2cd61db924722`). Its affected leg B on `3d04e3490d5e6571aa0096d1f9fdfd6f2b8f38ac` is RED, 1 failed and 3355 passed: `tests/unit/service/test_control_runtime.py::test_real_system_clock_default_16mib_prefix_and_stop_observation` (`CONTROL_FALLBACK_HELD`, P5-owned files; archive `0512c4b6abb080350473339833a9ce5fcfdbb8f80b03e97b6967a33dd9dd5175`).
- OpenMausBot comparison OMB-P6-01: the rejected-rate-limit-then-valid-answer row in `tests/unit/brain/test_cli_parsers.py`; mutant `ff96806d4d20e321c770f956de665dcbd2a3a9b8` killed, MUT-P6-OMB9863-B RED1 (archive `382adacbe871d5a6908e673164dbbfc0469429b56c42d775d38036579f70c6d6`).
- P6-02 reconciliation: PR203/206 ancestors verified at d134/e5c31.

## External components (P6-09)

One row per project of the existing allocation
`.cache/external-components-20261107/current-phase56/RECON_CURRENT56_EXIT_MATRIX.json`, each in
one of three states: ADOPTED (a measured gap needs reuse, with its consumed path and acceptance),
REFERENCE_ONLY (with one recorded comparison) or NOT_SELECTED (with its reason). OpenMausBot
(upstream `5e3b992220cb04b02590ab338f5ebd6e8fef81c0`) is REFERENCE_ONLY: no external runtime is
adopted and its recorded comparison is OMB-P6-01 above. The remaining projects still need their
single-row state.

## 2026-11-27 audit changes on this branch

The confirmed findings P6C-1..13 of the branch audit were applied where a fix was in scope: the
in-process self-tamper fences of the portal (app.py, security.py, pairing.py) and of the brain
service owners were removed with their donor tests (SIMPLIFY-SELF-TAMPER-FENCES-20261119); the
Trade page lost its COIN-M and dated-futures groups; unused code (CanaryHistory,
NativeHistory.check_consumption, LockoutScope) was deleted; the budget admission and the V1/V2
STATUS exchange each became one shared path. These changes are static-checked only and enter the
final train. The findings left open (P6C-8, P6C-9, P6C-10, the compose_http_app part of P6C-11)
and the empty hooks kept for PR216-owned pins and callers are listed under "Open work".

## Open work

- First prerequisite: PR239 per-venue risk/HUMAN-WAITS on main, then one ordinary main merge
  into PR217 with the existing audit fixes; Codex owns this under P6-ALL-TO-CODEX-20261129,
  without a Claude ACK. Preserve current main source and only the required P6 hunks.
- PR239 checkpoint69a843812a: DIAG-P6-VENUE-69A843-XB PASS1239/RED2, measured failures only
  legacy canonical-wire byte compatibility; repair f571d56a0c has DIAG-P6-WIRE-F571D5-XB
  GREEN282 including those failures. Both terminal archives have byte readback; these are
  diagnostics, not qualification. Actual guard history/durable boot state and native Source/FULL
  observation wiring remain OPEN; integrated independent source review is OPEN.
- Requalify the P5 default E2E nodes on the final P6 head; accepted P5 evidence itself is retained.
- P5-owned HYG findings and the control-fallback note budget failure above.
- Current startup/schema binding (P6-03), native release observation (P6-07), IMAGE/init/slot and
  H3 native (P6-08), with AUTOSTART recording/history services preserved in the final image.
- The canary/schedule projection measurement at projected 90/365-day journals (P6-BRAIN/B6/CANARY).
- The single-row state of the remaining external-component projects (P6-09).
- The final train, integrated review, verified merge, release, deployment and shared memory (P6-10, P6-11).
- Initial read-only test inventory is complete: only .runner.lock in /data/test-runs, so historical
  c621/6648 directories are absent; no cleanup or lock break was performed. Evidence:
  .cache/integration/p6-resume-20261130/TEST-INITIAL-INVENTORY.json. Retained frozen-source/log
  housekeeping still needs ownership/archive checks; it is not a test precondition. Native81dd
  belongs to P7/test2 and is preserved outside P6 cleanup. adv12/PartB retire under the approved
  simplification; do not resume their historical harnesses.
- User-only V0 is complete: product /data/vault ABSENT and vps env names only AUTHORIZED_KEY
  (.cache/integration/p6-resume-20261130/V0-OBSERVATION.json). Follow the keyless route without a
  legacy vault import. The real RouterOS kit and keyless visit(A) still remain before closure.
- P6C-8 (the undrained security-event backlog in `src/trader_dash/security.py`) and P6C-9 (the
  route-less `PortalSecurity.revoke_device`) wait for P17 FN2 / FN2-SEC (SECURITY_EVENT on refusal,
  a device list with revoke).
- P6C-10 (the unused `_tls_context`/`tls_directory` path in `src/trader_dash/server.py`) and the
  compose_http_app part of P6C-11 are blocked on `tests/architecture/test_tripwires.py`, which the
  Phase 5 carrier PR216 also changes; fix them after PR216 merges.
- After PR216 merges, remove the empty hooks `PortalSecurity._check`, `NativeHistory.check_binding`
  and `AutomaticCanaryOwner.check_binding` together with their callers: the `self._check()` calls
  in `src/trader_dash/security.py` and `_HTTP._check` in `src/trader_dash/app.py`, whose call counts
  `tests/architecture/test_tripwires.py` pins, and the two calls in
  `src/trader/sys/service/brain.py`.
- Provider sign-ins, account and credential acts, RouterOS changes and LIVE stay user-only.
