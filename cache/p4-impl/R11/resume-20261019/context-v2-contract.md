# Concrete DecisionContextV2 contract

2026-10-19, `/root/venues_review`, same R11 claim. **READ-ONLY IMPLEMENTATION CONTRACT; no coding authorization, execution or acceptance.** Baseline main is `cd8abee6a73d6bf667efe3bdf404350a05961188`. The separate citation-envelope author has frozen candidates `risk_records.py` 2eb44a64 and `risk_verdict.py` 16f377f4; root acceptance/checkpoint is still a prerequisite. This audit changes only this Markdown and its JSON companion. Exact source and unchanged-v1 AST pins are in the JSON. No product/test edits, tests, benchmarks, producer reads, router/network calls, installs, sync or commits.

## Additive schema and API

Add `DecisionContextV2` and new private v2 models **inside existing risk_replay.py**. Keep existing `CONTEXT_VERSION=1`, `_Payload`, `DecisionContext` and their capture/from_bytes/replay AST and behavior unchanged. Reuse unchanged `_Stored`, `_Method`, `_BookTerms`, `_Gates`, `_Policy`, `_Derived` and their exact restoration/validation by composition; do not widen the v1 version constraint or add an implicit upgrade/dispatch to v1. A separate v2 version field uses StrictInt exactly2; booleans/floats and unknown/missing keys fail. All new fields below are explicit required fields, even when their value may be None.

| v2 payload field | Exact proposed type/meaning |
|---|---|
| `version` | StrictInt exactly2. |
| `intent, inputs, limits, pre_state, derived, policy` | Existing typed `TradeIntent`, canonical-snapshot `RiskInputs`, `RiskLimitSet`, exact original `RiskState`, unchanged `_Derived` and `_Policy`. No latest-state lookup, prior answer, bar history, inferred value or serialized EWMA float. |
| `original_ceiling_wire, original_guard_wire` | Required, independently nullable StrictStr canonical ASCII wire strings. Separate from `policy.ceiling_wire/guard_wire`, even when equal. Validate with existing guard_wire.decode(CeilingView/GuardFacts) and exact encode/decode equality. |
| `record_prev_hash, record_at_utc_ns` | Existing strict Sha256Hex and nonnegative strict integer. Actual planned final check-record coordinates, including any preceding transition records. |
| `expected_answer` | Proposed full typed GateAnswer, canonical bytes preserved after strict revalidation. Needed for direct comparison of every verdict and approval byte without assuming an external answer store already exists. |
| `expected_answer_sha256` | `content_hash(plain_object(expected_answer))`; covers both complete verdict and full sealed entry/protection payload, including provenance. |
| `expected_payload_kind` | Explicit Literal NONE / ENTRY / PROTECTION; derived from the actual mutually exclusive GateAnswer payloads, not inferred from decision text. |
| `expected_payload_sha256` | Existing sealed `approval_hash` for ENTRY/PROTECTION, after `.verify()` and recomputation; None exactly for NONE. It excludes only the payload's own seal according to its existing computed_hash method. The full answer hash also covers the seal itself. |
| `release_sha256` | Required explicit Sha256Hex opaque content-addressed release identity supplied by composition. No default, fake zero, Git lookup, build-descriptor model or new engine-version alias. |

Root adopted storing the full typed `expected_answer` plus complete-answer hash and explicit existing payload kind/hash. This supplies the exact complete-answer byte source while the final record is externally anchored. No final check-record hash or record object is stored inside the context.

Proposed methods, all new and pure:

1. `DecisionContextV2.capture(intent, inputs, limits, pre_state, derived, policy, *, original_ceiling, original_guard, expected_answer, release_sha256, record_prev_hash, record_at_utc_ns)` validates/captures supplied typed originals and the actual answer. It does not collect, derive statistics, allocate IDs or query an environment. It must not claim that merely capturing an unexecuted caller-supplied answer proves that it was economically evaluated; validated replay/publication below is mandatory.
2. `to_bytes()` revalidates through plain typed data, then uses the existing canonical encoder. `from_bytes(data, *, expected_context_hash)` requires strict JSON, exact version/schema, nested revalidation, content hash and exact canonical-byte equality. As with v1, the independently retained expected hash is mandatory.
3. `replay(*, expected_release_sha256, expected_record_bytes)` works only on stored/revalidated originals. The caller must have obtained the expected context hash and final record bytes from an independently anchored association. A distinct `ReplayedDecisionV2` can return the checked full answer, cited record and context hash; it does not authorize dispatch or report durable commitment.

## Canonical malformed originals and independent references

The source boundary is the **canonical encoding of an accepted typed original**, preserving wire tuple order and every carried claim. It is not a reconstruction of uncaptured socket bytes. Never reorder GuardFacts tuples, clamp a sequence, rewrite a ceiling claim, renew as_of time or replace policy wire from original supplier wire. Both supplied original wires remain independently nullable.

Current `CeilingView.sha256` and `GuardFacts.ceiling_set_sha256` are wire strings; `facts_seq` is a wire int (`guard_wire.py:378,537`). They can be canonical/typed yet semantically malformed. V2 may retain these exact canonical wires for an actual refusal. Individually derive record references as follows:

- Ceiling set reference: original CeilingView.sha256 only if it satisfies existing Sha256Hex; otherwise None. Never borrow the guard's claimed ceiling ID.
- Guard wire reference: SHA-256 of the exact original canonical GuardFacts wire whenever it exists, including a wire carrying a negative sequence.
- Sequence reference: original facts_seq only if it is a nonnegative strict int; otherwise None. Preserve actual zero.
- Context reference: this v2 context hash. New envelope fields are independently optional; the strict v2 record must contain exactly the references derived from its own stored originals, not arbitrary omissions/substitutions.

A bad carried set ID or sequence stays in the original wire even when its typed reference field is absent. Do not reject a refused context merely because a raw citation claim disagrees with policy or is not representable as Sha256Hex/nonnegative sequence. A noncanonical wire, structural type error, duplicate key or invalid nested typed dependency is outside this full typed-v2 scope; retain it through the separately defined collection/fault path, not a fabricated valid context. Minimal reductions/early faults do not require v2 and never acquire entry dependencies merely to fill its fields.

## Exact replay and acyclic evidence

1. Deserialize and verify against the externally retained expected context hash. Require the independently supplied expected_release_sha256 to equal stored release_sha256 before evaluation. Do not default it to the stored value. A mismatch is an explicit wrong-release reference; this equality does not prove actual executing artifacts, and never loads code selected by a context value.
2. Restore the six original dependencies using unchanged serializers. Call `evaluate_stored(intent, inputs, limits, pre_state, derived.restore(), policy.restore())` with **the original stored policy**, no prior, and no supplier-policy normalization.
3. Revalidate the resulting GateAnswer, compare its **complete canonical bytes** with stored `expected_answer`, recompute `expected_answer_sha256`, and compare payload kind/hash. A caller-created rejection or fabricated dry result is not legitimized by resealing its context: it must equal actual stored-input evaluation.
4. For an executable result, perform the additional original-source/policy/provenance and independent-verifier checks below. Refusal/dry/reducing results carry no executable payload; do not stamp one into existence to reuse verifier code.
5. Construct the final record with the actual helper candidate's four explicit keyword citations: computed original ceiling/guard/sequence references plus this context hash, and the stored intent/verdict/audit coordinates. Do not infer citations from verdict hashes or ApprovalProvenance. The helper/envelope validates syntax and sealing, not source completeness.
6. Read externally associated `expected_record_bytes` through RiskCheckRecord.from_json, verify its chain record seal, require its exact canonical bytes (no whitespace/null normalization on this v2 path), and compare **every resulting final record byte**, including all optional refs, intent, verdict, book, ID, previous hash, timestamp and record hash. Its decision_context_sha256 must equal external/stored H2. Matching self-hashes without the independent association are insufficient.

Hash order: six dependencies + source wires + expected answer/kind/hash + explicit release_sha256 + exact audit coordinates → **H2** → final cited record body containing H2 → **record H** → externally anchored atomic repository association. Neither expected_answer nor approval contains H2/record H, so no cycle is introduced. An outer future atomic repository must retain the independently expected H2 and exact cited record; the context's own hash cannot stand in for that anchor. An uncommitted context/record pair never grants executable success.

## Executable binding and actual verifier invocation

Executable means the existing GateAnswer condition: non-rejected RISK_INCREASING and verdict.dry_run=False (`risk_ports.py:319`). Additionally require original policy.dry_run=False. Both original supplier snapshots and required provenance must exist and all citation fields be representable. Original supplier ceiling/guard canonical bytes must equal the policy's respective wire bytes. This byte equality preserves actual source identity; equality of only two carried labels is insufficient.

Require the following existing semantic identities for either entry or widening protection:

- original C.sha256 = policy C.sha256 = original G.ceiling_set_sha256 = policy G.ceiling_set_sha256 = ApprovalProvenance.ceiling_set_sha256 = record ceiling reference;
- SHA-256(original G wire) = SHA-256(policy G wire) = ApprovalProvenance.guard_snapshot_sha256 = record guard_facts_sha256;
- original G.facts_seq = policy G.facts_seq = ApprovalProvenance.guard_facts_seq = record facts_seq;
- existing verifier checks bind GuardLeverageBound key/freshness/m_eff, provenance.bracket_sha256, selected original bracket table hash, original mark_event_ms, intent origin/reference symbol/authority/declared stop, worst price, book-selected GuardOrigin and virtual-account source identity. Keep the independent arithmetic/source gates independent; context validation is not their replacement (`risk_verify.py:310,1606–1650`).

Entry invocation is exactly:

`verify_approval(intent, inputs, limits, pre_state, derived, original_policy, answer)`

For an executable widening-protection result, use exactly the evaluator's existing internal verification policy:

`verify_approval(intent, inputs, limits, pre_state, derived, replace(original_policy, dry_run=False, reservation_id=None), answer)`

