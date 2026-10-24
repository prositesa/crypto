"""Close the saved raw audit using bounded manual23 cause notes; no runtime work."""
import hashlib
import json
from collections import Counter
from pathlib import Path

pack = Path(__file__).resolve().parent
path = pack / "handoff-runtime-review.json"
raw = path.read_bytes()
assert hashlib.sha256(raw).hexdigest() == "6e1bb3b9adf8b5926e63e5ac26b2f3adff114dd69a34cd92b47f2b342577f5ae"
review = json.loads(raw)
assert review["reused_frozen_review"]["children"] == 147
assert review["reused_frozen_review"]["new_children_audited_here"] == 23
notes = {
    "G2-M12": "Ignoring explicit caller terms changes native PolicyTerms equality and max_price_age4s versus independent expected7s. Both designated assertions fail; no constructor/import error.",
    "G2-M13": "Milliseconds left unscaled become4000ns rather than4000000000ns. Exact native UnkeyedTerms and changed-key dictionary assertions independently fail for mark/rest units.",
    "G2-M14": "The original exact-Settings negative expects TypeError matching 'exact Settings'. The mutant proceeds into settings.values access and raises a different TypeError. pytest's original match oracle raises a genuine call-phase AssertionError. This proves exact error-contract drift, not an import/fixture error or successful unsafe read.",
    "AMD3-M3": "Six native golden equality-boundary cases return safe REJECTED/CALC_FAILURE rather than required REJECTED/NO_BRAIN_AUTHORITY. Current independent verifier protects approval; exact original result-contract assertion supplies the kill, not an unsafe-approval claim.",
    "AMD3-M4": "Dropping evaluation authority margin changes exact NO_BRAIN_AUTHORITY to CALC_FAILURE in property and six deadline golden cases. Named result assertions fail; no claim independent verifier was bypassed.",
    "AMD3-M5": "Malformed registered authority text bypasses the syntax gate, but verifier yields CALC_FAILURE. The original property exact reason tuple fails; safety and later manual-control execution are not inferred from this earlier failure.",
    "AMD3-M6": "Looking up any registry value changes original unregistered/near-spelling refusal cases to CALC_FAILURE. Five actual designated assertions fail on the exact result contract; no unrelated collection error.",
    "AMD3-M7": "Ignoring registry kind changes the original property and literal registered-kind golden refusal to CALC_FAILURE instead of NO_BRAIN_AUTHORITY. Both native call assertions fail.",
    "AMD3-M8": "Ignoring registered deadline equality changes three designated property/golden refusal assertions to CALC_FAILURE. This actual proof is equality/result-contract drift; it does not assert that an expired order was approved.",
    "AMD3-M9": "Ignoring registered venue exclusions changes native property and venue-excluded golden reason assertions to CALC_FAILURE instead of NO_BRAIN_AUTHORITY. Independent safe refusal remains explicit.",
    "AMD3-M10": "Removing registered symbol-scope equality causes five named property/golden exact reason failures. The independently sealed registry/intent fixtures are unchanged; no unsafe approval is claimed.",
    "AMD3-M11": "Removing registered family equality causes three named property/golden reason failures. Native verifier returns safe CALC_FAILURE, which violates the required NO_BRAIN_AUTHORITY result contract.",
    "AMD3-M12": "Removing excluded-symbol equality causes three native property/golden exact reason failures. This is a required refusal-code proof, without claiming later positive controls ran after the first assertion.",
    "AMD3-M13": "Removing side-set equality causes three actual native exact reason assertions to fail on CALC_FAILURE versus NO_BRAIN_AUTHORITY. The existing verifier safety is preserved in the conclusion.",
    "AMD3-M14": "Dropping actual symbol/family/side coverage causes six designated property/golden reason failures. These differ from registry-equality mutations; all original fixtures/selectors and payload hashes were retained.",
    "AMD3-M15": "Skipping authority entry gate changes the original lab-assumed property refusal to CALC_FAILURE. The exact reason assertion is a real kill even though independent verification still refuses; this planned-global duplicate gets no automatic extra fault credit.",
    "AMD3-M16": "Judging exempt MANUAL controls as authority-bound entries returns REJECTED/NO_BRAIN_AUTHORITY. The actual original positive MANUAL approval assertion fails; this is availability/exemption failure.",
    "AMD3-INV1": "Sending AI reduction down entry processing changes native effect from RISK_REDUCING to RISK_INCREASING and refuses intentionally irrelevant poisoned entry data. The first original effect assertion fails; no malformed reduction target or constructor error is involved.",
    "AMD3-INV2": "Requiring authority syntax for a valid AI reduction returns REJECTED/REDUCE_ONLY_REQUIRED instead of APPROVED. The actual original positive reduction decision assertion fails; subsequent empty-code checks are not claimed executed.",
    "AMD3-RV3b": "Allowing strict-subset registered symbol scope changes the property and exact registered-symbols golden reason to CALC_FAILURE. The source payload is distinct from omission of the entire equality check; no unsafe approval claim.",
    "AMD3-RV4b": "Allowing strict-subset registered family scope changes two native property/golden reason assertions to CALC_FAILURE. Independent safe refusal is explicit; literal equality contract supplies the kill.",
    "AMD3-RV5b": "Allowing strict-subset side scope changes two actual property/golden exact reason assertions to CALC_FAILURE. This does not donate extra coverage from the parent/property case to a different alias.",
    "AMD3-RV10b": "Allowing strict-subset exclusion scope changes two native property/golden exact refusal-code assertions. This is exact NO_BRAIN_AUTHORITY contract drift, with verifier retaining CALC_FAILURE refusal.",
}
new_rows = review["rows"][147:]
assert {row["id"].removeprefix("H4-R11-") for row in new_rows} == set(notes)
for row in new_rows:
    assert row["status"] == "KILLED_CANDIDATE" and row["strict_primary_call_valid"]
    row["independent_remaining23_manual_cause"] = notes[row["id"].removeprefix("H4-R11-")]
