# R10 immutable primary-oracle review: last29

Scope: catalogue v7 indexes29:58, immutable bundle-0002/run-0002, source/test checkpoint12337caf. Read-only; no reruns, product imports or canonical writes. Root owns other29 rows, host preservation and final acceptance.

Confirmed29/29 local candidate kills:28 primary behavioral/audit contracts and1 separately scoped retained-encoding public normal-form contract (BRAKE-TIE). No local survivor/infra/error/skip or equivalent. Reused26 distinct same-selector GREEN baselines. Whole run remains54 automatic kills,2survivors,2equivalents with zero credit.

Bindings: catalogue `99fec7bb21433e90d1b0227fd84875bc861bce06e155ff985b1eb7a60e130abc`; bundle `d18e4b739e9efed85aa694490b7a55d066cc70975178e95754e8f33e4e8d7fa7`; results `2680059e67cdd166df17b0891589a2a0bb119bb5b12a8ae0b9d2f9aca37b1cd1`; image `sha256:b04f04597a1f5fc35beac8ef4b61a2d8080135fdaf3740d476cf50b22d3c70ba`.

Every row: complete JUnit case set and collected nodeids match its own baseline; same zero skip inventory, exit1 with assertion-only failures/DIDNOTRAISE; private /work source paths and exact base/mutant module SHA match, zero private bytecode before imports and after tests, exact source restored. No source hash proves a kill by itself; direct assertions reviewed below.

## 29 R10-VIRTUAL-DAILY-V

Positive own headroom and original independently verified answer precede only daily_latch=True. The failure is final independent False contradicted by True, not an invalid seal.

Cases 4, failures 1; baseline `4827e07ac78ce69d4f8f` GREEN. Disposition: CONFIRMED_PRIMARY_BEHAVIORAL_KILL.

Selectors: `tests/unit/risk/test_verify_gates.py::test_virtual_own_guard_blockers_apply_despite_recovered_positive_headroom`.

- `tests.unit.risk.test_verify_gates::test_virtual_own_guard_blockers_apply_despite_recovered_positive_headroom[daily_latch]`: AssertionError: assert not True. tests/unit/risk/test_verify_gates.py:294: in test_virtual_own_guard_blockers_apply_despite_recovered_positive_headroom

## 30 R10-VIRTUAL-TOTAL-V

Healthy virtual guard verifies; total_latch=True alone is resealed. Only total-latch parameter fails; halt companion remains covered.

Cases 2, failures 1; baseline `906019cf85c2a9ccb851` GREEN. Disposition: CONFIRMED_PRIMARY_BEHAVIORAL_KILL.

Selectors: `tests/unit/risk/test_verify_gates.py::test_virtual_global_guard_blockers_apply_to_the_same_virtual_book`.

- `tests.unit.risk.test_verify_gates::test_virtual_global_guard_blockers_apply_to_the_same_virtual_book[total_latch]`: AssertionError: assert not True. tests/unit/risk/test_verify_gates.py:306: in test_virtual_global_guard_blockers_apply_to_the_same_virtual_book

## 31 R10-INTEGRITY-V

Original verifies and present/unflagged enabled integrity remains the healthy companion. Missing and flagged facts incorrectly verify when the own integrity check is disabled.

Cases 3, failures 2; baseline `f47291e12e29a265aa98` GREEN. Disposition: CONFIRMED_PRIMARY_BEHAVIORAL_KILL.

Selectors: `tests/unit/risk/test_verify_gates.py::test_enabled_integrity_requires_its_own_current_unflagged_fact`.

- `tests.unit.risk.test_verify_gates::test_enabled_integrity_requires_its_own_current_unflagged_fact[False-False-False]`: AssertionError: assert True is False. tests/unit/risk/test_verify_gates.py:330: in test_enabled_integrity_requires_its_own_current_unflagged_fact
- `tests.unit.risk.test_verify_gates::test_enabled_integrity_requires_its_own_current_unflagged_fact[True-True-False]`: AssertionError: assert True is False. tests/unit/risk/test_verify_gates.py:330: in test_enabled_integrity_requires_its_own_current_unflagged_fact

## 32 R10-SOURCE-E

Genuine producer-owned positive passes. Only negative origin.book/source metadata changes. _refused fails at RAW GateReport.open before public evaluate; intended raw CALC_FAILURE is not a late catch-all masking the mutant.

Cases 2, failures 2; baseline `deff4f98ab363cc23e3e` GREEN. Disposition: CONFIRMED_PRIMARY_BEHAVIORAL_KILL.

Selectors: `tests/unit/risk/test_r10_mutation_controls.py::test_guard_origin_mismatch_is_a_direct_gate_refusal_after_a_real_owned_positive`.

- `tests.unit.risk.test_r10_mutation_controls::test_guard_origin_mismatch_is_a_direct_gate_refusal_after_a_real_owned_positive[book]`: AssertionError: assert not True. tests/unit/risk/test_r10_mutation_controls.py:324: in test_guard_origin_mismatch_is_a_direct_gate_refusal_after_a_real_owned_positive; tests/unit/risk/test_r10_mutation_controls.py:72: in _refused
- `tests.unit.risk.test_r10_mutation_controls::test_guard_origin_mismatch_is_a_direct_gate_refusal_after_a_real_owned_positive[source]`: AssertionError: assert not True. tests/unit/risk/test_r10_mutation_controls.py:324: in test_guard_origin_mismatch_is_a_direct_gate_refusal_after_a_real_owned_positive; tests/unit/risk/test_r10_mutation_controls.py:72: in _refused

## 33 R10-CANARY-UNAVAILABLE-E

Inactive UNAVAILABLE and genuine active SBOX_LAST/CIJ controls pass. Metadata-only UNAVAILABLE while canary stays active wrongly leaves raw gate open.

Cases 2, failures 2; baseline `356c0378713f9569b13a` GREEN. Disposition: CONFIRMED_PRIMARY_BEHAVIORAL_KILL.

Selectors: `tests/unit/risk/test_r10_mutation_controls.py::test_unavailable_canary_metadata_cannot_authorize_an_active_real_snapshot`.