Protection carries only ApprovedProtectionIntent, whole held quantity/settings, no entry reservation; existing independent `_ProtectionCheck` verifies it (`risk_verify.py:1902`). Clear no other field. An executable expected answer with original policy.dry_run=True is inconsistent and must not be rescued by this normalization.

Actual approved dry entries build their internal verdict using dry_run=False, then return public dry_run=True and no payload (`risk_evaluate.py:2653,2757`). Protection internally also clears reservation_id (`:2767,2865`). Thus original captured policy_hash need not equal the public dry/protection verdict policy_hash. Re-evaluate originals and compare exact actual answer; do not rewrite original policy, recompute a replacement verdict hash, or fabricate the hidden internal approval. The evaluator already verifies its internal dry candidate. Public dry/rejected/reducing answers are not executable inputs to verify_approval (`risk_verify.py:2087`); a False result there is expected. Rejections retain the actual original mismatched wire, reason codes and any fallback engine_version/policy-hash absence. No new economic code is introduced by this contract.

## Root-adopted minimal release handoff and real missing producer

Require `release_sha256: Sha256Hex` in the v2 payload and as an explicit capture input. Replay separately requires `expected_release_sha256: Sha256Hex` from composition/the independently anchored association, and checks equality before evaluation. There is no default/fake zero, automatic source/Git/image lookup, new BuildIdentity framework, alias for policy.engine_version, arbitrary code path, dynamic import or auto-download. Preserve existing policy.engine_version and actual verdict output exactly. A hash supplied by the same unverified context is not an independent expected release.

No actual P4 rule forbids this minimal opaque pure-component handoff. The existing specification requires explicit replayable inputs/engine version and audit-before-effect; it does not supply an implemented authenticated release-manifest producer. Hash equality binds the chosen release reference but **does not authenticate, discover or measure artifacts, prove that the executing code matches it, or authorize selecting/importing code**. Composition must arrange the correct retained execution environment; the pure component cannot claim that this already exists.

Evidence of the remaining boundary is concrete: `engine_version` is a string in EvaluationPolicy/RiskVerdict; `ReleaseSection.current` is only a syntactically valid release-directory pointer (`bootstrap.py:209`); pyproject's distribution version is the placeholder0.0.0.dev0 (`pyproject.toml:25`). Existing lock evidence binds wheel hashes, architecture and Python/base-image targets (`deps/lock-manifest.json:1`, `deps/README.md:9`), while the gate separately records actual image/locks/Python/machine (`linux_gate.py:1410,1760`). Neither current HEAD, a mutable tag, a base-image target nor the existing label alone is an adequate immutable measured release identity.

A **future producer example only**, not a new v2 model or live API, is a canonical manifest containing complete executable-source path/hash coverage, actual runtime artifact/image digest, exact selected lock/lock-manifest bytes and measured interpreter/platform identity. Its content SHA could supply the required opaque reference. The producer must state whether the runtime installs requirements.lock or the supported per-process core.lock and retain that exact closure; it must not falsely cite a different lock or omit transitive source/schema/runtime dependencies. Source manifests cannot ignore dirty/pending code merely because a Git commit exists. Descriptor schema, measurement, source/bytecode proof, artifact retention and actual historical release loading remain **composition/P5 debt**, not acceptance claimed by this pure contract. Tests may inject explicit synthetic release hashes and prove comparison behavior without mislabeling them as measured builds.

## Proposed focused acceptance, not run

- Preserve every old v1 class/constant AST hash, v1 canonical bytes/replay and old omitted-citation record/golden seals. No version range or automatic dispatch fallback.
- Genuine entry, clipped entry, widening protection, dry entry/protection and actually rejected missing/mismatched snapshots replay from stored bytes; full typed reduction only with already available real dependencies, minimal reduction outside v2.
- Typed canonical negative sequence/bad ceiling ID survives in original wire, with independent valid partial citations; source-policy mismatch stays unchanged for a real refusal. Foreign raw snapshot/provenance/sequence/mark/bracket or a malformed/completeness-missing executable answer cannot publish.
- Wrong/missing expected external H2 or final record, resealed altered expected answer/kind/hash, changed audit coordinates/source wire/release hash, noncanonical bytes, nested model_copy forgery, unknown version/field and a record/cycle injected into context fail explicitly.
- Fresh subprocess receives only stored context bytes, externally anchored expected H2/record and independently supplied expected release hash; no fixture/case/guard/latest-state object injection. Bomb Stage A, bar/producer/host-time access; compare every answer/record byte and record actual test module origins without claiming a live measured-build producer. Avoid stale pyc and treating source-path equality as executed-code proof.
- Dry publication path has no IDs/reservations/audit/context/state writes. Minimal safety reduction bypasses entry context/identity acquisition; audit/context failure cannot hide it. Real durable crash/commit recovery and independent producer authentication stay outside pure-v2 acceptance.

No fundamental serialization/cycle blocker was found for this additive pure design. **Remaining integration obligations:** accepted citation-envelope checkpoint and exact v2 code/test ownership authorization; independently anchored association; real measured release producer/artifact retention and execution-environment verification by composition/P5. Full expected-answer retention and the minimal opaque release handoff are now root-adopted. R11 remains incomplete.
