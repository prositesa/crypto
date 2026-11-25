"""Freeze the minimal CACHE source proposal and its measured/source evidence."""
from __future__ import annotations

import hashlib
import json
import subprocess
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
PIN = "f808ca3d8984d5fab41b70da134597673d59ca99"


def sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def write(name: str, value: object) -> None:
    (HERE / name).write_text(json.dumps(value, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")


prior = ROOT / ".cache/risk-event-body-job-20261125/purity-and-input-proof.json"
pydantic = Path("C:/Users/NSDAA/CRYPTO/.venv/Lib/site-packages/pydantic/main.py")
model_paths = [
    "src/trader_domain/risk_intent.py", "src/trader_domain/risk_ports.py",
    "src/trader_domain/risk_inputs.py", "src/trader_domain/risk_limits.py",
    "src/trader_domain/venue_models.py", "src/trader_domain/financial_job_scope.py",
    "src/trader_domain/risk_verdict.py", "src/trader_domain/paper_financial.py",
    "src/trader_domain/risk_reservations.py",
]
unchanged = subprocess.check_output(
    ["git", "diff", "--name-only", "16306fc69b19a43222b1784994d81c602e12b785", PIN, "--", *model_paths], cwd=ROOT
).decode().strip()
assert not unchanged
proof = {
    "status": "CACHE_ONLY_NOT_QUALIFICATION_NO_RUNTIME",
    "source_pin": PIN,
    "actual_failure": {
        "x86_archive_prefix": "6e26201d", "native_archive_prefix": "3c10a1f3",
        "x86_first": "publish_checkpoint post-FULL _sync/_fingerprint physical deadline",
        "native_first": "initial checkpoint _protection_origin_at/_event/read_events physical deadline",
        "inference": "Callback scopes alone insufficient. No exclusive cost, event-query cost or speedup inferred. Load incomplete.",
    },
    "measured_basis": "Existing d62 finite ORIGIN profile: _native_setting_origin 3 calls/.342074223s inclusive; nested model15/.304311693s; from_body45/.236s. Historical profiler overhead NOT_ISOLATED. Not a current exclusive-cost measurement and NOT proof that15 keys are identical.",
    "same_field_type_source_proof": [
        "paper_order_records.begin_settings183 creates ONE _SystemStage with the setting_inputs result at213; it does not replace stage.inputs later. end_settings removes/revokes that stage only after captures/task work end. No assignment to stage.inputs exists in this module.",
        "reserve_async285 passes TX1 to _system_request. claim_sent_async422 passes TX2 after actor.record(record.key)==record. Both retrieve the same per-Task _SystemStage. _system_request982+ requires actor.record(record.key)==record, no order, and TX2 canonical TX1 body in lease.entries. record_setting_outcome337 also uses that stage and its recorded dispatch. O2 is an alternate branch, not claimed to coexist with a successful TX2.",
        "_system_origin1025 uses held=stage.inputs.held every phase; intent_json is _json(TradeIntent,held.intent), answer_json is _json(GateAnswer,held.answer), inputs_json is _json(RiskInputs,stage.inputs.inputs.inputs), limits_json is _json(RiskLimitSet,stage.inputs.inputs.limits). These retained inputs are not re-evaluated between phases. request_json is reconstructed from SAME record.scope/instrument/key and SAME approval.target_leverage with margin_type=None; its fixed SettingRequest codec is deterministic. Phase/evidence/outcome differ in the enclosing event, not these five fields.",
        "_json at paper_plans84 is canonical_bytes(loads_strict(TypeAdapter(model).dump_json(value,warnings='error'))).decode('ascii'); model identity does not enter the key. Different legitimate input texts naturally miss; equality is exact text by the existing helper, not a claimed observation of all15 calls.",
        "prepare_native_paper_system and _native_system_journal_value retain captured.origin_json in each durable PaperRiskEvent. _protection_origin_at347 obtains all PAPER_RISK rows seq<=current head, decodes every prior_event before dispatch-key filtering and has no break. Thus the successfully persisted TX1/TX2 phases of the required setting operation are both reconstructed during one default-head origin/checkpoint Writer callback. Their whole event bodies differ, so whole-PaperRiskEvent memoization alone cannot share the five nested field decodes. The callback's existing job frame now covers the whole scan.",
    ],
    "pure_decode": {
        "fixed_calls": "Only five lexical model(name,kind) calls remain, with fixed distinct field names and TradeIntent/GateAnswer/RiskInputs/RiskLimitSet/SettingRequest types. Namespace includes that field name; no caller-supplied kind, class registry, MRO/origin authentication or changed generic API.",
        "TradeIntent": "_Spec constraints, supplied sizing/protection/authority DATA, _shaped_for_its_action -> _identity_problems/_shape_problems/_order_problems use supplied fields and fixed action/shape definitions. Deterministic intent/hash serializers only; no authority lookup or clock sampling.",
        "GateAnswer": "_approval_of_this_verdict compares supplied RiskVerdict and ApprovedOrderIntent/ApprovedProtectionIntent fields; optional management.verify and RiskVerdict.model_validate are supplied-model/hash checks. No actual gate evaluate/recheck/Store lookup. Entry approval.verify below the cache remains executed separately every call.",
        "RiskInputs": "Strict _Input and child fact validators operate on supplied facts/uniqueness/cross-field consistency. NativePaperSource/V2 decode provided cut/policy/ledger JSON and retain validated DATA private attributes; native_paper_projection reconstructs calculations from that supplied source (including its recorded utc_ns), not live Writer/Root/Clock/Task. RiskInputs._native_paper_originals compares accounts/reservation_views with that projection. Serializers sort supplied rows only. A recorded timestamp is DATA, never an actual clock read.",
        "RiskLimitSet": "_Limits scalar/enum/tuple constraints, _one_entry_per_family and _no_contradiction -> limit_contradictions(self.to_values()) use supplied limit values and fixed definitions, not a live Settings registry/store read.",
        "SettingRequest": "_DispatchRequest/_ScopedInstrument closed scope/instrument/dispatch association and _one_setting XOR use supplied fields; no venue operation, dispatch claim or FULL permission.",
        "canonical": "_canonical_text preserves ascii encoding, strict JSON parse and exact canonical_bytes equality. TypeAdapter(kind).validate_json(raw,strict=True), plain_object(result), canonical equality and original error remain verbatim inside parse; generic T remains strict without Any/cast/ignore additions.",
        "prior_purity_proof_reused": {"path": str(prior), "sha256": sha(prior), "all_nine_relevant_model_helper_modules_unchanged_from_prior_reviewed_163": True},
    },
    "fresh_return_and_error_semantics": {
        "clone": "These are frozen Pydantic DATA models but their fields-set and nested/private DATA containers are mutable. Existing once_by_bytes_detached returns model_copy(deep=True) on EVERY scoped return including first. No update parameter or unchecked construction is introduced. Pydantic __deepcopy__ deep-copies __dict__, extra/private fields and copies __pydantic_fields_set__; no shared caller-writable pristine model is exposed.",
        "pydantic_source": {"path": str(pydantic), "sha256": sha(pydantic), "methods": ["BaseModel.model_copy", "BaseModel.__deepcopy__"]},
        "failure": "Original exact text type guard remains outside cache every call. New/different/malformed/non-ASCII/noncanonical/schema-invalid text executes original parser and raises original errors; failed builds store nothing. Copy failure/same-instance copy evicts and executes full parse via unchanged existing helper. No exception wrapping or error/result cache.",
        "unscoped": "No owned financial job -> unchanged helper immediately calls parse without copying. Exact same model type T is returned; no subclass/public cls API is changed because kinds are fixed lexical private callsites.",
    },
    "outside_cache_every_call": [
        "complete origin fields/phase/operation/risk_codec/order/dispatch_json checks and text type guard",
        "DispatchRecord.from_body, all parent request/record/scope/intent/input associations",
        "approval.verify and _native_setting_h5 on decoded supplied models",
        "wire decode/hash/origin/effect/params comparisons",
        "phase/evidence/outcome semantics and _native_setting_outcome",
        "actual SQL/history, parent/current/Owner/Task/Clock/read-budget/FULL/foreign-write/rollback checks at unchanged callers",
    ],
    "lifetime": "Only existing financial_job_scope detached exact-text entries. One owned synchronous Writer callback, separate entries per field name; finally clears; different text misses. No new cache/frame/replay authority, global/cross-job/thread/await sharing, currentness or DB caching.",
    "lesson_packet": "Measured call count alone does not prove repeated data. Trace durable phase producers to the same declared field/type and exact text inside one physical job, retain strict first/new-text validation, and deep-detach every return from a pristine pure-DATA memo while keeping all real parent/current/FULL checks outside. Savings and 5s/6s closure remain unmeasured.",
    "runtime_and_source_lease": "NONE: Root owns tracked source, whole frozen static, same independent review and changed diagnostics. No product/tests/source docs written; old worker/packets retained.",
}
write("caller-model-purity-proof.json", proof)
files = ["paper_risk.original.py", "paper_risk.candidate.py", "setting-model.patch", "setting-model.inverse.patch", "candidate-proof.json", "caller-model-purity-proof.json", "build_candidate.py", "freeze_packet.py", "static_prepare.py"]
files += [str(p.relative_to(HERE)).replace("\\", "/") for p in sorted((HERE / "static-cache-01").glob("*")) if p.is_file()]
files += [str(p.relative_to(HERE)).replace("\\", "/") for p in sorted((HERE / "static-cache-02").glob("*")) if p.is_file()]
files += [str(p.relative_to(HERE)).replace("\\", "/") for p in sorted((HERE / "contracts").rglob("*")) if p.is_file()]
manifest = {
    "status": "FROZEN_CACHE_PROPOSAL_NOT_SOURCE_QUALIFICATION",
    "source_pin": PIN,
    "only_target": "src/trader/store/repos/paper_risk.py::_native_setting_origin.model",
    "candidate_sha256": sha(HERE / "paper_risk.candidate.py"),
    "patch_sha256": sha(HERE / "setting-model.patch"),
    "inverse_sha256": sha(HERE / "setting-model.inverse.patch"),
    "source_byte_inverse_and_whole_ast_inverse": True,
    "static": "static-cache-02 AST/Ruff stdin/format/strict shadow mypy one source GREEN; fresh cache removed. static-cache-01 format-only RED retained. No product imports/tests/runtime.",
    "files": {name: {"sha256": sha(HERE / name), "bytes": (HERE / name).stat().st_size} for name in files},
}
write("final-delivery.json", manifest)
print(json.dumps({"manifest": str(HERE / "final-delivery.json"), "manifest_sha256": sha(HERE / "final-delivery.json"), "proof_sha256": sha(HERE / "caller-model-purity-proof.json"), "candidate_sha256": manifest["candidate_sha256"], "patch_sha256": manifest["patch_sha256"]}, indent=2))