- `tests.unit.risk.test_r10_mutation_controls::test_unavailable_canary_metadata_cannot_authorize_an_active_real_snapshot[SBOX_LAST]`: AssertionError: assert not True. tests/unit/risk/test_r10_mutation_controls.py:349: in test_unavailable_canary_metadata_cannot_authorize_an_active_real_snapshot; tests/unit/risk/test_r10_mutation_controls.py:72: in _refused
- `tests.unit.risk.test_r10_mutation_controls::test_unavailable_canary_metadata_cannot_authorize_an_active_real_snapshot[CIJ]`: AssertionError: assert not True. tests/unit/risk/test_r10_mutation_controls.py:349: in test_unavailable_canary_metadata_cannot_authorize_an_active_real_snapshot; tests/unit/risk/test_r10_mutation_controls.py:72: in _refused

## 34 R10-CANARY-PAUSE-E

TRADE_AT_CAP with foreign evidence and PAUSE with own evidence are valid positives. PAUSE with foreign evidence wrongly opens raw gate for both real sources.

Cases 2, failures 2; baseline `a7781b647edd4215ca60` GREEN. Disposition: CONFIRMED_PRIMARY_BEHAVIORAL_KILL.

Selectors: `tests/unit/risk/test_r10_mutation_controls.py::test_canary_pause_uses_evidence_venue_and_trade_at_cap_keeps_the_other_venue`.

- `tests.unit.risk.test_r10_mutation_controls::test_canary_pause_uses_evidence_venue_and_trade_at_cap_keeps_the_other_venue[SBOX_LAST]`: AssertionError: assert not True. tests/unit/risk/test_r10_mutation_controls.py:373: in test_canary_pause_uses_evidence_venue_and_trade_at_cap_keeps_the_other_venue; tests/unit/risk/test_r10_mutation_controls.py:72: in _refused
- `tests.unit.risk.test_r10_mutation_controls::test_canary_pause_uses_evidence_venue_and_trade_at_cap_keeps_the_other_venue[CIJ]`: AssertionError: assert not True. tests/unit/risk/test_r10_mutation_controls.py:373: in test_canary_pause_uses_evidence_venue_and_trade_at_cap_keeps_the_other_venue; tests/unit/risk/test_r10_mutation_controls.py:72: in _refused

## 35 R10-P5-GLOBAL-E

Healthy candidate plus foreign BYBIT/OKX network outage remains allowed for False/None permission; foreign True must globally close RAW gate. Both True cases fail at report.open, before independent verification or public late calculation.

Cases 7, failures 2; baseline `29b48425db6373b9434b` GREEN. Disposition: CONFIRMED_PRIMARY_BEHAVIORAL_KILL.

Selectors: `tests/unit/risk/test_r10_mutation_controls.py::test_foreign_p5_permission_is_global_only_when_on_and_its_network_fault_stays_local`, `tests/unit/risk/test_r10_mutation_controls.py::test_p5_unknown_permission_is_still_a_local_candidate_veto`.

- `tests.unit.risk.test_r10_mutation_controls::test_foreign_p5_permission_is_global_only_when_on_and_its_network_fault_stays_local[True-BYBIT]`: AssertionError: assert not True. tests/unit/risk/test_r10_mutation_controls.py:392: in test_foreign_p5_permission_is_global_only_when_on_and_its_network_fault_stays_local; tests/unit/risk/test_r10_mutation_controls.py:72: in _refused
- `tests.unit.risk.test_r10_mutation_controls::test_foreign_p5_permission_is_global_only_when_on_and_its_network_fault_stays_local[True-OKX]`: AssertionError: assert not True. tests/unit/risk/test_r10_mutation_controls.py:392: in test_foreign_p5_permission_is_global_only_when_on_and_its_network_fault_stays_local; tests/unit/risk/test_r10_mutation_controls.py:72: in _refused

## 36 R10-P5-GLOBAL-V

Healthy candidate verifies; foreign False/None/outage companions pass. Foreign withdrawal True wrongly independently verifies for both venues.

Cases 6, failures 2; baseline `4fa3880e32922e100bf1` GREEN. Disposition: CONFIRMED_PRIMARY_BEHAVIORAL_KILL.

Selectors: `tests/unit/risk/test_verify_gates.py::test_foreign_p5_withdrawal_detection_is_a_global_raw_veto`.

- `tests.unit.risk.test_verify_gates::test_foreign_p5_withdrawal_detection_is_a_global_raw_veto[True-BYBIT]`: AssertionError: assert True is (True is not True). tests/unit/risk/test_verify_gates.py:397: in test_foreign_p5_withdrawal_detection_is_a_global_raw_veto
- `tests.unit.risk.test_verify_gates::test_foreign_p5_withdrawal_detection_is_a_global_raw_veto[True-OKX]`: AssertionError: assert True is (True is not True). tests/unit/risk/test_verify_gates.py:397: in test_foreign_p5_withdrawal_detection_is_a_global_raw_veto

## 37 R10-POLICY-GATES-HASH

All8 consumed gate-setting changes collide at direct policy-hash inequality. This is an audit/prior binding failure before any changed gate admission, not a claim the changed settings are passing economic cases.

Cases 8, failures 8; baseline `de8f5cbb8a845bf47aa8` GREEN. Disposition: CONFIRMED_PRIMARY_BEHAVIORAL_KILL.

Selectors: `tests/unit/risk/test_r10_gate_contracts.py::test_every_explicit_gate_setting_is_bound_and_a_changed_policy_cannot_reuse_prior`.

