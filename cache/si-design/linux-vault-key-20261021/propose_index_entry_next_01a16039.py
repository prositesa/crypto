"""Read-only proposal from the existing design; no candidate or contract is edited."""
from pathlib import Path
import hashlib
import json

here = Path(__file__).resolve().parent
project = here.parents[2]
sha = lambda p: hashlib.sha256(p.read_bytes()).hexdigest()
packet_path = here / "authenticated-payload-v1/nonce-callback-v2/packet.json"
assert sha(packet_path) == "5b73876c11fe741d08f00bc34e72f83fbb96f3a6ece65356255c0c43838ac765"
packet = json.loads(packet_path.read_bytes())
candidate = packet_path.parent / "source"
for name, digest in packet["source_pins"].items():
    assert sha(candidate / name) == digest
design = project / ".cache/linux-design/result.json"
report = json.loads(design.read_bytes())["research"][1]["report"]
sections = {}
for first, last in [(5, 6), (7, 8), (11, 12), (13, 14)]:
    start = report.index("\n" + str(first) + ".")
    stop = report.find("\n" + str(last) + ".", start)
    sections[str(first)] = report[start:stop if stop >= 0 else len(report)]

# A builtin-only ownership fact, not execution/import of Secret or an old suite.
original = bytearray(b"public byte-alias probe")
borrowed = memoryview(original).toreadonly()
owned = bytearray(borrowed)
original[:] = bytes(len(original))
alias_changed = not any(borrowed)
snapshot_unchanged = owned == bytearray(b"public byte-alias probe")
assert borrowed.readonly and alias_changed and snapshot_unchanged
borrowed.release()
owned[:] = bytes(len(owned))
assert not any(owned)
del original, borrowed, owned

