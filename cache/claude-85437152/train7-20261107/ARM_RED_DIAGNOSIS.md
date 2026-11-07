# train7-arm RED (router leg B, carrier b5d8ab1fa, receipt PROVEN_CLEAN_AND_UNCHANGED)

Result: 87 failed / 11292 passed (run-0001, 2026-11-07 ~23:08). Failures copied here (train7-arm-failures.json).

## Finding 1 (MEASURED, deterministic): 28 x tests/unit/deploy/test_brain_image.py are INHERITED from PR142, not a union defect
- Failure: `test_pid1_builtin_gate_refuses_before_copy_or_external_command[*]`: dash exit 2, stderr
  `Syntax error: end of file unexpected (expecting "fi")`, expected 78.
- Cause: the test slices `deploy/router/entrypoint.sh` at the FIRST `unset _trader_current _trader_next`.
  aaf03383a (sbox maintenance bootstrap, in PR142/PR136 ancestry) added an `if [ "$ROLE" = sbox ]` block at
  the top whose body holds that string at line 16, so the slice ends inside the `if` and dash reports a
  syntax error before the brain export gate (line ~52) can exit 78.
- Identity proof: test blob 282afc12a and entrypoint blob 0b01ffa33 are byte-identical at PR142 head
  cc4451e7e, PR136 head 60be41a2c and train 7 HEAD; the test runs only /bin/dash on that text, so the result
  is the same on those heads (and on x86 Debian dash). PR48 head 47f53d8a3 has the same test blob with
  entrypoint b680ac952 (first unset at line 29, no sbox block).
- Owner: the files are in Root's PR142/PR131 lease; fix belongs there (or a RELEASE to Claude).

## Remaining 59: attribution run in progress
Router runs of the 18 failing files at PR142 head cc4451e7e and PR48 head 47f53d8a3 (labels t7diag-h*), to
split inherited-from-source versus union defects before any change. No fix is guessed.

## Finding 2 (MEASURED, router run t7diag-hcc4451e7e, receipt PROVEN_CLEAN_AND_UNCHANGED): 83 of 87 reproduce on PR142's head ALONE
PR142 head cc4451e7e, the same 18 test files, router leg B: 84 failed / 738 passed (h142-cc4451e7e-arm-failures.json).
83 test ids fail on both cc4451e7e and the train; they are INHERITED from PR142, not union defects:
28 test_brain_image, 12 test_image_release_coupling, 11 test_admin_accounts, 9 test_admin_account_rules,
4 test_records, 4 test_entrypoint_static, 2 test_wrappers_static, 2 test_admin, 2 test_invocation_runtime,
2 test_brain_clock_observer_lifecycle, 2 test_brain_account_status, 1 each test_core_runner_loopback,
test_record_v2, test_authority, test_control_runtime, test_safety_admin_binding.
1 id fails only on PR142 (test_wrappers_static::test_documentation_keeps_c3_and_unimplemented_runtime_explicit):
the train carries PR48's version of that test (83baf1a2), which passes.

## Train-only (4), attribution continuing
- tests/hardening/h2/test_mutations.py::test_h2_m09_an_emergency_journal_opened_over_a_torn_tail_is_caught
  ("the H2 check passed on the mutant"): test blob equals PR142's (fc103599), so the union changed the mutated
  source or its guard.
- tests/unit/deploy/test_container_checks.py (3 ids: baked source identity / copy census CONTEXT_COPY_SCOPE /
  source identity): the train carries PR136's test blob bb46613f, PR142 has f06ccda1.
Next: PR48 head run (in progress), then PR136 head for these two files, before any change.