- `tests.unit.risk.test_r10_gate_contracts::test_every_explicit_gate_setting_is_bound_and_a_changed_policy_cannot_reuse_prior[instrument_max_age_ns]`: AssertionError: assert '97fae7a974c7c4313c9d4c57d897dcf45781563544e26da384f8ff1db4760fad' != '97fae7a974c7c4313c9d4c57d897dcf45781563544e26da384f8ff1db4760fad'. tests/unit/risk/test_r10_gate_contracts.py:715: in test_every_explicit_gate_setting_is_bound_and_a_changed_policy_cannot_reuse_prior
- `tests.unit.risk.test_r10_gate_contracts::test_every_explicit_gate_setting_is_bound_and_a_changed_policy_cannot_reuse_prior[depth_snapshot_max_age_ns]`: AssertionError: assert '97fae7a974c7c4313c9d4c57d897dcf45781563544e26da384f8ff1db4760fad' != '97fae7a974c7c4313c9d4c57d897dcf45781563544e26da384f8ff1db4760fad'. tests/unit/risk/test_r10_gate_contracts.py:715: in test_every_explicit_gate_setting_is_bound_and_a_changed_policy_cannot_reuse_prior
- `tests.unit.risk.test_r10_gate_contracts::test_every_explicit_gate_setting_is_bound_and_a_changed_policy_cannot_reuse_prior[operating_max_age_ns]`: AssertionError: assert '97fae7a974c7c4313c9d4c57d897dcf45781563544e26da384f8ff1db4760fad' != '97fae7a974c7c4313c9d4c57d897dcf45781563544e26da384f8ff1db4760fad'. tests/unit/risk/test_r10_gate_contracts.py:715: in test_every_explicit_gate_setting_is_bound_and_a_changed_policy_cannot_reuse_prior
- `tests.unit.risk.test_r10_gate_contracts::test_every_explicit_gate_setting_is_bound_and_a_changed_policy_cannot_reuse_prior[fee_max_age_ns]`: AssertionError: assert '97fae7a974c7c4313c9d4c57d897dcf45781563544e26da384f8ff1db4760fad' != '97fae7a974c7c4313c9d4c57d897dcf45781563544e26da384f8ff1db4760fad'. tests/unit/risk/test_r10_gate_contracts.py:715: in test_every_explicit_gate_setting_is_bound_and_a_changed_policy_cannot_reuse_prior
- `tests.unit.risk.test_r10_gate_contracts::test_every_explicit_gate_setting_is_bound_and_a_changed_policy_cannot_reuse_prior[bracket_max_age_ns]`: AssertionError: assert '97fae7a974c7c4313c9d4c57d897dcf45781563544e26da384f8ff1db4760fad' != '97fae7a974c7c4313c9d4c57d897dcf45781563544e26da384f8ff1db4760fad'. tests/unit/risk/test_r10_gate_contracts.py:715: in test_every_explicit_gate_setting_is_bound_and_a_changed_policy_cannot_reuse_prior
- `tests.unit.risk.test_r10_gate_contracts::test_every_explicit_gate_setting_is_bound_and_a_changed_policy_cannot_reuse_prior[schedule_max_age_ns]`: AssertionError: assert '97fae7a974c7c4313c9d4c57d897dcf45781563544e26da384f8ff1db4760fad' != '97fae7a974c7c4313c9d4c57d897dcf45781563544e26da384f8ff1db4760fad'. tests/unit/risk/test_r10_gate_contracts.py:715: in test_every_explicit_gate_setting_is_bound_and_a_changed_policy_cannot_reuse_prior
- `tests.unit.risk.test_r10_gate_contracts::test_every_explicit_gate_setting_is_bound_and_a_changed_policy_cannot_reuse_prior[integrity_enabled]`: AssertionError: assert '97fae7a974c7c4313c9d4c57d897dcf45781563544e26da384f8ff1db4760fad' != '97fae7a974c7c4313c9d4c57d897dcf45781563544e26da384f8ff1db4760fad'. tests/unit/risk/test_r10_gate_contracts.py:715: in test_every_explicit_gate_setting_is_bound_and_a_changed_policy_cannot_reuse_prior
- `tests.unit.risk.test_r10_gate_contracts::test_every_explicit_gate_setting_is_bound_and_a_changed_policy_cannot_reuse_prior[integrity_max_age_ns]`: AssertionError: assert '97fae7a974c7c4313c9d4c57d897dcf45781563544e26da384f8ff1db4760fad' != '97fae7a974c7c4313c9d4c57d897dcf45781563544e26da384f8ff1db4760fad'. tests/unit/risk/test_r10_gate_contracts.py:715: in test_every_explicit_gate_setting_is_bound_and_a_changed_policy_cannot_reuse_prior

## 38 R10-POLICY-ORIGIN-HASH

All5 origin metadata variations collide at direct policy-hash inequality after genuine original positive. Deliberately forged metadata is a negative binding perturbation, never claimed a healthy guard producer.

Cases 5, failures 5; baseline `a80f984e46b3552b4e11` GREEN. Disposition: CONFIRMED_PRIMARY_BEHAVIORAL_KILL.

Selectors: `tests/unit/risk/test_r10_gate_contracts.py::test_guard_source_and_virtual_identity_metadata_are_policy_bound`.

- `tests.unit.risk.test_r10_gate_contracts::test_guard_source_and_virtual_identity_metadata_are_policy_bound[book-SIMULATION]`: AssertionError: assert 'a9a2da410625abe6aa96b0a9125d3bed9a89bcb111a4eb569b5ed79be6e9b84d' != 'a9a2da410625abe6aa96b0a9125d3bed9a89bcb111a4eb569b5ed79be6e9b84d'. tests/unit/risk/test_r10_gate_contracts.py:738: in test_guard_source_and_virtual_identity_metadata_are_policy_bound
- `tests.unit.risk.test_r10_gate_contracts::test_guard_source_and_virtual_identity_metadata_are_policy_bound[source-SBOX_CLIENT]`: AssertionError: assert 'a9a2da410625abe6aa96b0a9125d3bed9a89bcb111a4eb569b5ed79be6e9b84d' != 'a9a2da410625abe6aa96b0a9125d3bed9a89bcb111a4eb569b5ed79be6e9b84d'. tests/unit/risk/test_r10_gate_contracts.py:738: in test_guard_source_and_virtual_identity_metadata_are_policy_bound
- `tests.unit.risk.test_r10_gate_contracts::test_guard_source_and_virtual_identity_metadata_are_policy_bound[virtual_account_hash-aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa]`: AssertionError: assert 'a9a2da410625abe6aa96b0a9125d3bed9a89bcb111a4eb569b5ed79be6e9b84d' != 'a9a2da410625abe6aa96b0a9125d3bed9a89bcb111a4eb569b5ed79be6e9b84d'. tests/unit/risk/test_r10_gate_contracts.py:738: in test_guard_source_and_virtual_identity_metadata_are_policy_bound
- `tests.unit.risk.test_r10_gate_contracts::test_guard_source_and_virtual_identity_metadata_are_policy_bound[canary_source-SBOX_LAST]`: AssertionError: assert 'a9a2da410625abe6aa96b0a9125d3bed9a89bcb111a4eb569b5ed79be6e9b84d' != 'a9a2da410625abe6aa96b0a9125d3bed9a89bcb111a4eb569b5ed79be6e9b84d'. tests/unit/risk/test_r10_gate_contracts.py:738: in test_guard_source_and_virtual_identity_metadata_are_policy_bound
- `tests.unit.risk.test_r10_gate_contracts::test_guard_source_and_virtual_identity_metadata_are_policy_bound[canary_other_venues-PAUSE]`: AssertionError: assert 'a9a2da410625abe6aa96b0a9125d3bed9a89bcb111a4eb569b5ed79be6e9b84d' != 'a9a2da410625abe6aa96b0a9125d3bed9a89bcb111a4eb569b5ed79be6e9b84d'. tests/unit/risk/test_r10_gate_contracts.py:738: in test_guard_source_and_virtual_identity_metadata_are_policy_bound

