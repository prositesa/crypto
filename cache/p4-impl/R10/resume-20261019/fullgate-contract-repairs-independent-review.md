# First fullgate contract repairs: independent review

No blocker found in the four root-owned changes relative to HEAD908bb728. This was read-only review plus standard-library AST/hash/XML inspection: no imports of product modules, test rerun, Docker/router call, source edit, grant or mutation execution.

The complete AST of each current file equals the previous AST after exactly its declared transformation: remove the two empty tuple defaults; explicitly supply those same tuples in input_fields; rename the one pure permission predicate and its one call; add UTF-8 to the D3 subprocess decoding. No unrelated executable AST change was found.

- RiskInputs.venue_activations and coin_mappings are now required typed projections. An omitted projection is rejected instead of silently supplied. An explicitly empty tuple still means UNKNOWN: activation_of/coin_mapping return None when no matching row exists; no ACTIVE, MATCHED, guard or source fact is invented. All keyed serialization, uniqueness, book validation, accessors and canonical_snapshot logic are unchanged. There is no new scalar default or permissive fallback.
- input_support supplies only the two empty tuples. It does not manufacture positive projection rows. For well-formed R10 snapshots whose projections are present, the typed fields and complete canonical dump contents are unchanged. The input model hashes the complete fields rather than exclude_unset metadata, so this fixture explicitness does not alter the old valid record bodies/seals. Inputs that previously omitted those new projections are intentionally no longer admitted; that is narrowing, not a blanket legacy compatibility claim.
- _GateRun.withdrawal became permission_states. The body, call position under LIVE guard admission, own permission OFF requirement, global ON veto and unknown-generation note remain identical. It is still a pure permission-state predicate with no exchange/money movement or write. No architecture grant, scope exception, source skipping or weaker check was added.
- The D3 subprocess now explicitly decodes UTF-8. The actual child remains unisolated, retains seeds0/1/4242 and its environment, -B, timeout, return-code check, actual module-path proof and complete fingerprint comparison. No child case, assertion, deterministic comparison or failure handling was removed.

Read saved fullgate-contract-repairs-first.json/XML: pinned existing image sha256:b04f04597a1f5fc35beac8ef4b61a2d8080135fdaf3740d476cf50b22d3c70ba, network none/pull never,256 tests PASS36.579s, zero skips/errors/failures,667 before/after hashes identical. All four current hashes match that receipt. Its cases include the two architecture laws, required-input coverage,53 contracts, standalone full context replay and the literal full record golden. The literal record-golden controls passed; no new claim beyond that stored focused run is made.

Current reviewed hashes:
- `src/trader_domain/risk_inputs.py`: `e562925ce7081c93c7a9415ebd698e96c3e2a9aa9195fb1db30fc185e2333857`
- `tests/unit/risk/input_support.py`: `75a9f859ae62d2bc36c042dc88927995a718c2730fa61eb9dcf21a9f46842aea`
- `src/trader_domain/risk_evaluate.py`: `147c1a539c2f4165104c25d96ac6e6bcce0f6e4b5f3a18daf89b2054ec827152`
- `tests/unit/risk/test_r10_gate_contracts.py`: `4214d1bdbd93ff22449aac9b5ef30fd8b82b9e09cef8063e00e2d33607310563`

The first whole-gate RED is retained. Other old-fixture repairs, current final whole-gate acceptance and actual mutation execution remain separate outstanding work. This review does not convert the focused256 into whole R10 GREEN. Catalogue v5 is historical after these source changes; v6 must bind final source/test pins and renamed scopes after the remaining fixtures freeze.
