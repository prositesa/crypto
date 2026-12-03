# Phase7 OpenMausBot reference delivery

Owner: Codex01a20b62 / win-naji, B5/B6/B10/B12, 2026-11-24.
Disposition: **COMPLETED — REFERENCE_ONLY** on exact shared source `6680ffb9fb`.
The useful quota comparison/control and its integrated review are complete. No
upstream runtime, dependency or implementation was installed/copied. Actual Phase7
runtime/security/account/release acceptance remains OPEN in the phase report.

Reuse frozen upstream `5e3b992220cb04b02590ab338f5ebd6e8fef81c0` and the retained
source/license/capture qualification in
`.cache/external-components-20261107/current-phase56/p6-openmausbot/`.
Its14 rows,16 literal selectors and28 capture-prefix matches are historical
reference proof, not new runs. Current selected source bytes were rechecked;
10 of12 cited product-file observations are byte-identical and every cited
function AST is unchanged. This qualifies reuse of the relevant findings without
claiming that changed whole files or runtime compositions were retested.

| Scoped finding | Useful current delivery and actual control | Remaining phase acceptance |
|---|---|---|
| OMB-P6-01/02: Claude quota/errors | Our pinned2.1.292 already prioritizes a valid answer over structured failure. Upstream newer fields/texts are not evidence for our pin. Added `tests/unit/brain/test_claude_quota_precedence.py` supplies the previously absent rejected-quota plus valid-success case through the real parser/classifier; its failed-call counterpart is main's existing `test_cli_parsers.py::test_a_rejected_rate_limit_is_a_quota_until_its_reset`. Existing throttle/auth/reset controls remain. | New vendor wording/weekly/credits semantics are never guessed; uncaptured semantics retain their provenance debt and await the authorized account session if required. No quota evasion or paid fallback is added. |
| OMB-P6-09: no-tools | Existing `test_without_the_init_event_a_claude_answer_does_not_count` and captured-lockdown `test_m23_the_captured_lockdown_init_stops_the_drain_at_its_line` cover useful comparison boundaries. A final clean response does not prove that no tool ran. | Actual UID/IMAGE/runner/no-tools chain must pass the Phase6/7 native path. |
| OMB-P6-10: lifecycle | Existing execution controls cover cancellation waiting for helper cleanup, cleanup failure withholding output and EOF being insufficient for a terminal receipt. A warm upstream session supplies no replacement ownership authority. | Current installed-root/default composition and native child ownership stay required. |
| OMB-P6-12: egress | The completed pinned comparison identifies DNS rebinding/all-address/private-route cases; the upstream generic-public-target policy cannot prove our approved-host/HTTPS/Binance-denial/all-process routing requirements. Preserve the existing narrower policy; no external proxy is adopted. | Actual native outbound enforcement remains with the original security/runner owners and B12. |
| OMB-P6-13: activation | Our release/installed-tree pins and explicit canary remain authoritative. Existing missing-tree-pin and unknown-release controls are the consumed boundary; upstream feature/version floors cannot supply installed evidence. | Root installation, installed-tree pin, activation and real account/canary acceptance remain OPEN. |
| OMB-P6-14: license | Reuse exact license disposition: root Apache-2.0, enterprise not selected, relevant egress source retains T3 MIT notice. No source copying or runtime installation occurred. | Any later copied selection requires its own exact license/dependency qualification. |

