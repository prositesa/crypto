# Phase 7 exact exit-name draft

Status: REGISTERED_IN_COMPONENT_CANDIDATE; LINUX_QUALIFICATION_OPEN. The nine names
plus COMMON3 are now implemented in keys.py with posture tests and AR-P-07/MA4 alignment.
No result is written, no check is declared passed, and no Phase7 acceptance or formal
exact-name presentation is claimed. The required presentation remains part of closure.

## Existing decision and naming scope

The actual decision EXIT-NAMES-P7-P8-20261113 is recorded in
docs/spec/readme-answers.md, section "Five open decisions answered at once"
(line2038 on current cohort4c2399027f0b965601146b8a547e6bbeddbb40fd).
It directs the phase owner to draw names from existing B5/B6/B12/M79/M80
obligations, show the exact names to the user when closing the phase, and register
them with that closure. It explicitly creates no new gate. The process is decided;
there is no additional product question or new permission flow in this proposal.
No evidence has been supplied that this exact proposed list has yet been shown.

The spellings below are editorial labels for existing required work. P7-S1–S5
authorizes the recorded implementation/simplification plan and preserves actual
exits; it does not implicitly present or approve this exact list. Final display
follows the existing closure decision. Common user_approval stays the existing
actual user closure result; this draft cannot supply it.

AR-P-00 defines the common regression_green/docs_updated/user_approval checks.
AR-P-07 and its alignment note explicitly void lockdown_violations,
auth_soak_days, the PRB probe plan, provider-specific lockdown probes and extra
architecture gates unsupported by Master/user decisions. This proposal restores
none of those. Current own-code/DATA counterfeit, donor, defining-origin and
binding-census fences remain cancelled by the shared simplification baseline.
Actual OS isolation, no-tools, secret protection, real concurrency/deadlines,
external-input validation, recovery and image/vendor hashes remain.

## Exact proposed names and existing evidence obligations

There are nine phase-specific names followed by the three unchanged common names,
trimmed under row P7-BRAIN/CP-EXIT-NAMES of AMENDMENT SIMPLIFY-P6-P7-P8-20261126
(readme-answers PLAN-SIMPLIFY-P6-P7-P8-SI-APPROVED-20261126): property_file_4_green
is folded into runner_scenarios_green, and prior_phase_5_6_green,
openmausbot_reference_complete, integrated_source_review_green and
verified_merge_release_deploy_green are no exit rows. The later
PHASE-EXIT-DEPENDENCY-ONLY-20261202 sets Phase 7 formal dependencies to empty: Phase 6
and Phase 9 closure are not prerequisites. Required actual component integration, the
reference disposition, review, merge, release and deploy remain closure obligations under
the AGENTS phase-complete rule and COMPONENT-PHASE-EXIT. The b12 row covers Claude only
(row P7-CLOSURE/B12-GEMINI-HALF).
The grouping changes labels, not the scope of any required constituent. A row
may use already GREEN evidence only for its exact unchanged source/input scope.