assert review["strict_call_candidates"] == 169
assert len(review["semantic_exception_holds"]) == 1
assert all(alias["witness_status"] == "DIRECT_NAMED_FAILURE_PROVEN" for alias in review["original_alias_specific_evidence"])
assert review["completed_child_rows_audited"] == 170 and not review["pending_rows"]
assert review["terminal_proof"]["all1257_source_private_restored"]
review["status"] = "CLOSED_INDEPENDENT_V5_170_RUNTIME_REVIEW_169_STRICT_1_SEMANTIC_HOLD"
review["issues"] = []
review["raw_intermediate_audit_sha256"] = hashlib.sha256(raw).hexdigest()
review["independently_recommended_strict_trials"] = 169
review["native_call_exception_types"] = dict(Counter(f["exception_type"] for row in review["rows"] for f in row["all_failures"]))
review["manual_causal_closeout"] = {"prior147": "Exact frozen incremental raw review reused with unchanged raw byte pins, no re-audit/rerun", "remaining23": "Reviewed exact frozen source-oracle expectations against actual named call failures and first-failing assertions;23 explicit notes above", "original_aliases": "Seven merged payload groups contain17 original row names. Every original alias has an actual designated child call failure; never inferred solely from parent trial status. Alias extra distinct credit remains zero.", "global_planned_overlap": "Four current rows share globally planned fault bytes with other packs. Raw old R9 witness was executed; other three referenced original runs had no mutant row. Never call all four previously accepted; root must reconcile actual global unique acceptance when those pending originals run.", "semantic": "STORE-INLOCK-CAS remains raw INFRA and zero strict credit. Exact valid-baseline call raises native AuditTapRefused due lost race; independent tap blocks publication. Root may separately review its precise semantic contract without inventing overwrite or rewriting tests.", "host_exit": "Native host/container exit0 and full restore/completed true; outer launcher exit3 truthfully flags one strict classifier semantic hold. Not setup/import infrastructure failure."}
review["H4_credit"] = "169 strict trial recommendations only; root must deduplicate global payload acceptance. One semantic exception retains zero strict credit. No whole H4/Phase4 acceptance."
review["phase_acceptance"] = False
review["finalizer_sha256"] = hashlib.sha256(Path(__file__).read_bytes()).hexdigest()
path.write_bytes((json.dumps(review, indent=2, sort_keys=True) + "\n").encode("utf-8"))
print(json.dumps({"status": review["status"], "sha256": hashlib.sha256(path.read_bytes()).hexdigest(), "strict": 169, "semantic_holds": 1, "new23": len(new_rows), "prior147_reused": True, "alias_names": len(review["original_alias_specific_evidence"])}))