## 39 R10-BRAKE-DEDUP

Both duplicate encodings produce actual.720 versus independently exact72/125=.576 expected. Both approvals are present before the quantity assertion; no minimum-notional rejection or late CALC_FAILURE kills it.

Cases 2, failures 2; baseline `b95b516b7a0ca2c1d0f9` GREEN. Disposition: CONFIRMED_PRIMARY_BEHAVIORAL_KILL.

Selectors: `tests/unit/risk/test_r10_gate_contracts.py::test_approved_downward_factor_permutations_keep_multiplicity_and_full_audit`.

- `tests.unit.risk.test_r10_gate_contracts::test_approved_downward_factor_permutations_keep_multiplicity_and_full_audit[duplicate0]`: AssertionError: assert Fraction(18, 25) == Fraction(72, 125). tests/unit/risk/test_r10_gate_contracts.py:780: in test_approved_downward_factor_permutations_keep_multiplicity_and_full_audit
- `tests.unit.risk.test_r10_gate_contracts::test_approved_downward_factor_permutations_keep_multiplicity_and_full_audit[duplicate1]`: AssertionError: assert Fraction(18, 25) == Fraction(72, 125). tests/unit/risk/test_r10_gate_contracts.py:780: in test_approved_downward_factor_permutations_keep_multiplicity_and_full_audit

## 40 R10-BRAKE-TIE

Only duplicate=.80 in genuine approved.576/57.6USD case fails public map(str,tuple) equality at788. Approval presence, min_notional50, exact quantity and independent verify assertions precede it and pass. Count/multiplicity and full fingerprint/prior checks exist; the latter occur after this failure, so not claimed executed on this failing parameter. This is retained-encoding public normal-form behavior ONLY, not a changed quantity, profit or canonical policy-hash result.

Cases 4, failures 1; baseline `3a7b05495995cce95c9c` GREEN. Disposition: CONFIRMED_PUBLIC_NORMAL_FORM_KILL.

Selectors: `tests/unit/risk/test_r10_gate_contracts.py::test_downward_factor_hash_normal_form_retains_numeric_equal_duplicate_factors`, `tests/unit/risk/test_r10_gate_contracts.py::test_approved_downward_factor_permutations_keep_multiplicity_and_full_audit`.

- `tests.unit.risk.test_r10_gate_contracts::test_approved_downward_factor_permutations_keep_multiplicity_and_full_audit[duplicate1]`: AssertionError: assert ('0.8', '0.80', '0.9') == ('0.80', '0.8', '0.9'). tests/unit/risk/test_r10_gate_contracts.py:788: in test_approved_downward_factor_permutations_keep_multiplicity_and_full_audit

## 41 R10-INPUT-ORDER

Genuine approved single/multi-account cases precede semantically keyed outer-row reversal. Failures are direct content_hash mismatch at444/550; nine affected permutations include instrument-keyed serializer branches. No missing economics or fake guard.

Cases 19, failures 9; baseline `df30f2fa4024de1698b5` GREEN. Disposition: CONFIRMED_PRIMARY_BEHAVIORAL_KILL.

Selectors: `tests/unit/risk/test_r10_gate_contracts.py::test_semantic_collection_order_preserves_approval_audit_and_prior_identity`, `tests/unit/risk/test_r10_gate_contracts.py::test_approved_two_account_permutations_preserve_complete_audit_and_prior`.

- `tests.unit.risk.test_r10_gate_contracts::test_approved_two_account_permutations_preserve_complete_audit_and_prior[instruments]`: AssertionError: assert 'a3dcc0833505e750193ff2be41b1873a88b7ff9375f70da81857added9ba1c12' == '48981aa18c44bcb4288ede08719d5908dd716b8c68c60435649a1c8853e4f0b9'. tests/unit/risk/test_r10_gate_contracts.py:444: in test_approved_two_account_permutations_preserve_complete_audit_and_prior
- `tests.unit.risk.test_r10_gate_contracts::test_approved_two_account_permutations_preserve_complete_audit_and_prior[markets]`: AssertionError: assert '2c700b09af367db50f5eba6722eaae77ccbb2df1a4c9a56e1105f33918148c01' == '48981aa18c44bcb4288ede08719d5908dd716b8c68c60435649a1c8853e4f0b9'. tests/unit/risk/test_r10_gate_contracts.py:444: in test_approved_two_account_permutations_preserve_complete_audit_and_prior
- `tests.unit.risk.test_r10_gate_contracts::test_approved_two_account_permutations_preserve_complete_audit_and_prior[fees]`: AssertionError: assert 'b18a3b53e5955a3c3c83a2b16c609a0bb62b15fa6b88fea6a03486603889593a' == '48981aa18c44bcb4288ede08719d5908dd716b8c68c60435649a1c8853e4f0b9'. tests/unit/risk/test_r10_gate_contracts.py:444: in test_approved_two_account_permutations_preserve_complete_audit_and_prior
- `tests.unit.risk.test_r10_gate_contracts::test_approved_two_account_permutations_preserve_complete_audit_and_prior[coin_mappings]`: AssertionError: assert 'aa5e9104710f723248cbd50105efeaeb4d318aa08e4cf5682188c546666203ef' == '48981aa18c44bcb4288ede08719d5908dd716b8c68c60435649a1c8853e4f0b9'. tests/unit/risk/test_r10_gate_contracts.py:444: in test_approved_two_account_permutations_preserve_complete_audit_and_prior
- `tests.unit.risk.test_r10_gate_contracts::test_approved_two_account_permutations_preserve_complete_audit_and_prior[combined]`: AssertionError: assert '47ece612ebfc5b83e8adadc9659c6fb2001327842a0412673210b947fd68b3bc' == '48981aa18c44bcb4288ede08719d5908dd716b8c68c60435649a1c8853e4f0b9'. tests/unit/risk/test_r10_gate_contracts.py:444: in test_approved_two_account_permutations_preserve_complete_audit_and_prior
- `tests.unit.risk.test_r10_gate_contracts::test_semantic_collection_order_preserves_approval_audit_and_prior_identity[instruments]`: AssertionError: assert '34b75a781065fb8aa0506f4cfac19c3b4e2648bbb431627171e3596749a83b18' == 'adbc0f38244270164696e8f54165f2baf29395132173db5da7057f1a9c427c00'. tests/unit/risk/test_r10_gate_contracts.py:550: in test_semantic_collection_order_preserves_approval_audit_and_prior_identity
- `tests.unit.risk.test_r10_gate_contracts::test_semantic_collection_order_preserves_approval_audit_and_prior_identity[markets]`: AssertionError: assert '02240872452c5e4badb005fa62859cd1bef2cad8e924ba8d867a0c67c8d150a7' == 'adbc0f38244270164696e8f54165f2baf29395132173db5da7057f1a9c427c00'. tests/unit/risk/test_r10_gate_contracts.py:550: in test_semantic_collection_order_preserves_approval_audit_and_prior_identity
- `tests.unit.risk.test_r10_gate_contracts::test_semantic_collection_order_preserves_approval_audit_and_prior_identity[fees]`: AssertionError: assert 'c41eb915ec1f9fe6bb0da804436db3046efea33d81fc65cf942e0f7c19426e64' == 'adbc0f38244270164696e8f54165f2baf29395132173db5da7057f1a9c427c00'. tests/unit/risk/test_r10_gate_contracts.py:550: in test_semantic_collection_order_preserves_approval_audit_and_prior_identity
- `tests.unit.risk.test_r10_gate_contracts::test_semantic_collection_order_preserves_approval_audit_and_prior_identity[coin_mappings]`: AssertionError: assert 'ba21af5e196bf35632d3f30e388ed7d7801ec70db4ed518621649fe15f20be45' == 'adbc0f38244270164696e8f54165f2baf29395132173db5da7057f1a9c427c00'. tests/unit/risk/test_r10_gate_contracts.py:550: in test_semantic_collection_order_preserves_approval_audit_and_prior_identity

