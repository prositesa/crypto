"""Concrete read-only codec scope; writes a proposal, no codec implementation."""
from pathlib import Path
import hashlib
import json

here = Path(__file__).resolve().parent
project = here.parents[2]
sha = lambda p: hashlib.sha256(p.read_bytes()).hexdigest()
entry = here / "entry-payload-v1"
packet = json.loads((entry / "packet.json").read_bytes())
assert sha(entry / "packet.json") == "11a08393183a0a96c22975e2ed3bcb2edf7ec116016be613bc8551d126d847dc"
assert sha(entry / "root-review-01a16039.json") == "6249f127419f3ac03e12c5c74d9265ba6e03751ec85a60cdffe6ad3a4b3852a1"
for name, digest in packet["source_pins"].items():
    assert sha(entry / "source" / name) == digest
design = project / ".cache/linux-design/result.json"
report = json.loads(design.read_bytes())["research"][1]["report"]
sections = {}
for a, b in [(5, 6), (7, 8), (11, 12), (13, 14)]:
    first = report.index("\n" + str(a) + ".")
    last = report.find("\n" + str(b) + ".", first)
    sections[str(a)] = report[first:last if last >= 0 else len(report)]

input_paths = [
    design, project / ".cache/si-design/PLAN.md",
    project / "src/trader_safebox/wire.py", project / "src/trader_domain/canonical_json.py",
    project / "tests/safebox/test_wire_codec.py", project / "tests/safebox/frozen/test_boundary.py",
    project / "src/trader_domain/clock.py", project / "src/trader_domain/risk_intent.py",
    here / "index-entry-next-scope-01a16039.json", entry / "packet.json", entry / "root-review-01a16039.json",
    *[entry / "source" / name for name in [
        "src/trader_safebox/vault/vault.py", "src/trader_safebox/vault/errors.py",
        "src/trader_safebox/vault/vaultkey.py", "src/trader_safebox/vault/fileformat.py",
        "src/trader_safebox/vault/envelope.py", "src/trader_safebox/vault/entry_payload.py",
    ]],
]
evidence = {p.relative_to(project).as_posix(): {"sha256": sha(p), "bytes": p.stat().st_size} for p in input_paths}
proposal = {
    "status": "CONCRETE_CACHE_INDEX_CODEC_PROPOSAL_ONLY_PENDING_ROOT_REVIEW_NO_IMPLEMENTATION",
    "author": "linux_mail_review / 01a16039",
    "recommendation": "Approve a fresh index-codec-v1 cache snapshot preserving accepted base32 exactly; add one schema-specific stdlib index_codec.py and its focused test module only. No crypto wrapper, filewriter or runtime in this slice. All eight previous open codec decisions receive concrete choices below; none is automatically a user question.",
    "accepted_foundation": {"packet": "entry-payload-v1/packet.json", "sha256": sha(entry / "packet.json"), "root_review": "entry-payload-v1/root-review-01a16039.json", "root_review_sha256": sha(entry / "root-review-01a16039.json"), "scope": "Accepted only cache82 entry primitive plus existing parser/opaque envelope/subkeys/Secret/foundations. No tests rerun and no prior bytes modified by this proposal."},
    "specified_vs_chosen": {
        "specified": ["Linuxdesign section5: canonical index_json has exactly schema:1, namespace, entries; entries contain name, created_utc_ns, updated_utc_ns, nonce, sealed.", "Section5: whole index is encrypted using K_index with the64-byte header asAAD; physicalfile<=1MiB, entries<=512, privatevalue<=64KiB. names()/exists() must not decrypt entryvalues.", "Section7: bad index belongs to FILE_CORRUPT. Unknown headerformat identifiers remain FORMAT_UNSUPPORTED in unchanged parser.", "Section11: original VaultIndex/EntryRecord models are strict/frozen but described as Pydantic; original seal_entry API omits a clock/timestamp argument. FileVault owns an injected clock and configured namespace.", "CurrentTW2 explicitly excludes Pydantic and trader* imports. Existing ASCII name/namespace rules and accepted entry/cipher boundaries remain frozen."],
        "chosen_not_quoted_spec": "The exact base64 variant, array order, private dataclasses, u64 entrytimestamp domain, strict byte roundtrip, depth3 and explicit codec namespace argument are implementation choices proposed here. They are not represented as preexisting literal requirements. Parent may approve this cache scope; actualSI3 placement/grants still wait P4-V and reconciliation.",
    },
    "canonical_conventions_read_only": {
        "existing": "src/trader_domain/canonical_json.py canonical_bytes and src/trader_safebox/wire.py encode both use json.dumps(sort_keys=True,separators=(',',':'),ensure_ascii=True,allow_nan=False). The safe-box wire is an already-reviewed stdlib frozen-dataclass mirror because the package cannot import trader_domain. Its reader rejects duplicatekeys/fractions/exponents/nonfinite constants and requires encode(decoded)==input.",
        "reuse": "Use those exact byte conventions in a schema-specific vault codec; do not create a general competing canonical-value API. json.dumps runs only on freshly built native dict/list/str/int schema values. No float/Decimal/enum/Mapping/generic dataclass serialization is accepted.",
        "do_not_reuse": "Do not import trader_domain.canonical_json (TW2/AR-SB-01), add Vault records to frozen wire.RECORD_TYPES, or modify wire.py/mirror/goldens/contracts. wire.encode is restricted to its registered wire records. Its private float/constant error helpers echo snippets, so they must not carry vaultdata errors.",
        "depth": "Wire's generic32-level engineering bound is not copied. Vaultschema has exactly rootobject(depth1), entriesarray(depth2), entryobject(depth3); nonce/sealed/names are strings and timestamps/schema are integers. Use maximumcontainerdepth3 derived from this graph, not an unrelated new global threshold.",
    },
    "decisions": [
        {
            "id": "MODEL_CLOSURE", "choice": "One index_codec.py with private exact-native _EntryRecord and _VaultIndex frozen slots dataclasses, repr=False, eq=False; fixed redacted repr/str/format. _EntryRecord owns five fields name,created_utc_ns,updated_utc_ns,nonce,sealed; _VaultIndex owns namespace and an immutable native tuple of records. Schema1 is a codec constant, never caller-selectable. Constructors/factories validate rather than coerce; subclasses/duck protocols are refused.",
            "rationale": "Preserves strict/frozen intent within currentTW2 without adding Pydantic or widening dependencies. Direct native fields avoid dynamic generic model/reflection/asdict callbacks and preserve exact section5 JSON shape. Values are metadata/ciphertext only, never Secret/plaintext. Revalidate and capture fields during encode because frozen Python objects are not a same-process security boundary.",
            "closure": "New module stdlibonly imports base64,binascii,dataclasses,json,typing plus own errors/validators and unchanged header constants. It imports no AEAD/HKDF, Secret, entry_payload, network, I/O, clock, environment or logging. There is no new cryptography placement in this slice. Private models may refuse copying/pickling consistently with prior opaque owners; they have no public render/export helper apart from reviewed encode_index returning plaintextindex bytes for K_index sealing.",
        },
        {
            "id": "BINARY_JSON_ENCODING", "choice": "nonce and sealed are JSON strings holding RFC4648 URL-safe base64 without '=' padding. Exact ASCII alphabet A-Z,a-z,0-9,'-','_'. Emptysealed string represents emptybytes structurally; no new minimum beyond prior accepted entry primitive. Nonce must decode exactly12 bytes (16 encodedchars); sealed decoded length0..65552, encodedlength<=87403. Reject '+'/'/'/'=', whitespace, nonASCII, lengthmod4==1, nonzero unused bits and all alternate spellings.",
            "decoder": "Check exact native string/alphabet and the derived encodedlength before decode. Add only required padding internally, strict b64decode(validate=True,altchars=b'-_'), enforce decodednativebytes/length, then require unpaddedurlencode(decoded)==original. This final equality closes unusedpadbit aliases. No raw decoded/encodedblob in exceptions.",
            "rationale": "Follows the accepted tvk1 URL-unpadded convention without using its parser or pretending it defines the fileformat. Compact over hex and no escaping/padding variants in JSON. Retains accepted entry primitive upperbound and deferred authentication semantics: codec shape validation cannot certify entrytags or nonempty privateplaintext; fetch/open_value performs that check.",
            "public_spelling_examples": {"nonce12zero_bytes": "AAAAAAAAAAAAAAAA", "bytes_fb_ff_fe": "-__-", "single_byte_ff": "_w", "single_byte_ff_noncanonical_alias_refused": "_x", "note": "Public zero/arithmetic spelling examples only; not credentials, AES vectors or codecexecution."},
        },
        {
            "id": "CANONICAL_JSON_BYTES", "choice": "ASCII JSON bytes, sorted objectkeys in codepoint order, compact ','/':' separators, ensure_ascii=True, allow_nan=False, no trailingnewline/BOM/whitespace. Entryarray is ascending native ASCII name order, not insertion order. make_index accepts a native tuple in any order and returns an immutable name-sorted tuple; duplicate names refuse. Decoder requires exact input==encode_index(validatedrecord), so nonsorted entries/keys, alternateescapes, whitespace, -0 and all noncanonical spellings refuse.",
            "rationale": "Uses existing canonical program convention while making semantically identical vaultmaps independent of insertion order. Name validators are ASCII so byte/codepoint ordering agree. Sorting writes and strict readroundtrip ensure one byte form per logical index rather than silently rewriting encryptedinput.",
            "top_key_order": ["entries", "namespace", "schema"],
            "entry_key_order": ["created_utc_ns", "name", "nonce", "sealed", "updated_utc_ns"],
            "empty_index_literal": "{\"entries\":[],\"namespace\":\"trader\",\"schema\":1}",
        },
        {
            "id": "DUPLICATES_AND_CLOSED_FIELDS", "choice": "object_pairs_hook rejects every duplicate JSON key at everyobject before dict collapse. Top-level keys exactly {'schema','namespace','entries'}; each entry keys exactly {'name','created_utc_ns','updated_utc_ns','nonce','sealed'}. Unknown/missing fields reject; no ignored extras. Schema is exactnativeint1, excludingbool; timestamps exactnativeint; namespace/name/binarytokens exactnativestr; entries nativeJSONlist on decode and native tuple of exact private records internally. Duplicate entryname rejects even if byte-identical. Reuse existing namespace/name validators after exactnative-str checks; no Unicode normalization/coercion.",
            "rationale": "Strict/frozen model intent and one value per Vault name require unambiguous mappings. Duplicate and unknown fields cannot hide an alternate meaning; native types avoid bool-as-int and donated subclassmethods. No change to frozenwire or existing name rules.",
        },
        {
            "id": "TIMESTAMPS", "choice": "Both created_utc_ns and updated_utc_ns are native integers in inclusive0..2**64-1 (same representabledomain as unchanged header written_utc_ns); bool/float/Decimal/string/coercion refused. Both endpoints explicitly accepted. No created<=updated, currenttime, positivity/minimumdate or monotonicUTC rule: an injected UTC clock can step backwards. New record uses explicit caller-supplied timestamps, never codec/read hostclock.",
            "write_seam": "Future FileVault.store samples its injected UTC clock once. Newname: created=updated=that timestamp. Replacement: preserve old.created, updated=that timestamp, even across UTCbackstep; no invented clamp. Rotation preserves both metadata timestamps while resealing values. These write-composition behaviors are documented defaults for a later slice, not implemented now.",
            "rationale": "Aligns persistedtimestamp domain with existing header and caller-supplied nanosecond convention in clock.py/risk_intent.py. Explicit timestamps close original seal_entry's missingclock API without importing trader_domain.clock or adding hidden clock reads. No extra clocktrust policy is smuggled into a codec.",
        },
        {
            "id": "EXPECTED_NAMESPACE", "choice": "decode_index(data:bytes,*,expected_namespace:str) requires an explicitly supplied, native validated configurednamespace. It validates canonical JSON/model then compares authenticated index.namespace to expected_namespace before returning anything usable for names/exists/fetch. No optional/default expectednamespace in this API. Mismatch => fixed VaultFileCorruptError('FILE_CORRUPT' via existing noargclass), never KEY_WRONG/FORMAT_UNSUPPORTED.",
            "rationale": "The layer knows which namespace it intended to open and must not silently adopt whatever a validly authenticated file says. Compose only after existing open_payload authenticates the index under a selected Subkeys. Codec itself accepts plaintext bytes and does NOT prove authentication; same canonical bytes from an untrustedcaller do not establish vaultOPEN or signingpermission. Listing only decodesindex and never invokes entrydecryption.",
        },
        {
            "id": "INDEX_SCHEMA_ERROR", "choice": "Any missing/wrongtype/unknown authenticated index.schema (including integer0/2) is badindex => existing fixed FILE_CORRUPT. Unknown header magic/version/AEAD/KDF/flags stays unchanged parser FORMAT_UNSUPPORTED. No new state/errorclass and no schema auto-upgrade or fallback.",
            "rationale": "Matches section7's bad-index classification within known fileformat1. The codec recognizes only schema1 and cannot claim to support a future schema or distinguish tampering cause. Shape-correct ciphertext entryauth failures remain open_value's concern.",
        },
        {
            "id": "NESTING_AND_SIZE", "choice": "Before textdecode/JSONparse, require exactnativebytes with length<=MAX_FILE_BYTES-HEADER_BYTES-16=1048496. Before json.loads, linear string/escape-aware bracketpreflight refuses containerdepth>3; malformedquotes/brackets still go to safeJSONrefusal. This avoids recursion without borrowing genericwire32. NonASCII/BOM refused; canonical ASCII is the only accepted encoding. parse_float and parse_constant always refuse with closed internalerrors. parse_int rejects outside unsigned64 using boundedtokenlength20 plus lexicographicmaxcheck before int construction. Duplicatekey hook is closed/non-echoing.",
            "schema_bounds": "entries0..512 inclusive. names/namespace exact existing limits. Nonce12 and sealed<=65552 decodedbytes; reject encodedtokens above derived length before allocation. Encode validates native models, unique names/count, sortedtuple and computed/canonical serializedlength<=1048496 before passing bytes to envelope. A512-entry index is not guaranteed to fit if its values/ciphertext are large; the1MiB physical bound also applies independently. No new arbitrary byte/depth/entrycap.",
            "rationale": "All limits come from section5 or fixedschema/AEAD arithmetic. Parse allocation is bounded by input and fixed graph; no hard processmemory guarantee is claimed. Bad JSON/Unicode/base64/recursion/unexpected parsererrors collapse to fixed safe FILE_CORRUPT outside foreign exceptioncontext after sensitive ownedlocals are dropped. No raw index/blob in error text or captured ownframes.",
        },
    ],
    "smallest_api": {
        "module": "src/trader_safebox/vault/index_codec.py (new cache snapshot only after root scope approval)",
        "record_factory": "make_record(name:str,nonce:bytes,sealed:bytes,*,created_utc_ns:int,updated_utc_ns:int)->_EntryRecord",
        "index_factory": "make_index(namespace:str,entries:tuple[_EntryRecord,...])->_VaultIndex",
        "encode": "encode_index(index:_VaultIndex)->bytes",
        "decode": "decode_index(data:bytes,*,expected_namespace:str)->_VaultIndex",
        "model_fields": {"_EntryRecord": ["name:str", "created_utc_ns:int", "updated_utc_ns:int", "nonce:bytes", "sealed:bytes"], "_VaultIndex": ["namespace:str", "entries:tuple[_EntryRecord,...]"]},
        "factory_use": "Caller first uses accepted seal_value(subkeys,namespace,name,Secret,nonce_source); then supplies its result.nonce/result.sealed plus explicit timestamps to make_record. Codec never receives Secret or nonce callbacks. For fetch, caller passes record.name/nonce/sealed to accepted open_value; no crypto adapter is added here.",
        "timestamp_gap_resolution": "Do not implement original seal_entry name with missing metadata inputs. These four functions are sufficient and honest. Future composition may introduce a separate wrapper with explicit timestamps, but this slice does not freeze a larger API, original Pydantic names, file seal/open wrapper or hiddenclock.",
        "model_access": "Returned private records expose readonly attributes within vault package; no generic public modelregistry/asdict/export. Ciphertext is expected insideK_index-encrypted JSON. Redaction reduces accidentalprinting but is not securememory or Pythonintrospection isolation.",
        "programmatic_refusals": "Invalid factory/encode input shape or bounds => fixed VaultUnavailableError('vault index operation refused'); bad expected_namespace => existing fixed InvalidNameError after input dropped. For decode, all untrusted format/model/binary/time/namespace mismatch => fixedFILE_CORRUPT. No raw validator/library messages or new exceptionclass. Programmatic oversizedindex is not mislabeled SecretTooLargeError, whose value meaning remains in seal_value.",
    },
    "read_order_and_secrecy": [
        "Future composition first calls unchanged open_payload (parseheader/authenticateindex/chooseSubkeys), then decode_index(payload,expected_namespace=configurednamespace). Codec decode must be documented as validating plaintext structure only; it cannot authenticate a rawcaller byte string.",
        "Decoder clears rawbytes/text/plainJSON/binarytokens/pairs and intermediate records before raising a fixed refusal outside parser/base64/validator exceptionhandlers. No file/log/env/clock or generic type-repr errors. Future tests inspect only ownframes, not caller-owned inputframes. Immutable decodedJSON/cipher/library copies cannot be guaranteed erased.",
        "Encoder snapshots and validates every exact-native record field into fresh native plain dictionaries/lists before json.dumps; no dataclasses.asdict/foreign Mapping/default callback. Frozen dataclasses can still be mutated by arbitrary same-process Python; this is type/serialization closure, not interpreterisolation.",
        "Codec listing/exists paths access only index metadata/ciphertext; no Secret construction, open_value, AESGCM decrypt or private-half access is in this module. Complete FileVault store/rotation/file atomicity remains later work.",
    ],
    "focused_acceptance_plan_after_root_authorization": [
        "Fresh snapshot base32 byteexact plus index_codec.py/newfocusedtests; statics3 then newmodule only A/Bx64+ARM on existing immutableimages/defaultHOME/networknone/accountmountsnone/rootrepomountnone. No82/73/39/125 or priorfoundation rerun.",
        "Candidate-independent literal empty-index and nonempty public canonicalbytegoldens (field order, ASCII,base64urlspellings), construct expectedbytes manually/stdlib only. Crossread/crosswrite only within newcodec; do not modify/import frozenwire or registeredrecords. Pin source/test/base/raw/evidence epochs.",
        "Roundtrip entries0/1/512 with reverseinputorder sorting, duplicate names reject,513reject; independently derive physicalbyte budget1048496 and encodedsealedmax87403. Beforeparse/decode spies prove oversizedbytes/base64 refuse before allocation. No made-up constant used as oracle.",
        "Reject duplicate top/nestedkeys, unknown/missing fields, wrongtop/container/scalartypes, bool/float/exponent/NaN/Infinity/hugeints, schema0/2, negative/u64overflow time; explicitly accept0/max and updated<created. Explicit timestampfactory pass-through, no clock read/default.",
        "Reject BOM/UTF8nonASCII/lonesurrogate/alternateescapes/whitespace/newline/reorderedkeys/array/numeric-0 alias and binary padding/standardalphabet/whitespace/noncanonicalpadbits/lengthmod4==1. Nonce12 boundary, sealed0/max/max+1, no invented shortcipher authcheck.",
        "Depth3valid vs4invalid before parser, quote/escape/brackets-insidestring and huge/deepmalformedinput failclosed without recursion. Required namespace accepted/mismatch/refusal with no data/nameecho. Fixederrorcontext/cause/render/captured-ownlocals canaries; private frozen/redactedrecords and exactnative guards prevent donated serializers/protocols.",
        "No entrydecrypt spy/AST/importclosure for encode/decode/listing. Small causal mutants: duplicatehook removed, unknownfields allowed, boolint accepted, canonicalcomparison removed, arrayorder omitted, base64reencodecheck removed, namespacecheck omitted, count/byte/depthlimit off-by-one, rawparsererror reraised. Each freshbaselinePASS then functionalFAIL0errors/skips; no automatic prior evidence transfer.",
    ],
    "independent_concept_note": "worker_failure_review read a short choice summary only, not this fullproposal/source. Its advice is incorporated: depth preflight before json.loads, duplicate/nonfinite/bool/unknownkeys/roundtrip closures and no raw parsererrors; no UTCordering claim. This is not a peerCLEAR or executedvalidation.",
    "not_implemented_or_adopted": "Only this JSONproposal and its reproducible builder are written. No codec/model source/tests/runtime execution, previoussuite rerun, source/contracts/frozenwire/docs/memory/git/MANIFEST/router/network/account action. Parent reviews and authorizes prototype scope next. ActualSI3 adoption remains after P4-V plus exact placement/grants/schema decisions recorded by parent; this proposal is not a userpolicy amendment.",
    "evidence_pins": evidence,
    "design_section_sha256": {k: hashlib.sha256(v.encode()).hexdigest() for k, v in sections.items()},
}
# Assert the complete schema field counts in the proposal itself; this is a
# document integrity assertion, not a codec test or a foundation rerun.
assert len(proposal["decisions"]) == 8
assert len(proposal["smallest_api"]["model_fields"]["_EntryRecord"]) == 5
for p in input_paths:
    assert sha(p) == evidence[p.relative_to(project).as_posix()]["sha256"]
out = here / "index-codec-next-scope-01a16039.json"
assert not out.exists()
out.write_bytes((json.dumps(proposal, indent=2, ensure_ascii=False) + "\n").encode())
print(out, sha(out))
