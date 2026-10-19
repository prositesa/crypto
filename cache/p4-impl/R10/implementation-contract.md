# R10 incomplete implementation contract at user-requested pause, 2026-10-19

Use SAME original main, existing chunk-B claim/shared Claude memory. No active jobs.
R10 has NO acceptance: first verifier run 58failed/1passed; last root fixture edit untested.
Read HANDOFF Now/pause-checkpoint.json first; accepted R8/R9 receipts are reused.

* GatePolicy has eight explicit required fields: instrument_max_age_ns,
  depth_snapshot_max_age_ns, operating_max_age_ns, fee_max_age_ns, bracket_max_age_ns,
  schedule_max_age_ns, integrity_enabled, integrity_max_age_ns. Unknown ages close
  applicable gates. Test policy values are synthetic, not invented production settings.
* EvaluationPolicy.gate_policy and guard_origin are optional only for compatibility;
  missing on risk increase fails closed. Both bind policy_hash. gate_codes is additional
  closure only. evaluate_gates(intent,inputs,limits,state,policy)->GateReport.
* GuardOrigin uses book/source/virtual_account_hash/canary_source/canary_other_venues.
  LIVE source SBOX_CLIENT, no virtual hash, canary SBOX_LAST; virtual source
  VIRTUAL_ACCOUNT, complete canonical PaperAccount projection hash including book.
  Producer provenance is not cryptographic attestation; never compare different
  account-schema hashes or fabricate an origin. Actual runtime producer wiring is R11 debt.
* risk_ceilings.paper_guard_snapshot(virtual_account,ceilings,steps,canary,
  *,canary_source,canary_other_venues)->tuple[GuardFacts,GuardOrigin] implemented.
  Existing paper_guard_facts unchanged. Own virtual venues/pools/positions/pending
  entries normalized before both facts and hash. LIVE wire identity stays untouched.
* RiskInputs.canonical_snapshot normalizes semantic keyed collections before both
  calculations and hashing, revalidates forged duplicate rows. No generic sorting of
  chronological bars/tiers/sessions/plans. Reductions bypass entry-only normalization.
* Raw gates BEFORE prior reuse/fresh sizing. Verifier independently recomputes checks;
  approved report must exist/open, never trust report alone. Early REDUCE/CLOSE/tighter
  protection/cancel bypass remain. Rejected malformed snapshots use bounded fault identity
  hash only, no executable approval or claim to full raw snapshot hash.
* Quality age uses method.verdict_max_age_ms (3s test), not approval TTL. Age equality
  passes; depth5s inclusive, incomplete conservative book is valid. Candidate and held
  keys need quality and coin mapping; activation is LIVE-only. Missing mappings UNKNOWN.
* Delivery remaining<=cutoff closes; sessions[start,end), preclose equality closes,
  known continuous open horizon required. Delivery no funding is healthy; perpetual
  missing funding closes. Own virtual persisted latches/rest/fast path enforced.
* Withdrawal ON fails closed: no current valid exception generation producer exists.
  Don't derive generation from repeated permission read timestamps. Global P5 True
  and session horizon still need alignment in verifier at pause.

Ownership at stop (all stopped, no concurrent editing): root inputs/verdict/ceilings,
engine_support/family_support/docs/memory. Entry helper risk_evaluate only; verifier helper
risk_verify/test_verify_gates/test_verify_independence; quality helper gate_support,
test_engine_gate_properties (third property file), test_engine_gates/test_engine_family_gates.
retimed_entry_case and replay integration are NOT implemented. Rebuild all synthetic
fixtures' raw times and virtual producer at chosen replay UTC; keep actual Phase3
judgment times, no lookahead. Source fixture positives must be repaired before testing
negative gates. No R10 Docker/mutation run yet. No router deploy until home notice.