## 42 R10-POSITION-ORDER

Genuine multi-account positive remains before reversed held positions. Direct canonical input hash and complete fingerprint mismatch pin same economic collection ordering; actual original guard is retained.

Cases 15, failures 3; baseline `d36367667c020dfd6cab` GREEN. Disposition: CONFIRMED_PRIMARY_BEHAVIORAL_KILL.

Selectors: `tests/unit/risk/test_r10_gate_contracts.py::test_nested_account_order_preserves_economic_result_and_authentic_guard`, `tests/unit/risk/test_r10_gate_contracts.py::test_approved_two_account_permutations_preserve_complete_audit_and_prior`.

- `tests.unit.risk.test_r10_gate_contracts::test_approved_two_account_permutations_preserve_complete_audit_and_prior[positions]`: AssertionError: assert 'b117c6a8dac676ee310f3883c6dd196c55dd3471596c484919cda59024211d55' == '99821fc4f26c5ca7c83ca8608fa39a8e440852a080f811b61efd9554bd0082d1'. tests/unit/risk/test_r10_gate_contracts.py:444: in test_approved_two_account_permutations_preserve_complete_audit_and_prior
- `tests.unit.risk.test_r10_gate_contracts::test_approved_two_account_permutations_preserve_complete_audit_and_prior[combined]`: AssertionError: assert 'b117c6a8dac676ee310f3883c6dd196c55dd3471596c484919cda59024211d55' == '99821fc4f26c5ca7c83ca8608fa39a8e440852a080f811b61efd9554bd0082d1'. tests/unit/risk/test_r10_gate_contracts.py:444: in test_approved_two_account_permutations_preserve_complete_audit_and_prior
- `tests.unit.risk.test_r10_gate_contracts::test_nested_account_order_preserves_economic_result_and_authentic_guard[positions]`: assert ('{"approved_notional_fraction":"0.01","approved_notional_usd":"100","approved_quantity":"1","binding_constraint":null,"binding_scope":"VENUE","book":"PAPER","cvar_contribution_fraction":null,"decision":"APPROVED","derived_hash":"519. tests/unit/risk/test_r10_gate_contracts.py:566: in test_nested_account_order_preserves_economic_result_and_authentic_guard

## 43 R10-ACCOUNT-ORDER

Actual approved two-account state proves current case. Reversing accounts/venue_operating changes input hashes; structural rich-fixture failure is additional evidence, not the sole economic control.

Cases 14, failures 4; baseline `16d18c331abb07b580d5` GREEN. Disposition: CONFIRMED_PRIMARY_BEHAVIORAL_KILL.

Selectors: `tests/unit/risk/test_r10_gate_contracts.py::test_rich_normal_form_keeps_segments_distinct_and_sorts_only_semantic_collections`, `tests/unit/risk/test_r10_gate_contracts.py::test_approved_two_account_permutations_preserve_complete_audit_and_prior`.

- `tests.unit.risk.test_r10_gate_contracts::test_approved_two_account_permutations_preserve_complete_audit_and_prior[accounts]`: AssertionError: assert 'b4159bfcfd1a877f9faa888a498b1fb99ff6eb70e896e3928f76a5b30d492b36' == '99821fc4f26c5ca7c83ca8608fa39a8e440852a080f811b61efd9554bd0082d1'. tests/unit/risk/test_r10_gate_contracts.py:444: in test_approved_two_account_permutations_preserve_complete_audit_and_prior
- `tests.unit.risk.test_r10_gate_contracts::test_approved_two_account_permutations_preserve_complete_audit_and_prior[venue_operating]`: AssertionError: assert 'dedf0951da4e42c07b869aaa5e2f8ef97a300f6243414e2e874115dda5453ffa' == '99821fc4f26c5ca7c83ca8608fa39a8e440852a080f811b61efd9554bd0082d1'. tests/unit/risk/test_r10_gate_contracts.py:444: in test_approved_two_account_permutations_preserve_complete_audit_and_prior
- `tests.unit.risk.test_r10_gate_contracts::test_approved_two_account_permutations_preserve_complete_audit_and_prior[combined]`: AssertionError: assert '87206c048eb7d3a9f6d49ffebd6952838b95af53eecde63128caa1291bbae1d0' == '99821fc4f26c5ca7c83ca8608fa39a8e440852a080f811b61efd9554bd0082d1'. tests/unit/risk/test_r10_gate_contracts.py:444: in test_approved_two_account_permutations_preserve_complete_audit_and_prior
- `tests.unit.risk.test_r10_gate_contracts::test_rich_normal_form_keeps_segments_distinct_and_sorts_only_semantic_collections`: AssertionError: assert '9f35901426d767255cbb9a16996ae248a95bec4dd4aae526f7e1dc66ae9ac577' == 'd3938429dcd8c0e86f01937bf320901e095ec903f1c0da2d7ef1886812b6071d'. tests/unit/risk/test_r10_gate_contracts.py:596: in test_rich_normal_form_keeps_segments_distinct_and_sorts_only_semantic_collections

## 44 R10-RESERVATION-ORDER

True positive retains two historical distinct reservation AND intent identities, none the candidate, with real small held/reserved economics. Reversal changes content hash directly. Full prior/fingerprint contract exists in passing baseline.

Cases 19, failures 3; baseline `df30f2fa4024de1698b5` GREEN. Disposition: CONFIRMED_PRIMARY_BEHAVIORAL_KILL.

Selectors: `tests/unit/risk/test_r10_gate_contracts.py::test_semantic_collection_order_preserves_approval_audit_and_prior_identity`, `tests/unit/risk/test_r10_gate_contracts.py::test_approved_two_account_permutations_preserve_complete_audit_and_prior`.

- `tests.unit.risk.test_r10_gate_contracts::test_approved_two_account_permutations_preserve_complete_audit_and_prior[reservations]`: AssertionError: assert 'ef07fec807fb2bc52d36b372a28c5d6af209904a8c8e0e83d726a54513b7a984' == '99821fc4f26c5ca7c83ca8608fa39a8e440852a080f811b61efd9554bd0082d1'. tests/unit/risk/test_r10_gate_contracts.py:444: in test_approved_two_account_permutations_preserve_complete_audit_and_prior
- `tests.unit.risk.test_r10_gate_contracts::test_approved_two_account_permutations_preserve_complete_audit_and_prior[combined]`: AssertionError: assert 'ef07fec807fb2bc52d36b372a28c5d6af209904a8c8e0e83d726a54513b7a984' == '99821fc4f26c5ca7c83ca8608fa39a8e440852a080f811b61efd9554bd0082d1'. tests/unit/risk/test_r10_gate_contracts.py:444: in test_approved_two_account_permutations_preserve_complete_audit_and_prior
- `tests.unit.risk.test_r10_gate_contracts::test_semantic_collection_order_preserves_approval_audit_and_prior_identity[reservations]`: AssertionError: assert 'f18bc2e7a24f2ea9f84c350b1c587a1bae23cc7342d06b40e06e47a6d2e56b20' == 'adbc0f38244270164696e8f54165f2baf29395132173db5da7057f1a9c427c00'. tests/unit/risk/test_r10_gate_contracts.py:550: in test_semantic_collection_order_preserves_approval_audit_and_prior_identity

## 45 R10-DERIVED-ORDER

Stored quantized derived instruments are reversed without rerunning derive; direct derived_hash mismatch at685 precedes full fingerprint/prior checks. Original full approved case is valid.

Cases 1, failures 1; baseline `a1e94562a4dbc32792a7` GREEN. Disposition: CONFIRMED_PRIMARY_BEHAVIORAL_KILL.

Selectors: `tests/unit/risk/test_r10_gate_contracts.py::test_funding_maps_clusters_and_stored_derived_order_preserve_the_full_record`.

- `tests.unit.risk.test_r10_gate_contracts::test_funding_maps_clusters_and_stored_derived_order_preserve_the_full_record`: AssertionError: assert 'cf78458450830df00ffd742bb5a8a3b54e1222bd84cd93595bc222d52f1088c0' == '519c0f3e4346a9fad67561159393c77a93b832eede72288a41474526cfefe6db'. tests/unit/risk/test_r10_gate_contracts.py:685: in test_funding_maps_clusters_and_stored_derived_order_preserve_the_full_record

## 46 R10-D7-EXTERNAL-HASH

Valid canonical captured envelope with BAD external expected reference is accepted. Only external_hash parameter fails DIDNOTRAISE; internal bytes/hash are valid.

Cases 5, failures 1; baseline `85f82e52e88c2de2223d` GREEN. Disposition: CONFIRMED_PRIMARY_BEHAVIORAL_KILL.

Selectors: `tests/unit/risk/test_r10_replay_context.py::test_decode_requires_canonical_strict_bytes_and_the_independent_context_reference`.

- `tests.unit.risk.test_r10_replay_context::test_decode_requires_canonical_strict_bytes_and_the_independent_context_reference[external_hash]`: Failed: DID NOT RAISE any of (ValueError, ValidationError, CanonicalJsonError). tests/unit/risk/test_r10_replay_context.py:402: in test_decode_requires_canonical_strict_bytes_and_the_independent_context_reference

## 47 R10-D7-INTERNAL-HASH

Record timestamp changes by1 under old internal/external hash; only hash parameter fails DIDNOTRAISE. This reaches internal payload binding, not schema/type or child/import error.

Cases 5, failures 1; baseline `85f82e52e88c2de2223d` GREEN. Disposition: CONFIRMED_PRIMARY_BEHAVIORAL_KILL.

Selectors: `tests/unit/risk/test_r10_replay_context.py::test_decode_requires_canonical_strict_bytes_and_the_independent_context_reference`.

- `tests.unit.risk.test_r10_replay_context::test_decode_requires_canonical_strict_bytes_and_the_independent_context_reference[hash]`: Failed: DID NOT RAISE any of (ValueError, ValidationError, CanonicalJsonError). tests/unit/risk/test_r10_replay_context.py:402: in test_decode_requires_canonical_strict_bytes_and_the_independent_context_reference

## 48 R10-D7-CANONICAL-BYTES

One leading space on an otherwise valid canonical context is accepted; whitespace-only DIDNOTRAISE directly proves stored-byte canonicality violation.

Cases 5, failures 1; baseline `85f82e52e88c2de2223d` GREEN. Disposition: CONFIRMED_PRIMARY_BEHAVIORAL_KILL.

Selectors: `tests/unit/risk/test_r10_replay_context.py::test_decode_requires_canonical_strict_bytes_and_the_independent_context_reference`.

- `tests.unit.risk.test_r10_replay_context::test_decode_requires_canonical_strict_bytes_and_the_independent_context_reference[whitespace]`: Failed: DID NOT RAISE any of (ValueError, ValidationError, CanonicalJsonError). tests/unit/risk/test_r10_replay_context.py:402: in test_decode_requires_canonical_strict_bytes_and_the_independent_context_reference

## 49 R10-D7-NESTED-INTEGRITY

After exact guard-wire check, nested BTC sigma mutation serializes without required scenario/context-hash refusal. Failure is the first to_bytes expected exception; the later replay assertion is not claimed reached.

Cases 1, failures 1; baseline `a001d2dd8c54d97c0ee6` GREEN. Disposition: CONFIRMED_PRIMARY_BEHAVIORAL_KILL.

Selectors: `tests/unit/risk/test_r10_replay_context.py::test_exact_guard_wire_order_is_preserved_and_nested_mutation_cannot_bypass_integrity`.

- `tests.unit.risk.test_r10_replay_context::test_exact_guard_wire_order_is_preserved_and_nested_mutation_cannot_bypass_integrity`: Failed: DID NOT RAISE ValueError. tests/unit/risk/test_r10_replay_context.py:327: in test_exact_guard_wire_order_is_preserved_and_nested_mutation_cannot_bypass_integrity

## 50 R10-D7-PRESTATE

Original state yields quantity1; later valid resume multiplier.8 context must yield.8. Both approvals exist, but reset-state mutant returns1 for latter; direct quantity assertion fails.

Cases 1, failures 1; baseline `6626e3c3b449ff92b94d` GREEN. Disposition: CONFIRMED_PRIMARY_BEHAVIORAL_KILL.

Selectors: `tests/unit/risk/test_r10_replay_context.py::test_exact_predecision_state_is_bound_and_restored_instead_of_a_later_state`.

- `tests.unit.risk.test_r10_replay_context::test_exact_predecision_state_is_bound_and_restored_instead_of_a_later_state`: AssertionError: assert Decimal('1.000') == Decimal('0.8'). tests/unit/risk/test_r10_replay_context.py:259: in test_exact_predecision_state_is_bound_and_restored_instead_of_a_later_state

## 51 R10-D7-READINGS

readings+1 leaves legacy derived_hash unchanged yet must alter context hash; mutant produces equal context hashes. Companion floored/atr_bars fail restored InstrumentDerived equality because readings were dropped. No runtime/import/schema error.

Cases 3, failures 3; baseline `e85b60e2def44ae82607` GREEN. Disposition: CONFIRMED_PRIMARY_BEHAVIORAL_KILL.

Selectors: `tests/unit/risk/test_r10_replay_context.py::test_full_statistics_metadata_are_context_bound_even_when_legacy_derived_hash_omits_them`.

- `tests.unit.risk.test_r10_replay_context::test_full_statistics_metadata_are_context_bound_even_when_legacy_derived_hash_omits_them[readings]`: assert '24e21df819a89b0253c3828e55c397db837227d8c53386cd7fc7536865d43e35' != '24e21df819a89b0253c3828e55c397db837227d8c53386cd7fc7536865d43e35'. tests/unit/risk/test_r10_replay_context.py:286: in test_full_statistics_metadata_are_context_bound_even_when_legacy_derived_hash_omits_them
- `tests.unit.risk.test_r10_replay_context::test_full_statistics_metadata_are_context_bound_even_when_legacy_derived_hash_omits_them[floored]`: AssertionError: assert InstrumentDerived(key=InstrumentKey(segment=<ContractVenue.USD_M: 'USD_M'>, symbol='BTCUSDT'), volatility=VolEstimate(coin='BTC', quality=<VolQuality.OK: 'OK'>, sigma_now=Decimal('0.005'), sigma_ref=Decimal('0.005'), . tests/unit/risk/test_r10_replay_context.py:288: in test_full_statistics_metadata_are_context_bound_even_when_legacy_derived_hash_omits_them
- `tests.unit.risk.test_r10_replay_context::test_full_statistics_metadata_are_context_bound_even_when_legacy_derived_hash_omits_them[atr_bars]`: AssertionError: assert InstrumentDerived(key=InstrumentKey(segment=<ContractVenue.USD_M: 'USD_M'>, symbol='BTCUSDT'), volatility=VolEstimate(coin='BTC', quality=<VolQuality.OK: 'OK'>, sigma_now=Decimal('0.005'), sigma_ref=Decimal('0.005'), . tests/unit/risk/test_r10_replay_context.py:288: in test_full_statistics_metadata_are_context_bound_even_when_legacy_derived_hash_omits_them

## 52 R10-D7-SCENARIO-REFERENCE

Incorrect scenario_set_hash in independently rehashed valid-shaped envelope must be rejected. Mutant silently substitutes computed scenario hash; exact scenario_hash parameter gives DIDNOTRAISE, other11 controls remain.

Cases 12, failures 1; baseline `3519a2689afdefcf3dec` GREEN. Disposition: CONFIRMED_PRIMARY_BEHAVIORAL_KILL.

Selectors: `tests/unit/risk/test_r10_replay_context.py::test_even_rehashed_structurally_invalid_contexts_fail_closed`.

- `tests.unit.risk.test_r10_replay_context::test_even_rehashed_structurally_invalid_contexts_fail_closed[scenario_hash]`: Failed: DID NOT RAISE ValidationError. tests/unit/risk/test_r10_replay_context.py:379: in test_even_rehashed_structurally_invalid_contexts_fail_closed

## 53 R10-D7-METHOD-KEYSET

Valid original context replays full approved answer; registry factory explicitly accepts unrelated ui.benchmark field, isolating stronger codec namespace rule. Correctly rehashed policy/derived extra field is incorrectly accepted; both exact expected ValidationError controls give DIDNOTRAISE.

Cases 2, failures 2; baseline `b6634c8574688b7cf022` GREEN. Disposition: CONFIRMED_PRIMARY_BEHAVIORAL_KILL.

Selectors: `tests/unit/risk/test_r10_mutation_controls.py::test_d7_exact_method_namespace_rejects_a_rehashed_unrelated_key_the_factory_ignores`.

- `tests.unit.risk.test_r10_mutation_controls::test_d7_exact_method_namespace_rejects_a_rehashed_unrelated_key_the_factory_ignores[policy]`: Failed: DID NOT RAISE ValidationError. tests/unit/risk/test_r10_mutation_controls.py:422: in test_d7_exact_method_namespace_rejects_a_rehashed_unrelated_key_the_factory_ignores
- `tests.unit.risk.test_r10_mutation_controls::test_d7_exact_method_namespace_rejects_a_rehashed_unrelated_key_the_factory_ignores[derived]`: Failed: DID NOT RAISE ValidationError. tests/unit/risk/test_r10_mutation_controls.py:422: in test_d7_exact_method_namespace_rejects_a_rehashed_unrelated_key_the_factory_ignores

## 54 R10-D4-TP-SHARE-SUM

Exact rational fractions sum1+1e-28 under ROUND_DOWN. Mutant Decimal sum hides overclose and make_intent does not raise close-more-than-position ValidationError. Direct constructor failure; no hostile positive exception converted into fake assert.

Cases 1, failures 1; baseline `31d3129d55112199dd95` GREEN. Disposition: CONFIRMED_PRIMARY_BEHAVIORAL_KILL.

Selectors: `tests/unit/risk/test_r10_numeric_context.py::test_exact_tp_fraction_overclose_is_rejected_even_when_ambient_rounding_hides_it`.

- `tests.unit.risk.test_r10_numeric_context::test_exact_tp_fraction_overclose_is_rejected_even_when_ambient_rounding_hides_it`: Failed: DID NOT RAISE ValidationError. tests/unit/risk/test_r10_numeric_context.py:145: in test_exact_tp_fraction_overclose_is_rejected_even_when_ambient_rounding_hides_it

## 55 R10-D4-TP-QUANTITY-SUM

Exact quantity grid1e-28 with total1+1e-28 under ROUND_DOWN. Mutant rounded Decimal sum admits overclosing approval; direct DIDNOTRAISE for close-more-than-entry. Positive pipeline is separately covered, not pretended selected here.

Cases 1, failures 1; baseline `60fc67ec8823a548b4db` GREEN. Disposition: CONFIRMED_PRIMARY_BEHAVIORAL_KILL.

Selectors: `tests/unit/risk/test_r10_numeric_context.py::test_exact_approved_tp_quantities_cannot_overclose_by_one_tiny_grid_step`.

- `tests.unit.risk.test_r10_numeric_context::test_exact_approved_tp_quantities_cannot_overclose_by_one_tiny_grid_step`: Failed: DID NOT RAISE ValidationError. tests/unit/risk/test_r10_numeric_context.py:167: in test_exact_approved_tp_quantities_cannot_overclose_by_one_tiny_grid_step

## 56 R10-D4-INVERSE-ABS

All4 fixed numeric positive cases pass original construction/approval before hostile context. Under precision6/Rounded/Inexact traps, context-sensitive abs in sizing returns public CALC_FAILURE and no approval. This is the specified exact-arithmetic POSITIVE-fidelity regression at125, not a raw-admission mutant hidden by late refusal. Inverse perpetual/delivery are discriminating required cases; high-price/tiny-grid positives also fail. No unexpected Decimal exception is relabeled an assertion.

Cases 4, failures 4; baseline `a1003f48235600a98b9b` GREEN. Disposition: CONFIRMED_PRIMARY_BEHAVIORAL_KILL.

Selectors: `tests/unit/risk/test_r10_numeric_context.py::test_full_stored_construction_and_approval_ignore_hostile_decimal_context`.

- `tests.unit.risk.test_r10_numeric_context::test_full_stored_construction_and_approval_ignore_hostile_decimal_context[inverse_perpetual]`: AssertionError: assert None is not None. tests/unit/risk/test_r10_numeric_context.py:125: in test_full_stored_construction_and_approval_ignore_hostile_decimal_context
- `tests.unit.risk.test_r10_numeric_context::test_full_stored_construction_and_approval_ignore_hostile_decimal_context[inverse_delivery]`: AssertionError: assert None is not None. tests/unit/risk/test_r10_numeric_context.py:125: in test_full_stored_construction_and_approval_ignore_hostile_decimal_context
- `tests.unit.risk.test_r10_numeric_context::test_full_stored_construction_and_approval_ignore_hostile_decimal_context[high_price_multi_tp]`: AssertionError: assert None is not None. tests/unit/risk/test_r10_numeric_context.py:125: in test_full_stored_construction_and_approval_ignore_hostile_decimal_context
- `tests.unit.risk.test_r10_numeric_context::test_full_stored_construction_and_approval_ignore_hostile_decimal_context[tiny_grid_multi_tp]`: AssertionError: assert None is not None. tests/unit/risk/test_r10_numeric_context.py:125: in test_full_stored_construction_and_approval_ignore_hostile_decimal_context

## 57 R10-D2-CLUSTER-MEMBERS

Genuine two-account approval and identical input/policy/derived hashes precede semantic cluster-member reversal. Only cluster_members/combined incorrectly return STATS_UNAVAILABLE at approved_case line54; intended valid-permutation approval regresses, no malformed/missing input or unrelated CALC_FAILURE.

Cases 13, failures 2; baseline `060c322c2b41ef84d013` GREEN. Disposition: CONFIRMED_PRIMARY_BEHAVIORAL_KILL.

Selectors: `tests/unit/risk/test_r10_gate_contracts.py::test_approved_two_account_permutations_preserve_complete_audit_and_prior`.

- `tests.unit.risk.test_r10_gate_contracts::test_approved_two_account_permutations_preserve_complete_audit_and_prior[cluster_members]`: AssertionError: (<RiskCode.STATS_UNAVAILABLE: 'RISK.STATS_UNAVAILABLE'>,). tests/unit/risk/test_r10_gate_contracts.py:447: in test_approved_two_account_permutations_preserve_complete_audit_and_prior; tests/unit/risk/gate_support.py:54: in approved_case
- `tests.unit.risk.test_r10_gate_contracts::test_approved_two_account_permutations_preserve_complete_audit_and_prior[combined]`: AssertionError: (<RiskCode.STATS_UNAVAILABLE: 'RISK.STATS_UNAVAILABLE'>,). tests/unit/risk/test_r10_gate_contracts.py:447: in test_approved_two_account_permutations_preserve_complete_audit_and_prior; tests/unit/risk/gate_support.py:54: in approved_case

Current test_verify_gates changed under root ownership after freeze; review deliberately uses matching12337caf bytes and recorded XML line numbers. Two constructor negative selectors have their complete positive numeric pipeline separately in the gate, not falsely claimed selected here. D4-copy_abs CALC_FAILURE is the deliberately broken positive arithmetic-fidelity path, not a raw-gate failure disguised by late validation. Cluster-member STATS_UNAVAILABLE is an invalid regression for the same-hash valid permutation. BRAKE-TIE is public retained Decimal spelling order only; financial quantity/hash invariance is not claimed changed.

R10 final acceptance remains parent-owned and blocked by whole-run survivors until resolved.
