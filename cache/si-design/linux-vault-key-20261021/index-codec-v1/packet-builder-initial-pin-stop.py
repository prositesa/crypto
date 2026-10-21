"""Pin only new schema-codec evidence; accepted base32 is never rerun or edited."""
from pathlib import Path
import ast
import base64
import hashlib
import json

here = Path(__file__).resolve().parent
logical = here.parent
project = logical.parents[2]
source = here / "source"
base = logical / "entry-payload-v1/source"
sha = lambda p: hashlib.sha256(p.read_bytes()).hexdigest()
name = "src/trader_safebox/vault/index_codec.py"
tests = "tests/safebox/vault/test_index_codec.py"
pins = {p.relative_to(source).as_posix(): sha(p) for p in sorted(source.rglob("*")) if p.is_file()}
basepins = json.loads((here / "base-pins.json").read_bytes())
assert len(pins) == 34 and len(basepins) == 32
assert set(pins) - set(basepins) == {name, tests}
for relative, digest in basepins.items():
    assert pins[relative] == sha(base / relative) == digest
assert pins[name] == "24c47ac3aadab1de438ba984a36d4ed7cf93abf783a03df3249733d23174785e"
assert pins[tests] == "34a1dd2faf0edc9404484b5f4a5b00041af59b3caaef2393bfc9c117243929c1"
old = here / "runs/run0001/source" / name
assert sha(old) == "e8c23a4a88325a66ff33ba7eccda33dcedeeedefa7afcbdbb1d1a8f2b937a448a"
assert old.read_bytes().replace(b"_CodecRefusal", b"_CodecRefusalError") == (source / name).read_bytes()
reuse = {
    "base32": "Every accepted entry82/base32 source/test/config byte exact. New index_codec.py and test_index_codec.py only. No old foundation or runtime rerun.",
    "base_source_pins": basepins,
    "initial_draft_source": sha(old),
    "initial_static_red": "run0001: source-only N818 exception suffix; test file was a placeholder. Final source is raw-byte exact after closed private exception identifier rename _CodecRefusal->_CodecRefusalError. No behavior change claimed from that staticfix.",
    "test_static_red": "run0002: new test parametrization-name tuples, tuple fixture slots, test raises-block form and strict-mypy module-export access fixed; no source change. No old RED relabeled or carried forward as GREEN.",
}
(here / "reuse-proof.json").write_bytes((json.dumps(reuse, indent=2) + "\n").encode())
runtime = []
for number in [3, 4, 5]:
    folder = here / "runs" / ("run" + str(number).zfill(4))
    r = json.loads((folder / "receipt.json").read_bytes())
    assert r["source_before"] == r["source_after"] == pins
    for row in r["results"]:
        assert row["exit"] == 0
        for stream in ("stdout", "stderr"):
            assert sha(folder / (row["label"] + "." + stream + ".txt")) == row[stream + "_sha256"]
        p = row["proof"]
        assert p["source_pins"] == pins and p["uid"] == 1000 and p["home"] == "/home/tester"
        if p["kind"] == "pytest":
            assert p["cases"] == 171 and p["errors"] == p["failures"] == p["skips"] == 0
            assert p["cases_by_file"] == {"test_index_codec.py": 171}
        else:
            assert len(p["tools"]) == 3 and all(t["exit"] == 0 for t in p["tools"])
    runtime.append({"path": (folder / "receipt.json").relative_to(here).as_posix(), "sha256": sha(folder / "receipt.json"), "platform": r["platform_requested"], "results": [{"label": row["label"], "exit": row["exit"], "cases": row["proof"].get("cases")} for row in r["results"]]})

mutation = here / "mutation-run0001"
m = json.loads((mutation / "receipt.json").read_bytes())
assert m["exit"] == 0 and m["source_before"] == m["source_after"] == pins
rows = m["proof"]["rows"]
assert len(rows) == 14
for row in rows:
    assert row["errors"] == row["skips"] == 0
    if row["id"] == "BASELINE":
        assert row["cases"] == 13 and row["failures"] == row["exit"] == 0
    else:
        assert row["cases"] == row["failures"] == row["exit"] == 1
    for stream in ("stdout", "stderr"):
        raw = base64.b64decode(row[stream + "_b64"], validate=True)
        assert hashlib.sha256(raw).hexdigest() == row[stream + "_sha256"] == sha(mutation / (row["id"] + "." + stream + ".txt"))

