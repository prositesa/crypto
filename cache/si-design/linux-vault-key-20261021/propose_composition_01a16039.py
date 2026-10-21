"""Read-only next composition scope, no implementation or test rerun."""
from pathlib import Path
import hashlib
import json

here = Path(__file__).resolve().parent
project = here.parents[2]
sha = lambda p: hashlib.sha256(p.read_bytes()).hexdigest()
codec = here / "index-codec-v1"
packet = json.loads((codec / "packet.json").read_bytes())
assert sha(codec / "packet.json") == "041aac7a17aaa51a4510a79aa05324c431aefef27fd996c942d23a5fa614fbe8"
for name, digest in packet["source_pins"].items():
    assert sha(codec / "source" / name) == digest
design = project / ".cache/linux-design/result.json"
report = json.loads(design.read_bytes())["research"][1]["report"]
sections = {}
for a, b in [(5, 6), (7, 8), (11, 12), (13, 14)]:
    first = report.index("\n" + str(a) + ".")
    last = report.find("\n" + str(b) + ".", first)
    sections[str(a)] = report[first:last if last >= 0 else len(report)]
inputs = [
    design, here / "index-codec-next-scope-01a16039.json", here / "index-codec-root-scope-01a16039.json",
    codec / "packet.json", here / "entry-payload-v1/packet.json", here / "entry-payload-v1/root-review-01a16039.json",
    *[codec / "source" / p for p in [
        "src/trader_safebox/vault/index_codec.py", "src/trader_safebox/vault/envelope.py",
        "src/trader_safebox/vault/entry_payload.py", "src/trader_safebox/vault/fileformat.py",
        "src/trader_safebox/vault/errors.py", "src/trader_safebox/vault/subkeys.py",
        "src/trader_safebox/vault/secret.py", "src/trader_safebox/vault/vault.py",
    ]],
]
evidence = {p.relative_to(project).as_posix(): {"sha256": sha(p), "bytes": p.stat().st_size} for p in inputs}
proposal = {
    "status": "READ_ONLY_CACHE_COMPOSITION_PROPOSAL_PENDING_CODEC_ROOT_CLEAR_AND_EXPLICIT_SCOPE_NO_IMPLEMENTATION",
    "recommendation": "Next add exactly composition.py and one new focused test module in a fresh composition-v1 cache snapshot, preserving final reviewed base34 byte-exact. Four small wrappers assemble existing payload envelope, strict index codec and per-value primitive. No I/O, clock, randomness fallback or runtime. Do not start implementation until parent independently clears codec041aac7a and authorizes this exact scope.",
    "prerequisites": {
        "codec": {"packet": "index-codec-v1/packet.json", "sha256": sha(codec / "packet.json"), "source": packet["source_pins"]["src/trader_safebox/vault/index_codec.py"], "test": packet["source_pins"]["tests/safebox/vault/test_index_codec.py"], "status": "171x4/statics3/mutants13 packet delivered; parent rootreview still pending when this proposal was made. No acceptance invented. If exact codec source/pins change after review, explicitly rebase this proposal's snapshot/pins before implementation; no silent evidence transfer."},
        "entry": "entry82 primitive parentCLEAR6249; opaque envelope parentCLEAR2328; parser/subkeys/Secret earlier cache foundations remain unchanged. Their tests are not rerun.",
        "authority": "Original Linuxdesign sections5/7/11/13, SI3 retarget, root-approved indexcodec and entryprimitive scopes. These are implementation defaults, not new useranswers. ActualSI3 adoption still waits P4-V and root placement/import/grant reconciliation.",
    },
    "names_and_api": {
        "module": "src/trader_safebox/vault/composition.py",
        "file_seal": "seal_index_file(subkeys:Subkeys,index:_VaultIndex,generation:int,written_utc_ns:int,nonce_source:Callable[[int],bytes],*,expected_namespace:str)->bytes",
        "file_open": "open_index_file(data:bytes,candidates:tuple[Subkeys,...],*,expected_namespace:str)->tuple[VaultHeader,_VaultIndex,Subkeys]",
        "record_seal": "seal_entry_record(subkeys:Subkeys,namespace:str,name:str,value:Secret,nonce_source:Callable[[int],bytes],*,created_utc_ns:int,updated_utc_ns:int)->_EntryRecord",
        "record_open": "open_entry_record(subkeys:Subkeys,namespace:str,record:_EntryRecord)->Secret",
        "why_names": "The names describe bytes-only indexfile composition and a complete explicitly timestamped entryrecord. Do not silently implement original seal_entry(name,value,nonce_source)->EntryRecord, which has no timestamp/clock inputs. Private dataclasses remain the root-approved strictstdlib models rather than falsely claimed original Pydantic API. Later actual integration may choose aliases explicitly; this slice needs none.",
        "explicit_context": "expected_namespace is mandatory with no default in both file wrappers. Entry wrappers require namespace as a positional configuredcontext; records have no namespace field, so there is no guessed namespace or hidden default. All timestamps/generation are explicit native u64, both0/max accepted, no chronology/currenttime rules.",
    },
    "dependency_graph": {
        "reuse": "composition -> own envelope/index_codec/entry_payload plus own Subkeys/Secret/VaultHeader/error types as needed. No import cycle or direct cryptography/HKDF/AES implementation. Helpers for exactnative Subkeys/u64/validated names and captured private index/record fieldtuples may be reused inside this package instead of duplicating limits or accepting foreign ducktypes.",
        "private_model_snapshot": "Use codec's exactnative captured fields to make detached _EntryRecord/_VaultIndex owners before the external nonce callback. Private constructor use is internal trusted composition; public privacy claims remain the four wrapper APIs. No generic copy/asdict/serializer/callback protocol. Existing model constructors validate shape, and capture tuples contain only native immutable strings/ints/bytes/tuples.",
        "limits": "Existing depth3/512/physical1MiB/indexbudget1048496/value65536/nonce12/tag16 andu64 endpoints are reused. No new candidate count, retry/deadline, nonce reuse policy, currenttime/default clock or generation rule.",
    },
    "seal_index_file_flow": [
        "Validate/capture native Subkeys shape and explicit native generation/written_utc_ns plus callable nonce_source. Validate exactnative expected_namespace with existing ASCII rule; invalid namespace uses fixedInvalidNameError. Other shape refusal is fixedVaultUnavailableError. This file-seal API handles programmatic inputs, not parserprecedence.",
        "Capture the index's validated native fieldtuple once with codec's helper; require its namespace equal the captured expected_namespace BEFOREanynoncecallback. Valid namespace mismatch during programmatic seal is fixedVaultUnavailableError, not a cryptographic cause/key diagnostic. Invalid/tampered private model/indexfields also fixedUnavailable.",
        "Build a detached native index snapshot from captured immutable fields, and a detached valid Subkeys holder using captured native key_id/indexAEAD/entryAEAD references. This owns no new rawkeys or AEAD derivation. Caller object.__setattr__ mutation after validation cannot donate fields to the eventual operation. No arbitrary same-process/interpreter isolation is claimed.",
        "Call unchanged encode_index(snapshot) exactlyonce. Its exact canonical-size preflight must run before any base64/JSONoutput; overbudget/model errors refuse with NONCECALLS==0. Capture its immutable canonical bytes; never reread caller index/record/namespace fields after an external callback. Do not reparse or reserialize another index after nonce selection.",
        "Call unchanged seal_payload(heldSubkeys,canonicalbytes,generation,written_utc_ns,nonce_source) exactlyonce. The envelope performs its existing physicalbudget checks, holds validated native indexAEAD/key_id before invoking nonce_source once12, and authenticates the exact64-byte header asAAD. No extra nonce callback, retry, raw key operation or alternate header.",
        "On ordinary refusal, map only permitted stage-specific fixed reasons, clear wrapper-owned input/index snapshots/canonical bytes/heldkey/callback references in finally, and raise a fresh fixed error outside dependency/foreign handlers. Immutable/library/caller copies cannot be promised erased. Successful result contains only complete bytes; no storage write occurs.",
    ],
    "open_index_file_flow_and_precedence": [
        "Call open_payload(data,candidates) FIRST, exactlyonce. Do not prevalidate expected_namespace or candidates in this wrapper before the existing parser. This preserves accepted parser/key precedence even when other arguments are also bad. No duplicated read_header or bypassing key routing/authentication.",
        "Existing read_header precedence remains exact: nonnative data, physicalsize<64/>1MiB or length!=64+body_len =>FILE_CORRUPT first. Only structurally length-correct unknownmagic/version/AEAD/KDF/flags =>FORMAT_UNSUPPORTED. Therefore badlength+badmagic remainsFILE_CORRUPT. No expectednamespace or emptykey test may override these outcomes.",
        "After valid header, unchanged envelope requires an exact native tuple of validshape Subkeys; malformed candidate shape=>fixedUnavailable; emptytuple=>KEY_MISSING; no matchingkey_id=>KEY_WRONG; matchingid with failedAEAD=>FILE_CORRUPT. Expectednamespace still does not override these outcomes. KEY_WRONG authenticates no metadata or particular cause.",
        "Only after successful K_index authentication call decode_index(plaintext,expected_namespace=providedcontext) exactlyonce. Invalid configurednamespace=>fixedInvalidNameError; namespace mismatch, badschema/noncanonicalJSON/closedmodel/binary/time/size error=>FILE_CORRUPT. No decode beforeAEADsuccess, fallback/normalization or opaqueplaintext returned as an index.",
        "Return (original validated VaultHeader,validated _VaultIndex,the selected Subkeys returned by the envelope), preserving selectedcandidate identity/ordering. Drop wrapper data/candidate/decodedtext/payload and intermediate refs on failure. Return no raw canonicalJSON plaintext; successful model contains metadata/ciphertext only.",
        "There is exactly one indexdecrypt and zero entrydecrypts on this path. names()/exists() can inspect this validated index without opening any private entry. This wrapper itself establishes no FileVaultOPEN/state/signingpermission and performs no I/O.",
    ],
    "seal_entry_record_flow": [
        "Validate exactnative Subkeys/callback/value shape and exactnative existing namespace/name. Validate explicit created_utc_ns/updated_utc_ns using the codec's u64 helper BEFORE seal_value or any noncecallback. Badmetadata is fixedUnavailable; invalid explicit name/namespace fixedInvalidNameError. No timestamps defaulted from header/clock or created<=updated check.",
        "Hold validated immutable name/namespace/timestamps and captured native Subkeys fields before delegating. No offered record exists yet; a callback cannot replace timestamps via a mutable model. Use a detached native Subkeys holder, without deriving or rendering keys.",
        "Call seal_value(heldSubkeys,namespace,name,callerSecret,nonce_source) exactlyonce. It owns the sole private mutable plaintext snapshot, realview.nbytes guard, released borrow before callback, original selectedplaintext despite callback wipingcallerSecret, and finallywipe. Wrapper must not call Secret.reveal(), create another plaintext copy or consume/wipe callerSecret itself.",
        "Capture native returned SealedValue.nonce/sealed and call make_record(capturedname,nonce,sealed,created_utc_ns=capturedcreated,updated_utc_ns=capturedupdated) once. No clock/callback after sealing or reread of callerkey fields. The record is metadata/ciphertext only; creation/update timestamps become authenticated only when the record is inside an authenticated indexfile, not by entryAAD alone.",
        "Propagate only expected fixed entry-stage name/size/wiped/corrupt/unavailable classifications via closed reasons after wrapper cleanup. A callback's ordinary injected exception already maps genericUnavailable inside the unchanged primitive; do not promote foreign text or inventedreason. No automatic retry after nonce was consumed, and no claim that a recordalone certifies namespace/timestamps or persistent commitment.",
    ],
    "open_entry_record_flow": [
        "Validate/capture exactnative Subkeys shape and configured native namespace. Invalid explicit namespace=>fixedInvalidNameError, invalidkeyshape=>fixedUnavailable. Capture the exactprivate EntryRecord's complete validated immutable fieldtuple before any privatevalueopen; no ducktype or substituted property/method callbacks.",
        "A malformed/tampered offered record (including invalid stored name/time/nonce/sealed shape) is badrecord=>fixedFILE_CORRUPT. Unlike explicit user name input to seal_entry_record, a name inside an untrusted record is indexdata. All timestampbounds are structural only; no chronology/clock check or independent timestampauthentication claim.",
        "Make a new SealedValue from held native nonce/sealed and call unchanged open_value(heldSubkeys,configurednamespace,capturedrecordname,sealedvalue) once. It authenticates key_id+namespace+name using K_entry and returns only a new caller-owned Secret. Wrongnamespace/name/key/cipher/tag =>fixedFILE_CORRUPT. No entrykey routing guess or conversion to KEY_WRONG.",
        "Return the new Secret; wipe responsibility remains caller's. No optional plaintext-render/rawbytes API, indexdecrypt, metadata normalization, file I/O or post-decrypt callback. Wrapper-owned record/key/nonce/cipher refs are dropped before any fresh fixed refusal; no extra privateplaintext copy is needed.",
    ],
    "closed_error_plan": {
        "implementation": "Keep a small internal closed reason enum/string plus stage, discard caught exceptionobject, run finally cleanup, then instantiate only existing fixed errorclasses. Do not 'raise caught' or raise inside a foreign handler. No wrapper exception may keep raw data/Secret/index/callback/candidate references in own capturedframes on refusal.",
        "preserve": ["FORMAT_UNSUPPORTED only from envelope/header open stage", "KEY_MISSING/KEY_WRONG only from envelope open stage", "FILE_CORRUPT for known file/codec/openrecord/cipher failures", "InvalidNameError for explicit configuredcontext/user name validation", "SecretTooLargeError and SecretWipedError from entry seal's value stage", "VaultUnavailableError with new fixed 'vault composition operation refused' for other invalid programmatic/ordinary foreign failures"],
        "stage_restriction": "Known classes are preserved only at their permitted dependency stage. A decoder or ordinary callback impersonating an unrelated key/header exception must not change precedence. Do not echo foreign validator/parser/crypto text, reasonreprs or input snippets. Root reviews exact reason table before implementation.",
        "scope": "Privacy tests inspect wrapper-module frames and ordinary errorcontext/cause/rendering; callerframes/private generated dataclass __init__ are not publicprivacy claims. Existing finally cleanup remains necessary on process-control interruptions, but this proposal adds no new process lifecycle/exception policy.",
    },
    "focused_verification_after_clearance": [
        "Fresh base34 snapshot exact, two new files; statics3 then only new compositionmodule A/Bx64+ARM on existing immutable environments/networknone/defaultHOME/noaccount/rootrepomount. Do not rerun171/82/73 or other accepted suites; new integration calls of primitives within composition tests are not old suite acceptance.",
        "Literal public full indexfile golden with independently assembled64-byte header/JSON/AAD/HMAC-derivedkeys, same pinnedAESGCMbackend explicitly not a secondAESimplementation. Empty and nonempty validatedindex roundtrip, selectedcandidate identity, explicit timestamp0/max/backstep and recordnamespace binding.",
        "Instrumented callorder: all sealindex/name/namespace/time/model/physicalsize errors before noncecallback; one callback with12 on success; no extra serialization afterward. Callback mutates callerSubkeys/index/record fields and wipes callerSecret; original selectedkeys/payload/name/timestamps/plaintext retained, donor notcalled, no wrapper-owned plaintextcopy and callerownership preserved.",
        "Parserprecedence matrix: badlength+badmagic+emptykeys+invalidexpectednamespace =>FILE_CORRUPT; lengthcorrect unknownformat+emptykeys/invalidexpectednamespace=>FORMAT_UNSUPPORTED; validheader empty=>KEY_MISSING,unmatched=>KEY_WRONG,matchingbadauth=>FILE_CORRUPT before namespacecheck; authenticated validindex with badconfigurednamespace=>InvalidName/mismatch=>FILE_CORRUPT.",
        "Authenticate malformed/noncanonical/unknownschema/wrongnamespace index bytes using existing opaqueprimitive for fixtures; openwrapper must refuse after exactlyone indexdecrypt and zeroentrydecrypts. Spy ensures successful open/indexlisting never constructs Secret or calls open_value; explicit open_entry_record alone decrypts oneentry and returns newSecret.",
        "Own ordinary-error capturedlocals/context/cause/renderedoutput with publiccanaries on each validation/dependency/nonce/crypto refusal; all input/canonicalblob/heldsnapshot/key/AEAD/record/callback refs deleted/None before raising. Secret input never consumed and no immutablewipe/isolation promise.",
        "Small causal controls tied to new composition duties: omit decode after auth/namespace seam, alter order to check keys or namespace before parser, permit invalid timestamps through nonce, leak wrapper rawlocals/context, pass wrong recordname/namespace, introduce entrydecrypt on indexopen, return callerSecret rather than newly openedSecret. Reuse inner primitive defenses honestly; do not claim a wrapper-only redundant capture guard is killed if deeper capture already keeps behavior safe.",
    ],
    "out_of_scope": ["Actual source/grants/contracts/wire/memory/docs/MANIFEST/git/router/network/account actions", "FileVault create/read/write/fsync/flock/permissions/generationcommit/rotation/backups/rootintake/service state", "Host clock or automatic timestamp assignment, nonce uniqueness/retry/deadline cache", "Signing/market runtime/OPEN authority, mandatorymail/outside-router heartbeat", "Any change to accepted model/primitive/parser bytes, schemadefaults or thresholds"],
    "no_action_taken": "Only this proposal JSON and builder are written; no composition implementation/test, priorruntime rerun, source/model/API mutation or actual adoption. Codec rootclear and explicit cache grant remain prerequisites.",
    "evidence_pins": evidence,
    "design_section_sha256": {k: hashlib.sha256(v.encode()).hexdigest() for k, v in sections.items()},
}
assert len(proposal["names_and_api"]) >= 4
for p in inputs:
    assert sha(p) == evidence[p.relative_to(project).as_posix()]["sha256"]
out = here / "composition-next-scope-01a16039.json"
assert not out.exists()
out.write_bytes((json.dumps(proposal, indent=2, ensure_ascii=False) + "\n").encode())
print(out, sha(out))
