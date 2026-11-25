"""Freeze the finite two-Store-file dispatch DATA proposal; no source adoption."""
from __future__ import annotations

import hashlib
import json
from pathlib import Path

HERE = Path(__file__).resolve().parent
PIN = "92fe26c4712fddadec53fa39c6fccc98709b3ce5"


def sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def write(name: str, value: object) -> None:
    (HERE / name).write_text(json.dumps(value, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")


proof = {
    "status": "CACHE_ONLY_SOURCE_AND_RUNTIME_ROOT_OWNED",
    "pin": PIN,
    "measured_basis": "Current92fe: NEW4 GREEN4/aff1e944 retained; Fill x86 f976560d initial checkpoint physical deadline, native bb7fd7ae initial STALE before protection so native cost UNKNOWN. Historical d62 origin from_body45/.236374376s inclusive under unisolated profiler overhead is NOT45 identical bodies, exclusive savings or current native cost.",
    "reached_duplicate": [
        "PaperRiskEvent.closed_bindings212 decodes _canonical_text(self.dispatch_json). The unchanged helper returns precisely self.dispatch_json.encode('ascii') after canonical checking. The SAME event's order_bindings234/evidence_bindings253/origin_bindings270 decode self.dispatch_json.encode('ascii') again on their applicable paths. At least closed_bindings+origin_bindings both execute whenever this reached observed event has dispatch_json. No inference that all historical dispatches are equal.",
        "_native_primary_observed_origin checks checked['dispatch_json'] == value.dispatch_json before its decode516. _protection_observation_at333 calls that function then decodes observed['dispatch_json'] again. These exact bytes equal the event dispatch bytes by the unchanged explicit data equality, not by object identity or a new witness.",
        "_protection_origin_at loops ALL PAPER_RISK rows<=current head, decodes each event BEFORE dispatch filtering, then decodes prior.dispatch_json at395. For default-head origin, the same observed publication already validated above is included in this scan. Same event bytes/dispatch text are revisited inside the one Writer callback. Existing whole-event detached caching can avoid validators on a later event hit, but does not remove the explicit observation/helper/scan dispatch decodes.",
        "92fe inherits f808 exact physical callback financial scopes. read_origin has _publish_job_replay_scope within Writer read_budget; checkpoint read/delivery/receipt and publish have bare financial_job_scope in their owned Writer callbacks. _sync/_consume do not open nested financial scopes. No frame across jobs/threads/await; every callback finally clears entries.",
    ],
    "exact_change": "One private fixed-base _dispatch_record_from_json(data:bytes)->DispatchRecord in paper_risk, from copy import deepcopy, one same-package private import in paper_protection; exactly5+2 reached sites. Each original loads_strict argument AST remains at the same caller. All other from_body sites remain unchanged. Both whole-module original ASTs reconstruct exactly when the seven helper calls are expanded back and only the helper/imports removed.",
    "parser_acceptance": {
        "first_and_new_bytes": "parse is exactly DispatchRecord.from_body(loads_strict(data)), with original unmodified base constructor. No canonical_bytes comparison is added for the OUTER JSON. Noncanonical whitespace/key ordering accepted by loads_strict+from_body remains accepted there. Original _canonical_text/raw checks and record.body canonical comparisons remain at existing callers.",
        "failures": "Original ascii encoding stays outside at its original callsite; invalid ascii, strict JSON duplicate/depth/number/shape errors and JournalModelError propagate unchanged. First/new invalid bytes execute the old parser, failed build stores nothing. No wrapping, error caching, normalization, alternate constructor or new input-type guard.",
        "out_of_job": "Existing once_by_bytes_detached immediately executes parse when no owned frame/non-exact cache-key input. Original fresh base DispatchRecord parse is returned without extra copy outside a scope.",
        "public_API": "trader_domain.exec_journal.DispatchRecord and from_body(cls,value)->Self, all constructor/serializer code remain byte-unchanged. No classmethod decorator/signature or subclass behavior is altered; the Store sites already called the fixed base DispatchRecord and still do inside parse.",
    },
    "constructor_purity_source_read": {
        "from_body": "_mapping closes supplied dict names; supplied text/enum checks; constructs VenueScope from supplied book/segment and fixed venue_of table, checks venue_id; parses supplied numeric quantity Decimal and supplied key; canonical_bytes on supplied request only; returns base cls with explicit fields. No I/O, actual Clock/Task/Store/Root/Settings/current lookup.",
        "post_init": "_key reconstructs supplied DispatchKey; VenueScope.model_validate checks supplied venue/segment; InstrumentKey checks supplied segment/symbol; _client_id/_hash/_flags/_source/_uint/_text inspect supplied scalar/enum/regex values; request hash is SHA256 of supplied canonical_request. Recorded horizon/sign_ts/boot_id are checked scalar DATA, not sampled time or host boot.",
        "request_binding": "_payload uses loads_strict/_mapping/_safe/canonical equality of supplied request bytes and prohibits supplied secret-field names. decode_gate(WriteRequest,data) is the closed DATA wire codec (_record_from/_build/supplied schema fields and supplied GateEnvelope), then request venue/segment/intent/client comparisons; no dispatch, signer, network or authorization method is invoked.",
        "keys_scope": "DispatchKey.__post_init__: intent regex, purpose enum and bounded attempt/slice. VenueScope._account_matches_segment: fixed venue_of(segment). InstrumentKey.__post_init__: segment type plus strict Symbol TypeAdapter; no market lookup. Pure DATA validation only.",
    },
    "deepcopy_and_mutability": {
        "declared_fields": "DispatchRecord is frozen/slots but scope is a Pydantic VenueScope with mutable __pydantic_fields_set__. Other fields are supplied immutable DispatchKey/InstrumentKey dataclasses, enums, bytes/str/Decimal/int/bool/None. No resources, callbacks, contexts, locks, Writer or owner are declared fields.",
        "detachment": "Existing once_by_bytes_detached invokes deepcopy on EVERY scoped return including first, retaining only pristine validated DATA. CPython deepcopy recursively reconstructs dataclass slots through generated _dataclass_getstate/_dataclass_setstate; nested VenueScope.__deepcopy__ deep-copies data/private/extra and copies fields-set. Caller mutation cannot alter later returned scope state. No update/model_construct/unchecked replacement inserted. Existing copy failure/same-object fallback evicts and runs original parser.",
        "source": {str(path): sha(path) for path in (Path('C:/Python314/Lib/copy.py'), Path('C:/Python314/Lib/dataclasses.py'), Path('C:/Users/NSDAA/CRYPTO/.venv/Lib/site-packages/pydantic/main.py'))},
    },
    "unchanged_every_call": "All outer event schema, canonical/raw, dispatch/order/evidence/plan binding, phase, approval.verify/H5/wire/hash checks execute at original sites. Real SQL/history/scan/filter ordering/parent/FULL/current/foreign-write/rollback/Task/Owner/Clock/budget checks remain outside this pure decoder at original callers. No DB/history/currentness/permission cache, replay filtering, read-budget lift or new authority/registry/fence. Setting-model93cc helper and all other original definitions AST held.",
    "architecture": "paper_protection already imports paper_risk; adding a same-module private decoder to that existing Store dependency creates no import backedge, Domain API dependency or new module/framework.",
    "lesson_packet": "Find source-proven equality of exact supplied dispatch bytes within one physical job before reusing a pure DTO decoder. Preserve each existing canonicality boundary instead of silently imposing canonical outer JSON on a loads_strict-only reader, and detach nested mutable Pydantic state on every scoped return. Call counts alone do not prove equal keys or savings.",
    "limits": "Savings/5s6s closure unmeasured, current native path before protection does not supply protection costs. No author runtime/tests/profiler/fullPG or tracked source/docs changes. Root owns source adoption, same integrated review, authoritative whole static and changed diagnostics.",
}
write("caller-purity-proof.json", proof)
files = ["paper_risk.original.py", "paper_risk.candidate.py", "paper_protection.original.py", "paper_protection.candidate.py", "dispatch-json.patch", "dispatch-json.inverse.patch", "candidate-proof.json", "caller-purity-proof.json", "build_candidate.py", "static_prepare.py", "freeze_packet.py"]
files += [str(p.relative_to(HERE)).replace("\\", "/") for directory in (HERE / "contracts", HERE / "static-cache-01") for p in sorted(directory.rglob("*")) if p.is_file()]
manifest = {
    "status": "FROZEN_CACHE_NOT_SOURCE_QUALIFICATION",
    "pin": PIN,
    "targets": ["src/trader/store/repos/paper_risk.py", "src/trader/store/repos/paper_protection.py"],
    "risk_candidate_sha256": sha(HERE / "paper_risk.candidate.py"),
    "protection_candidate_sha256": sha(HERE / "paper_protection.candidate.py"),
    "patch_sha256": sha(HERE / "dispatch-json.patch"),
    "inverse_sha256": sha(HERE / "dispatch-json.inverse.patch"),
    "static": "AST2/Ruff stdin2/format2/strict shadow mypy2 GREEN; fresh canonical cache removed. Whole source AST inverse; original arguments/public API/setting decoder held. No author product imports/tests/runtime.",
    "files": {name: {"sha256": sha(HERE / name), "bytes": (HERE / name).stat().st_size} for name in files},
}
write("final-delivery.json", manifest)
print(json.dumps({"manifest": str(HERE / "final-delivery.json"), "manifest_sha256": sha(HERE / "final-delivery.json"), "proof_sha256": sha(HERE / "caller-purity-proof.json"), "candidates": [manifest['risk_candidate_sha256'], manifest['protection_candidate_sha256']], "patch_sha256": manifest['patch_sha256']}, indent=2))