The new test input is explicitly **SYNTHETIC**, derived from our retained CAPTURED
Claude S01 init/answer shape. It is not a new provider capture. On the pre-audit
source `d307a65f38d85e8ba7d52ebb0664043155fd1863` the test was parametrized
(`test_rejected_quota_preserves_a_valid_answer_but_classifies_a_failed_call`); its
two cases passed Linux x86B there, label `P7-QUOTA-PRECEDENCE-B2-20261124`,0.43s
pytest, no failures/skips/deselections, receipt `PROVEN_CLEAN_AND_UNCHANGED`. The
selected A subset was empty. The qualifier byte-verified the archive and removed its
owned frozen worktree. That run is evidence for `d307a65f38` only. The audit of
2026-11-27 (P7-11) dropped the failed-call parameter, which repeated main's
rejected-rate-limit test, and kept the successful case as the plain test
`test_rejected_quota_preserves_a_valid_answer` with its asserts unchanged.
The audited test and its precedence mutant were subsequently exercised on the 4f93f6fbd8
carrier: affected x86 B532 passed and mutant f892fa2b60 failed the intended assertion
(DIAG-P7-QUOTA-MUTANT-4F93F6F-XB, archive SHA256
efc04b378c656f0ea97fd24d6cdb0de52ccf4aa763bc51a83a408c0a73517518).
The report records both exact receipts; that bounded rerun is complete, without replacing
the native composition or other mutation obligations.

Receipt: `.cache/integration/receipts/P7-QUOTA-PRECEDENCE-B2-20261124.json`.
Archive: `.cache/integration/run-logs/P7-QUOTA-PRECEDENCE-B2-20261124.zip`, SHA256
`7233ca32e4087dd8a28f2d636b418a0b31d21d1c0f70954414716def24a11261`.
Current detailed comparison: `.cache/p7-claude-provider/continuation-20261124/openmausbot-current-evidence.json`,
SHA256 `acaade009b3c0e7f5ebd55c0e4fcab57cd8dfd05a6c85c015de48fbe081d66cd`.

Mutant to demonstrate the new control: evaluate structured quota before the
successful-answer branch in `classify`; the successful case must become RED while
the failed-call control retains QUOTA_EXHAUSTED. Against the pre-audit parametrized test on `d307a65f38`, mutation `87b6711de60eedf4bf3bc2467d9d25ff0c263639` was killed on Linux x86B:1 failed/1 passed0.49s, `DIAG-P7-QUOTA-MUTANT-B-20261124`; the successful case caught exactly the intended precedence defect. Source identity held; the byte-verified archive SHA256 is `ebbfb27c48446e7d21ce6f4e7460e49b74aac6b3bbb6eec23a3780a8e212b535`, and the owned mutation source worktree was removed.
That original kill remains evidence for `d307a65f38` only. The later f892fa2b60 kill
above supplies the changed successful-case control on its own exact carrier.
The whole P7 component exit is not declared closed by this bounded x86 result.

## Final current-source reconciliation

The scoped P7 OpenMausBot obligation is completed as **REFERENCE_ONLY** on exact
shared source6680ffb9fb: all12 cited source observations and11 existing scoped
controls match their retained bytes/ASTs. The useful quota comparison delivered the
saved explicitly SYNTHETIC paired control (2PASS, clean receipt) and its killed
priority mutant (1 expectedFAIL/1PASS) on that source; both archives and the existing
integrated review are retained. After the 2026-11-27 audit change of the test, its
leg-B run and mutant rerun were completed by the later 4f93f6fbd8/f892fa2b60 evidence above. Exact root Apache-2.0/NOTICE/T3 MIT texts are rehashed;
enterprise and upstream runtime/dependencies are not selected. Canonical
`continuation-20261124/openmausbot-final-disposition/disposition-6680.json` binds the
current Git blobs, control anchors, license and original receipts. This closes only
the allocated reference/comparison disposition. Actual native no-tools/lifecycle/
network/Root-installed-tree/activation/account/canary and all existing whole-phase
gates and merge/release/deploy/exit obligations remain OPEN in their original
rows; formal P6/P9 closure is not required under PHASE-EXIT-DEPENDENCY-ONLY-20261202; no test is rerun or new vendor capture implied.

Disposition JSON SHA256: `3b4ce84784380b1921ee77d1e67295347c601a0945027eb586f16b1318806553`.
The saved synthetic experiment is reference evidence for the unchanged consumed
parser boundary; it is not a new required shared-runtime module. Exact current
source/control/license anchors and original archive hashes are in that manifest.