| Name | Existing authority and required evidence | Limit / current disposition |
|---|---|---|
| `claude_parser_scenarios_green` | Brain PLAN B5; AR-P-07. Claude specs, output/status/error/reset/login parsers and S01–S26 fixture conformance, with required provenance and CAPTURED S01, S02 and S10/S11 under the original corpus contract. | A synthetic or DOC cell cannot masquerade as a required capture. The official sign-in/capture session remains governed by SIGNIN-AT-P7-P8-ACCEPTANCE-20261113. No new provider call or probe is authorized. |
| `runner_scenarios_green` | Brain PLAN B6, AMENDMENT6 and AR-P-07. Actual runner→attestd→IMAGE spawn-helper composition, original S01–S26 end to end with fake CLIs, acknowledgement/pre-call admission, slots, timeout/cancellation/orphan retirement and truthful classification. Includes test_account_properties property file 4 with all its examples and assertions: arbitrary QUOTA/SIGN_IN_EXPIRED/ACCOUNT_BLOCKED/OK/USER_SWITCH sequences change the active account only on USER_SWITCH; the runner never chooses an account. | Standalone parser/installer/component passes do not prove the composed runner. Shared Phase6 source custody and actual integration remain required. Property file 4 has no time target (row P7-CLOSURE/EXIT-PROPERTY4) and no new statistical threshold, delay or soak. |
| `os_no_tools_secrets_green` | Brain PLAN B6 T-S1–T-S7 and the preserved protections in P7-S4/S5: actual argv/environment allowlist and no-tools settings, descriptor/cwd isolation, no credential reads, no leaked prompt/sign-in secrets and the real UID/proc boundary. | These are genuine behavior/OS controls of shipped invocation, not a reinstated provider-lockdown/PRB probe gate or self-code fence. |
| `genuine_mutations_green` | Brain PLAN B5/B6/B10 applicable genuine mutations, required shared hardening and P7-S5; original P7-S1/S2 causal mutants are retained at exact scope. | Preserve each required genuine failure/control and its exact source/evidence. Do not rerun or recreate cancelled own-code/DATA/donor fences, and do not remove a real failing test just because it fails. No new mutation list is invented here. |
| `approved_tree_install_green` | Brain PLAN B10, M79, P7-S2/S3 and the report's actual-install row. The approved official artifact is installed by the original Root authority; exact vendor/image/tar/custody checks and the physical installed-tree measurement agree with the approved source. | Offline candidate digests, materialization receipts, declared DATA or a synthetic fixture cannot establish the actual approved installation or publish its SafeBox pin. Existing original namespace-only controls retain their bounded scope. |
| `install_restart_activation_rollback_green` | Brain PLAN B10/B12 and P7-S3: authenticated original Root invocation, no duplicate/concurrent install, actual partial-failure/restart reconciliation, original release/confirmed-slot/SF1 admission, measured-tree activation and rollback to the retained prior version. | No approval from INIT/bootstrap, new authority, private-key bridge or candidate-only digest. Existing real lifecycle/process/FD/deadline and rollback protections remain. |
| `official_portal_account_canary_status_green` | M79 step5, M80, Brain PLAN B6/B7/B11/B12 and SIGNIN-AT-P7-P8-ACCEPTANCE-20261113. Official portal sign-in and human account action; actual account check and first canary; independent truthful Connected/Authentication Required/Unavailable/Rate Limited/Error status with no secret leakage. | Prepare the path before the single approved acceptance session. No premature sign-in, paid request, password/token extraction, synthetic account readiness or invented extra probe/soak. LIVE remains a separate user-only act. |
| `router_native_container_green` | Brain PLAN B10/B12, AR-P-07, readme "Tests on the router itself" and approved P7-S4. Applicable actual target-hardware/native Root/UID/process/container checks, including the original brain-role protections and read-only C8–C14 subset, with source/receipt/archive/owned cleanup and contemporaneous load. | Use the official closed runner on Phase 7's trader-test2 under P7-CLOSURE-TEST2-20261201. Phase acceptance requires the integrated native result. |
| `b12_claude_read_only_cycle_green` | Brain PLAN B12 as amended by row P7-CLOSURE/B12-GEMINI-HALF. Containers RUNNING, the read-only C8–C14 subset on the router, one Claude PREDICTION record through the real core cycle, the Claude tile, brain-only rollback; market data remains unaffected. | Requires the real runner/Core cycle (B7/B8) and the Claude portal producer dependencies. The Gemini PREDICTION record and tile belong to Phase 8 acceptance on the same rollout. One upstream component pass does not replace the downstream integrated rehearsal. |
| `regression_green` | Unchanged AR-P-00 common name. Brain PLAN gates (a) and (b), and complete required exact-source whole/affected official Linux B and tool-required file-I/O A, all affected importers, required native/full-phase acceptance and applicable genuine controls under the final-train/delta rules. | This existing common name carries the whole-gates obligation; no duplicate "extra gates" name is added. A selected component or diagnostic pass cannot supply the full required result. |
| `docs_updated` | Unchanged AR-P-00 common name and M85. Current report, exact receipt/source/archive pointers, remaining-debt/component dispositions, HANDOFF and existing canonical memory accurately reflect the final accepted source and deployment. | This draft, an old status line or a proposed patch is not closure evidence. Preserve original RED/INFRA outcomes and unfinished obligations. |
| `user_approval` | Unchanged AR-P-00 common name; EXIT-NAMES-P7-P8-20261113 and actual closure decision. Show these exact names and current evidence at closure and record the user's actual phase approval through the original gate result path. | No value is supplied here. Plan approval, test capacity and "continue" are not fabricated phase_gate rows. No new endpoint or writer of gate results is proposed, and LIVE authorization remains separate. |

## Registration limits

AR-P-07 now lists the nine registered PHASE_7_EXIT_NAMES and unchanged COMMON_EXIT_NAMES
individually while preserving its existing VOID passage. The gate evaluation and all other
phase mappings remain unchanged. Registration supplies no defaults, prefilled results or
new API/AI authority to write phase_gate. The final exact-name presentation and actual user
closure decision remain open.

Current state of all12 result rows: NOT_RECORDED_BY_THIS_PROPOSAL. The exact
PHASE_7 list has not yet been presented under the existing closure decision.


## Prepared implementation and limits

Canonical proposal is `.cache/p7-claude-provider/continuation-20261124/phase7-exit-registration-proposal/MANIFEST.json`, SHA256 `37a048c40cdacdad92aa29e047ed76fb81fd1e01e2f667cfe9d87a838ca8788c`, regenerated on `9393dd7e65`. Its patch SHA256 is `ebe6d7395f8461e9dc2a2f03160e9cd78882c8d7b2cb16e82e9bcaac14fbdb3e`. It registers exactly the nine names above plus the three existing common names, changing only the tuple/mapping in `src/trader/config/keys.py` and three focused tests in `tests/unit/config/test_posture_and_phase_gate.py`. Static AST scope, diff checks and exact forward/reverse application passed. The original gate evaluation and other phase mappings retain their bytes. Linux runtime, protected source adoption, integrated review of this proposal and the existing exact-name closure presentation remain pending. Earlier 14-name static evidence retains its historical scope. No gate result is recorded.

Current implementation also updates the AR-P-07 documentation and its existing MA4 control,
so its actual affected scope is four files rather than the earlier two-file cache proposal.
The earlier cache proposal and static checks are historical evidence, not Linux qualification
of the current component candidate.
