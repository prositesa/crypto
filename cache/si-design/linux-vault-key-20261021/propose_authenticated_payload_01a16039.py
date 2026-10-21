"""Read-only scope proposal; no envelope or schema implementation is created."""
from pathlib import Path
import hashlib
import json

here = Path(__file__).resolve().parent
root = here.parents[2]
sha = lambda p: hashlib.sha256(p.read_bytes()).hexdigest()
design = root / ".cache/linux-design/result.json"
assert design.is_file()
base = here / "subkeys-v1"
pins = json.loads((base / "packet.json").read_bytes())["source_pins"]
for path, digest in pins.items():
    assert sha(base / "source" / path) == digest
sources = [
    design,
    root / ".cache/si-design/PLAN.md",
    root / "tests/safebox/frozen/test_boundary.py",
    root / "src/trader_safebox/wire.py",
    root / "deps/locks/safebox.lock",
    root / "tests/architecture/rules/scope.py",
    root / "tests/architecture/rules/contracts.py",
    base / "packet.json",
    base / "root-review-01a16039.json",
]
proposal = {
    "status": "CACHE_ONLY_SCOPE_PROPOSAL_NO_IMPLEMENTATION_OR_ACTUAL_EDITS_PENDING_ROOT_REVIEW",
    "author": "linux_mail_review / 01a16039",
    "recommendation": "Next smallest slice is authenticated header plus opaque payload bytes, not VaultIndex JSON. Preserve the accepted28-file snapshot; new snapshot preserves parser/Subkeys and earlier header125 tests byte-exact, with only documented own-error additions retaining every old error AST node. Add a narrowly named envelope.py module and focused tests only after root accepts the scope.",
    "precedence": {
        "linux_design": ".cache/linux-design/result.json research[1] sections5/7/11/13",
        "safebox": ".cache/si-design/PLAN.md SI3 lines1840-1852 retargets LX-L6 into trader_safebox/vault without changing file format/key text; TW2 at965 and frozen boundary:53-68 allow only stdlib allow-list, cryptography and websockets.",
        "unchanged_policy": "Prior cache-only subkeys.py split and this proposal are not amendments to user policy, grants, frozen pins or runtime. Parent alone owns the claim, exact placement reconciliation, source adoption and normal deploy.",
    },
    "options": [
        {"id": "opaque_authenticated_payload", "recommend": True,
         "benefit": "Tests exact64-byte AAD/header framing and native AES-256-GCM authentication now, independently of unresolved JSON encoding/schema choices. No Pydantic or new dependency is needed.",
         "limit": "Successful open proves integrity of header and opaque bytes under one supplied Subkeys only; it does not prove valid JSON, namespace/entry schema or ability to sign/store anything."},
        {"id": "full_index_file_codec", "recommend": False,
         "benefit": "Would expose original seal_file/open_file API with VaultIndex directly.",
         "blocking_decisions": "Requires explicit resolution of Pydantic vs TW2, binary nonce/sealed JSON encoding, exact canonical ordering/array order and strict field rules before a golden can lock format. Do not invent them or weaken TW2."},
    ],
    "proposed_cache_paths_after_review": {
        "snapshot": ".cache/si-design/linux-vault-key-20261021/authenticated-payload-v1",
        "new_source": "source/src/trader_safebox/vault/envelope.py",
        "new_tests": "source/tests/safebox/vault/test_authenticated_payload.py",
        "errors": "Only documented fixed-message VaultKeyMissingError/KEY_MISSING and VaultKeyWrongError/KEY_WRONG additions under own VaultUnavailableError if needed; keep every earlier errors node exact. No key-id input fragments in exception text or locals.",
        "preserve": "All28 source files from source pins here; fileformat.py remains the pure structural parser with its125 old tests unchanged. Any error additions form a new explicitly pinned epoch rather than altering an earlier snapshot.",
    },
    "candidate_api_for_review": {
        "seal_payload": "seal_payload(subkeys: Subkeys, payload: bytes, generation: int, now_ns: int, nonce_source: Callable[[int], bytes]) -> bytes",
        "open_payload": "open_payload(data: bytes, candidates: tuple[Subkeys, ...]) -> tuple[VaultHeader, bytes, Subkeys]",
        "why_names": "The narrower cache names describe authenticated opaque payloads and cannot be mistaken for the future open_file return of validated VaultIndex. No API is implemented by this proposal.",
        "key_candidates": "Use a finite native tuple of exact Subkeys; no generator or arbitrary iterator is consumed, no numeric candidate limit is invented. Intended caller later supplies current/next. Empty tuple returns documented KEY_MISSING; no matching16-byte key_id returns documented KEY_WRONG; matching candidate with authentication failure returns FILE_CORRUPT. Root should approve this explicit empty-candidate mapping as part of slice scope.",
        "input_types": "Exact native bytes and exact native ints excluding bool, unsigned64 generation/time only; no new minimum generation, time order, clock skew or current-clock check. No implicit coercion/string rendering.",
        "nonce_source": "Passed explicitly; invoked once with documented12-byte requirement and native-bytes exact-length result. No default timeout, nonce reuse cache, fallback or production write-count threshold added. Deterministic sources are public test vectors only.",
    },
    "exact_authentication_contract": {
        "format": "Existing64-byte >8sHHHH16sQQ12sI layout and IDs unchanged. body_len is ciphertext length from AESGCM index owner; the same exact header64 bytes are AAD. Nonce is the same header nonce12. Physical data length remains64+body_len exactly and total<=1048576.",
        "shared_layout": "Prefer reuse of fileformat's existing internal _HEADER Struct within the same vault package over a second layout constant or changing parser bytes. This is a proposed internal seam, not a new public renderer; root can review its placement before implementation.",
        "aead": "Use the existing independent Subkeys.index AESGCM owner only. Derive is not rerun and the master is never borrowed. AESGCM tag/InvalidTag behavior comes from the pinned library; no minimum-body policy is added to read_header. Empty opaque payload is valid for seal and produces authenticated ciphertext; structurally valid too-short ciphertext is rejected during open authentication.",
        "size": "1MiB is the existing physical file bound. Seal must account for64 header bytes plus the algorithm's16-byte tag before allocating/calling encryption, so no payload bypasses the existing file limit. This arithmetic is not a new configurable product threshold. Open invokes existing read_header before slicing/decrypting.",
        "key_id": "Header key_id is untrusted selection metadata until the complete64-byte AAD authenticates. No match is labelled KEY_WRONG as section7/13 intends, not proof that delivered key or router config was actually wrong; a changed key_id may cause the same refusal. If any matching candidate is tried, only valid AEAD returns its payload and chosen Subkeys.",
        "unsupported_ids": "Preserve read_header's existing FORMAT_UNSUPPORTED for unknown magic/version/aead/kdf/flags, and FILE_CORRUPT for length/size. The broad section13 any-bitflip claim must be read with its explicit unknown-ID exception; do not relabel frozen parser outcomes to make a blanket bitflip test pass.",
        "no_side_effects": "No filesystem/fd/environment/network, key rendering, clock reads, logging, print, file state, keyring, Pydantic, storage, root shim, rotation, mail or signer activation.",
    },
    "secrecy_and_error_boundaries": [
        "Payload plaintext stays inside vault callers. Opaque bytes are not sent to any portal/wire/config/log by this slice. A future entry decrypt must return Secret and enforce entry AAD; this opaque index boundary is not that API.",
        "Error output and traceback captured locals must not contain master/derived material, payload bytes, ciphertext encodings or foreign crypto exception arguments. Release/drop owned views/inputs before fixed safe refusal, and raise outside foreign exception handlers. Do not reuse wire.WireError helpers that echo text[:24].",
        "AESGCM returns immutable plaintext/ciphertext and owns opaque library key copies; no general secure-memory/zero-copy/wiping guarantee is possible. Caller-owned input cannot be wiped by this layer; describe only actually owned mutable scratch wiping.",
        "Public header key-id/generation/nonce are metadata, authenticated only after success; no KEY_WRONG/refusal itself establishes authenticity or a tamper cause. No future signing authority is created by a parsed or authenticated opaque envelope alone.",
    ],
    "focused_evidence_plan_after_review": [
        "Reuse base28 pin/AST proof, parser125 and subkeys39 existing receipts; rerun only the new module unless a new failure/change identifies a concrete old concern. Statics3 before runtime, then A/B x64 and ARM on existing immutable images/defaultHOME/networknone/no account/root-repo mounts.",
        "Independent fixed-offset header golden and exact opaque-envelope bytes under public deterministic key/nonce. Independently construct expected AAD/header and verify actual decrypt; HKDF remains anchored by prior independent HMAC/RFC evidence.",
        "Header/AAD tamper matrix: generation/time/nonce/body bit flips ->FILE_CORRUPT, unsupported IDs ->existing FORMAT_UNSUPPORTED, unmatched key-id ->KEY_WRONG; every truncation/extra/length mismatch, wrong key, empty candidates, current/next success and malformed native inputs. Include zero and full uint64 bounds without inventing time policy.",
        "Physical1MiB boundary including tag/header; empty opaque payload; malformed nonce source type/size/foreign exception; output/exception/captured-locals canaries and caller key lifetime. Tests must show that authenticated non-JSON opaque bytes can open and are not claimed valid index data.",
        "Small causal mutations for omitted/partial AAD, wrong nonce/header nonce, missing key-id selection, missing size accounting and unsafe foreign exception context; each selected control baselinePASS and functionalFAIL0collection/import errors. No old mutation results transfer to new source.",
    ],
    "deferred_index_schema_decisions": [
        {"issue": "Pydantic conflict", "fact": "Original section11 calls VaultHeader a dataclass and VaultIndex/EntryRecord strict frozen Pydantic models; accepted parser uses a frozen dataclass and current TW2 excludes Pydantic entirely.", "proposal": "Keep current TW2. Later propose own frozen dataclasses plus a strict stdlib codec, with explicit root review of the departure from old design. Never add Pydantic or widen the closure implicitly."},
        {"issue": "Binary representation", "fact": "Section5 names index entries nonce/sealed inside JSON but does not specify standard-vs-URL base64, padding or another encoding.", "proposal": "Require one explicit byte-exact decision before full VaultIndex golden; no encoding is selected or implemented here."},
        {"issue": "Canonical representation", "fact": "Canonical JSON is specified but byte details/order of entries and duplicate entry-name policy are not literal in the vault design.", "proposal": "Candidate later can reuse safe-box wire concepts (sorted keys, separators, strict duplicates/nonfinite/type rejection) through a vault-owned codec that emits fixed errors. Do not import trader_domain or blindly reuse wire error text. Record every chosen ordering/encoding as implementation scope before file golden."},
        {"issue": "Entry metadata", "fact": "Section5 list fields are name/created_utc_ns/updated_utc_ns/nonce/sealed; namespace andschema1 are index fields, limit512 entries and64KiB value. Section11 seal_entry omits a timestamp parameter although EntryRecord contains timestamps.", "proposal": "Leave seal_entry/open_entry and creation/update clock rules out. File codec later receives explicit entry metadata; no timestamp range/order/canonical name policy beyond existing validators is invented in this proposal."},
    ],
    "remaining_product_debt": ["Validated VaultIndex/EntryRecord and per-entry authentication", "FileVault ownership/permissions/flock/atomic writes/crash/recovery/rotation", "Root fd/environment isolation and safe-box container proof", "Actual placement/grant/MANIFEST/source adoption and authoritative gates", "Mandatory mail and outside-router heartbeat remain incomplete"],
    "source_pins": {str(p.relative_to(root)).replace("\\", "/"): {"sha256": sha(p), "bytes": p.stat().st_size} for p in sources},
    "accepted_base28": pins,
}
out = here / "authenticated-payload-next-scope-01a16039.json"
assert not out.exists()
out.write_bytes((json.dumps(proposal, indent=2, ensure_ascii=False) + "\n").encode())
print(out, sha(out))
