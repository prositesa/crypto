
E1 VERIFICATION-PLAN CLARIFICATION (proposed 2026-10-25; NOT ADOPTED until ROOT
records its disposition and the independent requirement/oracle review).

The preceding original line stays verbatim as historical provenance. M5-14,
M5-15, M5-21 and M5-87 remain UNRECOVERED/UNKNOWN after retained-plan and bounded
original-path/workflow history recovery. NEW rows below are not their recovered
definitions, aliases, equivalents or prior kills. Receipts b3ba2443/75efd810 stay.

For this E1 source-fault campaign retain the four defined original faults and require
at least eight DISTINCT complete producer faults:

| Required fault ID | Contract violation | Existing designated rejecting oracle |
|---|---|---|
| M5-13 | Partly written bytes are wrongly declared definitely unsent. | tests/unit/execution/test_write_outcome.py::test_transport_fault_is_not_a_read_retry |
| M5-88 | NOT_SENT is inserted before an existing member rather than appended. | tests/unit/exchange_core/test_outcomes.py::test_the_seven_classes_of_the_table_in_order |
| M5-89 | The write response path delegates to the actual read entry point. | tests/unit/execution/test_write_outcome.py::test_write_mapping_is_immutable_and_never_calls_read_classifier |
| E1-KNOWN-RANDOM-CID | Fresh OS entropy replaces a canonical suffix; sole prescribed random-code fault, never production code. | tests/unit/execution/test_ids.py::test_literal_golden_vectors_match_the_independent_codec_and_wire_form |
| NEW E1-CF-01-BOOK-HASH-DOMAIN | Visible book letters conceal a collapsed LIVE-only CID digest domain. | tests/unit/execution/test_oms_properties.py::test_cross_book_client_ids_have_distinct_full_ids_and_digest_suffixes |
| NEW E1-CF-02-SCOPE-ACCOUNT-SEGMENT | After-validator admits a typed scope attached to another venue account. | tests/unit/execution/test_venue_models.py::test_scope_never_coerces_or_mixes_an_account_with_another_segment |
| NEW E1-CF-03-STRICT-DECIMAL-QUANTITY | One quantity field overrides strict Decimal handling; no global schema/default changes. | tests/unit/execution/test_venue_models.py::test_order_money_never_coerces_a_number_or_accepts_nonfinite_quantity |
| NEW E1-CF-04-UNTRUSTED-SNAPSHOT | Untrusted rejection/unknown results can carry native facts. | tests/unit/execution/test_venue_models.py::test_only_an_accepted_result_can_carry_native_facts |


Exact scopes, before/after fragments, source/candidate/test/function hashes and
normative references are in the adopted catalogue, initially proposed at
.cache/continuation-20261024/phase5-continuation/E1-remaining-obligations/contract-based-clarification/catalogue-proposed8.json.
After explicit adoption the four NEW IDs replace the four undocumented E1 verification
slots only; historical traceability loss remains. For the E1 part of H5 cite these NEW
adopted IDs/results explicitly, never unknown old IDs as recovered/equivalent/killed.
Other H5 requirements/rows are unchanged. This clarification alone completes neither
H5, E1, Phase5 nor any runtime integration.

Each fault needs valid GREEN baseline, complete actual source mutation, named call
AssertionError or exact pytest.fail.Exception/DID NOT RAISE from the existing oracle,
byte/full-inventory restoration and fresh GREEN restored recheck with identical actual
runtime/profile/collection settings. Syntax, import, collection, setup, type-check,
timeout, unexpected runtime and infrastructure errors get ZERO kill credit. No arbitrary
semantic-exception whitelist, custom Hypothesis settings, replacement generated goldens,
budget/clock/risk-limit/oracle/grant changes or whole gate per fault. Keep actual errors
and survivors, without retrying unfavorable results away.

Count is not reduced: four defined original faults plus four explicit NEW contract
faults, at least eight distinct complete payloads with actual native causality.
All C-01/5.6/E1/AMEND4/5 product requirements, unchanged read-classifier tests, official
E1 source gate after accepted E0 and later phase gates stay binding. Retained cross-book
100-valid property, old OP4x2 actual10k, IDs94, writes426, models148, UserEvent133,
scope56/scanner1 and VenueEvents2 retain exact source/setting qualifications; no new
execution/pass/kill credit is created by this proposal.