tree = ast.parse((source / tests).read_bytes())
literals = {}
for node in tree.body:
    if isinstance(node, ast.Assign) and len(node.targets) == 1 and isinstance(node.targets[0], ast.Name) and node.targets[0].id in {"EMPTY", "LITERAL"}:
        literals[node.targets[0].id] = ast.literal_eval(node.value)
assert literals["EMPTY"] == b'{"entries":[],"namespace":"trader","schema":1}'
assert json.loads(literals["LITERAL"])["entries"][0]["sealed"] == "-__-"
goldens = {key: {"bytes": len(value), "sha256": hashlib.sha256(value).hexdigest(), "ascii": value.decode("ascii")} for key, value in literals.items()}
history = []
for number in [1, 2]:
    p = here / "runs" / ("run" + str(number).zfill(4)) / "receipt.json"
    r = json.loads(p.read_bytes())
    assert any(row["exit"] != 0 for row in r["results"])
    for row in r["results"]:
        for stream in ("stdout", "stderr"):
            assert sha(p.parent / (row["label"] + "." + stream + ".txt")) == row[stream + "_sha256"]
    history.append({"path": p.relative_to(here).as_posix(), "sha256": sha(p), "status": "Historical staticRED with source/test snapshot preserved. Not final acceptance."})

scope = logical / "index-codec-root-scope-01a16039.json"
proposal = logical / "index-codec-next-scope-01a16039.json"
assert sha(scope) == "f24e1f14ac972ff336a65576abd24f2298f5b20d186eb17fdbad40f309b06f86"
assert sha(proposal) == "1fec58efd07ded6be20092b489c31030fb47c907ef420d1f1398c392f08bc85a"
inputs = [scope, proposal, logical / "entry-payload-v1/packet.json", logical / "entry-payload-v1/root-review-01a16039.json", project / ".cache/linux-design/result.json", project / "src/trader_safebox/wire.py", project / "src/trader_domain/canonical_json.py", project / "tests/safebox/frozen/test_boundary.py"]
external = {p.relative_to(project).as_posix(): {"sha256": sha(p), "bytes": p.stat().st_size} for p in inputs}
evidence = {p.relative_to(here).as_posix(): {"sha256": sha(p), "bytes": p.stat().st_size} for p in sorted(here.rglob("*")) if p.is_file() and p.name != "packet.json"}
packet = {
    "status": "CACHE_ONLY_INDEX_CODEC_171_FOCUSED_GREEN_PENDING_INDEPENDENT_ROOT_REVIEW",
    "source": name, "tests": tests, "source_pins": pins,
    "scope": "Accepted base32 raw exact; only schema-specific stdlib index_codec.py and focused test_index_codec.py added. No actual source/docs/memory/git/contracts/grants/wire/MANIFEST/router/account/network/mail action or priorfoundation rerun.",
    "runtime": runtime, "history": history,
    "apis": ["make_record(name,nonce,sealed,*,created_utc_ns,updated_utc_ns)->_EntryRecord", "make_index(namespace,entries:tuple[_EntryRecord,...])->_VaultIndex", "encode_index(index)->bytes", "decode_index(data,*,expected_namespace)->_VaultIndex"],
    "contract": {
        "models": "Exact-native private frozen slots _EntryRecord(name,created_utc_ns,updated_utc_ns,nonce,sealed) and _VaultIndex(namespace,entries). Native guarded constructors/factories plus revalidation/captured fields at encode; no bool/subclass/foreignprotocol coercion. Immutable sorted tuple. Redacted repr/str/format; copy/pickle refused. No Pydantic, generic dataclass/asdict serializer or registeredwire type.",
        "bytes": "Schema1 JSON: top exactly entries/namespace/schema; record exactly created_utc_ns/name/nonce/sealed/updated_utc_ns. Existing canonical sortedkeys/compact ',' ':'/ASCII/allow_nanFalse conventions, no newline. Entryarray name-sorted; reader exact encode(model)==original. Duplicate objectkeys/names, unknown/missing fields and alternate spellings refuse.",
        "binary": "RFC4648 URL-safe unpaddedbase64 exactASCII alphabet; strict validate + reencode equality catches unusedpadbits. Nonce exactly12 bytes/16chars; sealed0..65552 decoded and derived<=87403 encoded checked beforedecode. No extra shortcipherminimum or private-tag validity claim; arbitrary public synthetic ciphertext accepted structurally.",
        "time": "Explicit native unsigned64 inclusive0/max timestamps; both endpoints and updated<created accepted. No clockread/coercion/ordering/minimumtime or new UTCpolicy. Future store/rotation timestamp composition defaults remain unimplemented.",
        "namespace_and_errors": "Configured expected_namespace mandatory and validated. Canonical/model namespace equality before decode returns; badnamespace parameter fixed InvalidNameError, any badindex/schema/authenticatedcontext mismatch fixedFILE_CORRUPT. Programmatic factory/encode shape/bounds fixedVaultUnavailableError. No new errorclass/state or KEY_WRONG/FORMAT_UNSUPPORTED inference; unchanged headerparser still owns format errors.",
        "depth": "Graph-derived maxcontainerdepth3 checked by linear quote/escape-aware scan BEFOREjson.loads. No copied genericwire32 threshold. Closed parser hooks reject fractions/exponents/nonfinite/duplicatekeys; unsigned64 integer tokenlength20/maxtext guards before nativeint allocation. Hook refusal payloadlocals cleared, fixed outer errors outside foreign handlers.",
        "physical_preflight": "Budget1048496=1048576-64-16. Capture/validate all native fields before exact canonical-size arithmetic; validated ASCII alphabets guarantee no metadata escaping. Sum literal structural punctuation, native metadata lengths, small u64 decimal digit lengths and (4*n+2)//3 unpaddedbase64 lengths plus arraycommas. Refuse overbudget BEFORE _plain_index, any binaryencoding or json.dumps. No stricter inventedcap; independently enforce0..512 entries. Encoding length must also equal preflight result.",
        "privacy": "Factory/encode/decode finally delete inputparams and clear held model/text/JSON/cipher/candidate references before safe raises. Own-frame tests cover all4 APIs plus namespace and foreignparser/base64/serializer failures; parserhook frames drop token/pairs/result on direct refusal. No raw parsertext/blob in repr/error/context/cause. No guarantee of erasing caller/immutable/interpreter copies or isolating arbitrary same-process Python.",
    },
    "independent_goldens": goldens,
    "before_allocation_evidence": {"exact_boundary": "Independent stdlib serialization with11 sealed65552 and last64435 yields exactly1048496 bytes and matches candidate bytes. Last64436 yields exactly1048497 and is refused BEFOREbase64/JSON output. Publiczero fixtures, no candidate size/constants oracle.", "aggregate": "512 max-size records sharing one publicnativecipherbuffer are refused before ANYbase64 or JSONoutput calls, avoiding512*87403 construction. Models snapshot immutable references only.", "decode": "Oversizedinputbytes and depth4/10000 preflight stop beforejson.loads; encodedsealed87404 stops before b64decode allocation (only valid boundednonce is decoded)."},
    "mutations": {"path": "mutation-run0001/receipt.json", "sha256": sha(mutation / "receipt.json"), "baseline": "13 selectedcontrols PASS", "result": "13/13 new mutants produce one functionalFAIL each,0errors/skips. Exact final production/test pins imported in private Linuxscratch. No old mutation evidence transferred.", "ids": [r["id"] for r in rows[1:]], "defense_note": "Duplicatehook mutant is killed by a direct closed-hook/locals control; full byte roundtrip provides independent publicdecode rejection too. No claim that redundant private base64 reencode or unknownfield guards alone bypass public roundtrip when removed."},
    "policy_and_completion_limits": [
        "All8 formerly opencodec choices are root-approved implementation defaults for this cacheprototype; not recorded user answers or falsely quoted original literalfileformat text.",
        "Structure validation alone does not authenticate. Future callers MUST authenticate via unchanged envelope before decode and use configured namespace. names/exists decode only index; codec contains no AEAD/Secret/private-entry decrypt, signing or runtime grant.",
        "ActualSI3 adoption waits P4-V and parent exact placement/import/grant reconciliation. No frozenwire/mirror/golden/RECORD_TYPES edits or imports. No new dependency or boundary widening.",
        "FileVault seal/open wrappers, durable permissions/flock/atomic writes/generation/rotation/root FIFO/runtime/containerchecks and mandatorymail/outside-router heartbeat remain incomplete. Existing accepted source/envelope/entry APIs unchanged.",
    ],
    "next": "Parent independently reviews exact source24c/test34a/base32, four raw171/static3, literalgoldens, preallocation boundaries/ownlocals and thirteen causalcontrols. Any concrete issue receives a separate preservedepoch; no automatic actualadoption or new productcompletion claim.",
    "external_pins": external, "evidence_pins": evidence,
}
out = here / "packet.json"
assert not out.exists()
out.write_bytes((json.dumps(packet, indent=2, ensure_ascii=False) + "\n").encode())
print(out, sha(out), len(evidence))
