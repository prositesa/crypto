# Proposed Phase6 exit-check registration

Status: source registration proposal adopted on the isolated Phase6 branch under explicit P5 release0b190d95 and RootP6 claimb07679ce. No exit result, final-name user approval, Store row or phase acceptance is recorded. This applies only the existing narrow keys tuple/map6 and direct tests; actual validation and final carrier adoption remain separately evidenced in HANDOFF.

The eleven entries below are exactly the effective P6-01..11 rows in `docs/evidence/phase-6/report.md`, in that order. The existing common three are appended unchanged. This introduces identifiers for existing obligations, not another product feature, gate, account requirement, approval row or acceptance decision.

| Effective row | Proposed Boolean result name | Existing report requirement | Meaning of a recorded `True` |
|---|---|---|---|
| P6-01 | `phase5_default_path_pass` | الاعتماد على مسار Phase5 الكامل والتشغيل الافتراضي | Accepted whole Phase5/default-start path and its retained complete-path evidence, reconciled to the final source; a component pass is insufficient. |
| P6-02 | `shared_203_206_prerequisites_pass` | المتطلب العام203 وتمكين حاويات الاختبار206 | Existing requirement203/test-container206 prerequisites and final-source reconciliation. Reuse valid retained prerequisite acceptance; registration itself accepts nothing. |
| P6-03 | `schema_startup_binding_pass` | Core/Market SchemaFact الأصلي وربط retained startup | Original Core/Market SchemaFact and retained startup binding with current integrated source evidence, preserving actual ownership and startup lifetime. |
| P6-04 | `early_portal_security_reads_pass` | بوابة مبكرة حقيقية: HTTP/HTTPS، pairing، CSRF/revoke، health/private reads | Existing early HTTP/HTTPS, pairing, CSRF/revoke, health and private-read mechanisms with actual accepted account-free tests and applicable native/default boundaries. |
| P6-05 | `trade_market_streams_pass` | market SSE +واجهة Trade READ-ONLY وبيانات24h | Existing market SSE and read-only Trade/24h path with real source data/correlation, resource retirement and current integrated acceptance; no fabricated availability. |
| P6-06 | `provider_mechanisms_pass` | آليات المزوّد: HUMAN TEST، automatic canary/debt، current STATUS/private projection | Account-free HUMAN TEST, automatic canary/debt and current STATUS/private projection mechanisms qualify now. Real sign-ins/captures/account probes remain named deferred P7/P8 duties, not evidence and not an early Phase6 gate. |
| P6-07 | `version_cohort_schema_release_pass` | VERSION/cohort/schema compatibility +native release observation | Existing VERSION/cohort/schema compatibility and native release-observation obligations on the current exact source; no component-to-default-release inference. |
| P6-08 | `lockdown_violations` | Root/Core/SafeBox native roles، الصورة والتركيب والإصدار | ENTIRE existing Root/Core/SafeBox native roles, image, installation and release evidence accepted AND actual violations measured zero. Persist Boolean True for that complete check, never the raw integer0 or a partial role/control result. |
| P6-09 | `selected_projects_reconciled` | إضافات GitHub المختارة والاستفادة المطلوبة منها | Every project of the existing allocation has one row in one of three states, per the Phase 10-13 default (RULES-SIMPLIFY-ALL-APPROVED-20261126 (5)): REFERENCE_ONLY with one recorded comparison, ADOPTED only where a measured gap needs reuse (with its consumed path and acceptance), or NOT_SELECTED with its reason. A project count alone is not a passing result. |
| P6-10 | `final_train_integrated_acceptance_pass` | الناقل النهائي والقبول المستقل المتكامل | The existing final carrier and integrated independent acceptance on its exact joined source, including required whole checks; no union of partial component passes. |
| P6-11 | `deployment_run_sync_pass` | نشر/تشغيل النسخة المعتمدة وتوثيقها ومزامنتها | Existing approved-source deployment/run, documentation and synchronization obligations, with actual source/release evidence; no deployment/cleanup/result is performed by this registration proposal. |

The appended common names remain exactly `regression_green`, `docs_updated`, `user_approval`. Existing human approval is neither inferred nor duplicated. All current result rows remain pending their real evidence; the report's retained disposition is not changed by this proposal.

## Authority and effective mechanisms

- `docs/ARCHITECTURE.md` AR-P-06 originally listed `lockdown_violations = 0` and `auth_soak_days = 10`. Its AR-P-07/08 alignment paragraph (line391 at pinned documentation source `bb6b60e0982fad1a8a69ff7258b852414ce831ea`) explicitly says AR-P-06 carries the same void probe/soak keys. `docs/spec/RULES-PRECEDENCE.md` voids soak durations, provider-specific lockdown probes and the PRB-nn plan as product rules. No waiting-days or obsolete probe gate is registered here.
- The retained literal `lockdown_violations` names P6-08's genuine existing mechanism check only, with the entire role/image/install/release obligation plus zero violations as stated above. It does not restore the void PRB probe framework. Raw `0`, truthy `1`, an evidence count, a nested `passed` object and any other non-Boolean value fail the existing evaluator. A `True` fixture in a unit test is declared test DATA, not native, deployment or phase acceptance.
- The later readme answer "Live from the first day, learning as we go" (2026-10-15) states no minimum paper period or waiting days; genuine test/limit/reconciliation/LIVE confirmation obligations remain. It does not create an authentication soak duration.
- `SIGNIN-AT-P7-P8-ACCEPTANCE-20261113`, readme line2032 at the same pinned documentation source, defers actual provider sign-ins/captures/real-account canaries/probes to the P7/P8 acceptance session. Phase6's report section "Account timing and shared source adoption" requires account-free mechanisms now. Those deferred duties remain explicit and unclaimed; they are not Phase6 results, default passes or an early sign-in request.
- `EXIT-NAMES-P7-P8-20261113` (readme line2038) concerns presentation/registration of P7/P8 names only. No P7/P8 proposal or approval workflow is adopted or changed here.

## Existing evaluator, Store and LIVE boundary

`phase_gate.evaluate_phase_exit` remains byte-held: no evidence is a failure; missing, false, non-Boolean or unexplained names fail; only the exact Boolean required result passes. The new constant holds names only, outside the config registry; fresh Settings receive no `.exit.` values/default results.

Existing Store semantics are unchanged: `PhaseGateRow` and `0001_core.sql` keep append-only result rows tied to phase/name/source_commit/evidence_hash/time/audit. This proposal writes no Store row, result, ACK or approval. The three common results, all older phase tuples, every financial/default key, evaluator, migrations, Store models and LIVE lock code remain byte-held. LIVE still needs every accepted phase1..19 and its existing separate authorization; accepting Phase6 alone or phases1..6 cannot open it.

## Direct controls and pending work

The cache test additions use an independent literal expected tuple of all fourteen names; they exercise empty/missing/false evidence, raw zero/project counts, non-Boolean stand-ins, void-soak/deferred-account unexpected names, and the complete LIVE19 boundary. Every prior test/decorator/fixture remains byte-held. The all-True unit fixture checks the existing predicate, not actual evidence.

Source scope: the explicit P5 release and before-source comparison are complete for these three paths only. SAME exact-source review, actual original Linux evidence, required whole final-train qualification and every real exit/common approval/Store/native/deployment obligation remain independently required. Registering these proposed names records no result and performs no provider sign-in or phase acceptance.