proposal = {
    "status": "READ_ONLY_CACHE_SCOPE_PROPOSAL_NO_INDEX_OR_ENTRY_IMPLEMENTATION_PENDING_ROOT_SCOPE_REVIEW",
    "author": "linux_mail_review / 01a16039",
    "recommendation": "The smallest useful next step is a per-entry ciphertext primitive with the exact namespaced AAD and Secret ownership. Keep it independent of VaultIndex JSON, EntryRecord timestamps, file I/O and runtime. Full index/entry codec follows only after the unresolved byte-format decisions below are recorded explicitly.",
    "current_final_packet": {
        "path": ".cache/si-design/linux-vault-key-20261021/authenticated-payload-v1/nonce-callback-v2/packet.json",
        "sha256": sha(packet_path),
        "source": packet["source_pins"]["src/trader_safebox/vault/envelope.py"],
        "test": packet["source_pins"]["tests/safebox/vault/test_authenticated_payload.py"],
        "status": "Exact artifact unchanged; root is reviewing independently. This proposal does not extend its acceptance or rerun73/earlier foundations.",
    },
    "authority_and_placement": {
        "design": ".cache/linux-design/result.json research[1] sections5/7/11/13",
        "retarget": ".cache/si-design/PLAN.md SI3: exact LX-L6 format/key text, trader_safebox/vault, no network, own closed graph.",
        "current_boundary": "TW2 and tests/safebox/frozen/test_boundary.py allow the standard-library allow-list plus cryptography/websockets, not Pydantic or trader* imports.",
        "important_limit": "Cache module splits are not user-policy/grant changes. Old design names fileformat.py as sole AEAD/HKDF importer. Any actual adoption needs a root-owned exact placement/grant/manifest reconciliation; no existing contract is changed by this proposal.",
    },
    "specified_facts": [
        {"fact": "Index is canonical JSON with top fields schema:1, namespace, entries; entries list fields name, created_utc_ns, updated_utc_ns, nonce, sealed.", "source": "section5"},
        {"fact": "The entire index JSON is encrypted under K_index; its exact64-byte header is AAD. File length equals64+body_len and physical file<=1MiB.", "source": "section5; existing parser/envelope foundations"},
        {"fact": "Each value uses AES-256-GCM with K_entry and random96-bit nonce. Exact AAD is b'trader-vault/1/entry\\0' + key_id16 + namespace + b'\\0' + name.", "source": "section5; namespace/name encode decision below is derived from existing ASCII validators"},
        {"fact": "Moving a sealed value to a different name or namespace must fail authentication. names()/exists() decrypt only the index, never private values.", "source": "section5 and section13 private-half spy requirements"},
        {"fact": "At most512 entries, at most64KiB value; SecretTooLargeError retains its meaning. Existing Secret already rejects empty values and refuses reading wiped values.", "source": "section5; preserved own Secret implementation"},
        {"fact": "Original API asks seal_entry(subkeys,namespace,name,value:Secret,nonce_source)->EntryRecord and open_entry(subkeys,namespace,record)->Secret. VaultHeader is a dataclass; VaultIndex/EntryRecord are described as strict frozen Pydantic.", "source": "section11"},
        {"fact": "Original FileVault receives an explicit namespace and clock; default namespace was allowed trader-vps ortrader, and the accepted portable foundation selected trader.", "source": "section11; own vault.py DEFAULT_NAMESPACE='trader'"},
        {"fact": "Names and namespaces already have frozen portable rules: entry^[a-z][a-z0-9_]{1,40}$; namespace^[a-z][a-z0-9_.-]{2,63}$. These admit ASCII only and no NUL.", "source": "preserved vault.py:27/34 with existing validator behavior/tests"},
        {"fact": "Bad index or AEAD failure is FILE_CORRUPT; errors never echo raw secrets/blobs or underlying exception text.", "source": "section7; own errors.py contract"},
    ],
    "derived_implications_not_new_policy": [
        "Existing ASCII validators permit an unambiguous direct ASCII encoding for namespace/name in the section5 AAD; fixed16-byte key_id and the explicit NUL delimiters prevent ambiguous boundaries. No Unicode normalization or new name rule is needed.",
        "An entry value cap applies to plaintext bytes, not character count or base64 length. AESGCM's16-byte tag means encrypted maximum is65536+16; this is algorithm arithmetic derived from the existing limit, not a new adjustable ceiling.",
        "The existing Secret contract already supplies the nonempty rule. Do not add a separate parser minimum ciphertext policy; let authentication and nonempty Secret construction refuse malformed/empty results safely.",
        "If open_value is passed the file-selected Subkeys, entry authentication failure is FILE_CORRUPT. KEY_WRONG remains the untrusted file key-id selection label; this proposed entry primitive has no independent key-id routing header.",
        "The opaque envelope can authenticate non-JSON bytes today. That must never be mistaken for a validated VaultIndex, namespace match, FileVault state or signing permission.",
    ],
    "recommended_next_cache_slice_for_review_only": {
        "module": "src/trader_safebox/vault/entry_payload.py in a fresh cache snapshot only after root accepts scope",
        "test": "tests/safebox/vault/test_entry_payload.py",
        "record": "SealedValue(nonce:bytes,sealed:bytes), frozen slots and redacted repr, no timestamps/index/name duplication and no claim to implement EntryRecord. Ciphertext fields remain inside vault until a reviewed codec explicitly encodes them.",
        "seal_api": "seal_value(subkeys:Subkeys,namespace:str,name:str,value:Secret,nonce_source:Callable[[int],bytes])->SealedValue",
        "open_api": "open_value(subkeys:Subkeys,namespace:str,name:str,sealed:SealedValue)->Secret",
        "reason_for_smaller_names": "The original EntryRecord contains creation/update metadata but original seal_entry has no clock/time arguments. These smaller cache names do not silently resolve that API gap or pretend to validate JSON records.",
        "inputs": "Require exact native strings before reusing existing validators, exact Secret and valid-shape exact Subkeys. Native strings avoid donated encode/length methods from subclasses. No changed namespace/name regex, new dependency, clock or numeric default.",
        "secret_ownership": "Borrow the Secret view, count real memoryview.nbytes against1..65536, copy once into a private mutable snapshot, and release the borrow before external nonce callback. The caller's Secret stays caller-owned; the snapshot is zeroed in finally on success/refusal. No Secret.reveal() immutable copy is needed to seal.",
        "callback_boundary": "Capture the validated immutable key_id, native entry AESGCM, encoded namespace/name/AAD and owned value snapshot before nonce_source. Invoke it exactly once for12 native bytes. Never reread mutable-by-object.__setattr__ bundle/record fields after a callback. Preserve the corrected envelope's capture-before-callback lesson without changing its accepted source.",
        "why_snapshot": "Secret.view() is read-only but aliases an owned mutable bytearray; read-only does not prevent the owner/callback from wiping or replacing its contents. A private mutable value snapshot prevents a callback from changing the value selected for sealing, and can actually be wiped by the primitive.",
        "open_ownership": "Validate and capture nonce/ciphertext/context/entry AEAD before decrypt. Authenticate exact AAD, copy successful plaintext into a new Secret, and drop intermediates on error. Any immutable plaintext/library copies from the pinned AEAD API cannot be guaranteed wiped. No private plaintext bytes are returned outside Secret.",
        "error_mapping_proposal": "Invalid names reuse fixed InvalidNameError; too-large value reuses fixed-message SecretTooLargeError; wiped value reuses fixed SecretWipedError; malformed ciphertext/wrong context/AEAD InvalidTag maps FILE_CORRUPT. Wrong input shape or unexpected callback/crypto failures gets a fixed VaultUnavailableError after foreign context and owned buffers are cleared. Exact mapping is scope for root review, not an implemented contract.",
        "scope_exclusions": ["VaultIndex/EntryRecord/JSON/base64 choices", "file seal_file/open_file or filewriter", "creation/update timestamp rules", "new nonce reuse cache/count/deadline policies", "root/shim/env/fd/process/network/mail/runtime/signing activation", "actual source/grants/contracts/MANIFEST edits"],
    },
    "unresolved_index_entry_decisions": [
        {"id": "MODEL_CLOSURE", "specified": "Strict frozen VaultIndex/EntryRecord were described as Pydantic; current TW2 excludes that package.", "unresolved": "The original model library choice conflicts with the current safe-box import closure.", "recommendation_for_later_review": "Keep TW2 unchanged. Propose vault-owned frozen dataclasses and strict stdlib validation/codec explicitly as the implementation choice; do not install Pydantic or silently widen closure."},
        {"id": "BINARY_JSON_ENCODING", "specified": "Entry JSON has nonce/sealed fields.", "unresolved": "Standard-vs-URL base64/hex, padding, canonical unused bits and whitespace are unspecified.", "recommendation_for_later_review": "Choose one exact representation and known-answer bytes before full index codec. Reusing tvk1's URL-unpadded style is an option, not a requirement of this file design."},
        {"id": "CANONICAL_JSON_BYTES", "specified": "Index JSON is canonical.", "unresolved": "Exact separators/key order/Unicode escaping, entry-array ordering and reader acceptance of noncanonical encodings are not literal in the vault design.", "recommendation_for_later_review": "A reviewed codec may adopt sorted keys/compact separators/ASCII escaping and strict roundtrip equality, but record the choices before a golden fixes format. Do not assert those bytes are already specified."},
        {"id": "DUPLICATES_AND_CLOSED_FIELDS", "specified": "schema1 and exact listed fields; strict frozen models.", "unresolved": "Duplicate JSON keys, duplicate entry names and unknown-field rejection behavior are not separately spelled out, although existing Vault semantics address one value per name.", "recommendation_for_later_review": "Recommend duplicate/unknown/missing field refusal and exact native types excluding bool as int. Label these as strict-codec choices derived from the model intent, not new quoted requirements."},
        {"id": "TIMESTAMPS", "specified": "Entries have created_utc_ns/updated_utc_ns; header has unsigned64 written_utc_ns. FileVault owns a clock.", "unresolved": "Entry timestamp numeric domain/order, where they are assigned and how seal_entry obtains them are not in its API. A current-time/min-generation/order requirement must not be invented.", "recommendation_for_later_review": "Keep time metadata out of the next value primitive. Later explicitly choose caller-supplied record timestamps/clock seam and ranges without adding unapproved wall-clock order rules."},
        {"id": "EXPECTED_NAMESPACE", "specified": "Index stores namespace; FileVault receives namespace; entry AAD binds it.", "unresolved": "open_file has no expected_namespace parameter and the exact error/layer for a file namespace mismatch is not stated.", "recommendation_for_later_review": "Require FileVault/composition to compare the authenticated index namespace with its configured namespace before listing/signing. Choose an existing fixed fail-closed error in scope review, without silently creating a new product state."},
        {"id": "INDEX_SCHEMA_ERROR", "specified": "Bad index is FILE_CORRUPT; unknown header identifiers are FORMAT_UNSUPPORTED.", "unresolved": "How to label an unknown authenticated index schema value beyond1 is not explicitly distinguished.", "recommendation_for_later_review": "Propose treating it as a bad index within known fileformat1; record that mapping before tests, rather than expanding the header parser's existing classification."},
        {"id": "NESTING_AND_SIZE", "specified": "Physical1MiB/512entries/value64KiB; fixed index graph.", "unresolved": "No separate JSON byte/depth ceiling beyond the file limit is specified.", "recommendation_for_later_review": "Bound parsing by the authenticated envelope's existing byte limit and fixed schema graph. Any preflight depth bound must follow that schema, not a copied arbitrary wire threshold. Parser errors including recursion must become fixed safe refusals."},
    ],
    "full_index_api_only_after_decisions": {
        "layering": "Vault-owned index_codec encodes/decodes reviewed VaultIndex/EntryRecord models; composition calls existing seal_payload/open_payload. Original seal_file/open_file may then be thin reviewed wrappers returning only validated VaultIndex.",
        "wire_reuse_limit": "src/trader_safebox/wire.py supplies useful strict JSON concepts but its public codec recognizes only its registered wire records, and some WireError helpers echo input snippets. Do not add Vault records to frozen wire RECORD_TYPES, alter mirrors/contracts, or reuse unsafe error text. A vault codec owns fixed safe errors.",
        "private_half": "Index decode/list/exists must not call open_value/open_entry. Private-entry decrypt belongs only to explicit fetch/verify/signing paths; future spies must enforce this.",
        "storage_debt": "No codec alone implements FileVault ownership/permissions/flock/atomic writes/generation commits/rotation/backup/service state; those remain distinct later slices.",
    },
    "focused_checks_if_next_slice_is_authorized": [
        "Preserve accepted foundation source/tests and receipts. Statics3 then only the new module A/B x64+ARM on existing immutable images/defaultHOME/networknone/no account or root repo mount; no73/39/125 routine rerun.",
        "Exact literal public value golden with independent AAD construction; decrypt returns Secret and proper entry AEAD, not index AEAD. Same backend is not a second independent AES implementation.",
        "Name/namespace swap and NUL/Unicode/subclass/donated-method rejection; key-id/context mismatch, nonce/body/tag flips, wrong key and malformed shape fail closed. Existing regex boundaries unchanged.",
        "Real view.nbytes cap at65536 and one-byte excess, wiped input refusal, snapshot lifetime and held-reference wiping on every failure. Callback wipes/mutates original Secret and bundle fields; selected snapshot/id/native entry AEAD must remain the one used and donor.called must remain empty.",
        "Foreign callback/crypto error context, repr/output/captured-locals privacy; private mutable scratch overwritten even with held references, and returned Secret is independently caller-wipeable.",
        "Small causal negatives for omitted namespace/name/key-id AAD, index-AEAD misuse, missing real-size check, missing snapshot wipe and callback reread. BaselinePASS then functionalFAIL, never import/collection failure; no old mutation evidence transfers automatically.",
    ],
    "builtin_only_alias_check": {"candidate_or_Secret_import": False, "old_test_rerun": False, "readonly_view_changed_after_owner_zeroing": alias_changed, "private_mutable_snapshot_retained_original_public_bytes": snapshot_unchanged, "owned_snapshot_zeroed_after_probe": True, "scope": "Python buffer ownership fact only; no secure-memory/isolation claim."},
    "no_action_taken": "Proposal JSON and its builder only. No entry/index source, executable prototype, contracts, actual source, docs/memory/git/MANIFEST/router/accounts are changed and no previous suite is rerun.",
    "evidence_pins": {},
}
for path in [design, project / ".cache/si-design/PLAN.md", project / "tests/safebox/frozen/test_boundary.py", project / "src/trader_safebox/wire.py", project / "deps/locks/safebox.lock", packet_path, candidate / "src/trader_safebox/vault/secret.py", candidate / "src/trader_safebox/vault/vault.py", candidate / "src/trader_safebox/vault/subkeys.py", candidate / "src/trader_safebox/vault/envelope.py", candidate / "src/trader_safebox/vault/errors.py"]:
    proposal["evidence_pins"][path.relative_to(project).as_posix()] = {"sha256": sha(path), "bytes": path.stat().st_size}
proposal["design_section_sha256"] = {name: hashlib.sha256(text.encode()).hexdigest() for name, text in sections.items()}
out = here / "index-entry-next-scope-01a16039.json"
assert not out.exists()
out.write_bytes((json.dumps(proposal, indent=2, ensure_ascii=False) + "\n").encode())
print(out, sha(out))