## Finding 3 (MEASURED by blob/diff): the 3 test_container_checks ids are PR136-over-PR142 drift
The train carries PR136's scripts/container_checks.py (15022b5d) and its test (bb46613f), but PR142's NEWER
deploy/router/Dockerfile (2b246f18) and .dockerignore (8c21bfda). PR136's own Dockerfile de7c43fc/.dockerignore
9664087c predate 142's last change, which adds `COPY safebox_state.py /usr/local/lib/trader-vps/`,
`COPY core-builder-subsets.json /opt/sbox-bootstrap/` and the sbox-bootstrap/ ignore exceptions. The failure lines
name exactly those inputs (safebox_state.py missing from the source-identity set, core-builder-subsets.json and
the extra COPY destinations in the baked identity, CONTEXT_COPY_SCOPE in the copy census). Owner: PR136 (Root):
136 must be brought onto 142's current Dockerfile/.dockerignore.

## Finding 4 (MEASURED by code; router probe queued): H2-M09 is an equivalent mutant after PR124 (MINE)
PR124 (claude/p5-ejournal-tail, H2-D1) adds a second reopen refusal in EmergencyJournal._reload: a final row
whose byte before the zero filler is not "\n". The H2 physical-reopen check cuts strictly inside a row, so every
cut leaves a non-newline last byte: with only `or checked.torn_tail` removed (M09), H2-D1 still refuses and the
mutant cannot bite. Probe (c85-m09probe c711f5c28, not for merge) runs three mutants on the router: torn_tail
only, H2-D1 only, both. Expected if the cause is right: False, False, True. Fix only after that measurement:
M09 removes the whole torn-tail refusal (both conditions) in PR124, same assertion and check.

## Finding 4 RESULT (MEASURED on the router)
- m09probe-arm (c711f5c28): torn_tail-only mutant does not bite (PASS as expected); current M09 fails also on
  PR124 + main alone (c85-ej 69c54e63e based), so the defect is PR124's, independent of the P6 group. The other
  two probe ids were invalid (a shell heredoc stripped one backslash level, MutantNotAppliedError) and are kept
  as such, not counted.
- m09probe2-arm (dd6fdb267, escapes built with chr(92), receipt PROVEN_CLEAN_AND_UNCHANGED): 3 passed:
  torn_tail-only False, H2-D1-only False, both True. Cause proven.
- Fix: PR124 commit 9b40645a9 (local, branch claude/p5-ejournal-tail after merging main 69c54e63e): M09's mutant
  is the measured combined mutant (strings proven identical to the probe's BOTH_OLD/BOTH_NEW by literal_eval);
  same check and assert_bites. Pregate GREEN (5 affected paths); router run pr124-9b40-arm running.

## Finding 5 (x86 full gate TRAIN7-b5d8ab1fa, receipt clean): 90/leg, A==B
85 ids equal train7-arm's (81 inherited + the 4 train-only); 2 train7-arm ids pass on x86 (ARM-only, inside the
inherited 83). 5 ids the router run never included, all deterministic static scans whose test AND input blobs
are byte-identical to PR142's head (so they fail on PR142 alone; INHERITED):
- tests/safebox/frozen/test_boundary.py (gate/admission.py imports array): admission.py 8eff3d3 = PR142 only.
- tests/safebox/gate/test_http.py (attestd answer.py item.com/turn.com, protocol.py signin.co, sbox_client.py
  charter.co) and test_si5c_system.py (attestd signin.py claude.ai): answer 5aa9572, protocol c5ca361,
  sbox_client 1a80609, signin efe64ed = PR142 (= PR48).
- tests/unit/brain/test_prep_grok.py (EARLY_BRAIN_GRANTS gains brain_status_framing/listener SCOPE-NET rows):
  tests/architecture/rules/scope_brain.py 3a92dea = PR142 = PR136 = PR48.
- tests/unit/scaffold/test_router_test_image.py (AllowUsers): deploy/router/sshd_config 2e7ad5d = PR142 = PR48,
  scripts/router_test_image.py ac7717d and the test c5ec585 unchanged.
Totals: x86 90 = 86 inherited from PR142 + 4 train-only (H2-M09 mine, fixed on PR124; 3 container_checks, Root on PR136).
