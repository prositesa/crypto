"""Pin entry-only final82 evidence, retaining all earlier80 and static RED epochs."""
from pathlib import Path
import ast
import base64
import hashlib
import json

here = Path(__file__).resolve().parent
logical = here.parent
source = here / "source"
base = logical / "authenticated-payload-v1/nonce-callback-v2/source"
sha = lambda p: hashlib.sha256(p.read_bytes()).hexdigest()
relative_source = "src/trader_safebox/vault/entry_payload.py"
relative_test = "tests/safebox/vault/test_entry_payload.py"
pins = {p.relative_to(source).as_posix(): sha(p) for p in sorted(source.rglob("*")) if p.is_file()}
basepins = json.loads((here / "base-pins.json").read_bytes())
assert len(pins) == 32 and len(basepins) == 30
assert set(pins) - set(basepins) == {relative_source, relative_test}
for name, digest in basepins.items():
    assert pins[name] == sha(base / name) == digest
assert pins[relative_source] == "1e4cebfc2fff2d00b84ca18da30ce8e0726b82406071aabea38b9ca35836176e"
assert pins[relative_test] == "811df09ab8b7509a66078f9afda081b593eef85d185a1f376e0a1d6793b0a74e"

# Mutation controls ran before the two new captured-locals cases. Preserve that
# exact epoch; prove full AST reuse rather than pretending they ran newer code.
oldtest = here / "mutation-run0001/source" / relative_test
assert sha(oldtest) == "0c19665da3776cd47dad046bfaf02059d68eeae6df44154bd284d29b9020179c"
oldtree = ast.parse(oldtest.read_bytes())
newtree = ast.parse((source / relative_test).read_bytes())
newfunction = "test_refusal_traceback_own_frames_clear_sensitive_locals"
added = [n for n in newtree.body if isinstance(n, ast.FunctionDef) and n.name == newfunction]
assert len(added) == 1
newtree.body = [n for n in newtree.body if n not in added]
assert ast.dump(newtree, include_attributes=False) == ast.dump(oldtree, include_attributes=False)
reuse = {
    "base30": "Every prior accepted source/test/config byte is exact; only entry_payload.py and test_entry_payload.py added.",
    "base_source_pins": basepins,
    "old80_test_epoch": sha(oldtest),
    "final82_test_epoch": pins[relative_test],
    "whole_test_ast": "Exactly one parameterized function (nonce, crypto) added; whole remaining module AST exact, including all80 old cases and mutation-control functions/imports/helpers/fixtures.",
    "final_source": pins[relative_source],
    "mutants": "Ten new causal controls used final production source and preceding80 test snapshot. They do not claim to execute final82 captured-locals assertions. The tested control ASTs are exact in final82.",
}
(here / "reuse-proof.json").write_bytes((json.dumps(reuse, indent=2) + "\n").encode())

def checked_run(number, count, final):
    folder = here / "runs" / ("run" + str(number).zfill(4))
    r = json.loads((folder / "receipt.json").read_bytes())
    assert r["source_before"] == r["source_after"]
    if final:
        assert r["source_before"] == pins
    else:
        assert r["source_before"][relative_source] == pins[relative_source]
        assert r["source_before"][relative_test] == sha(oldtest)
    for row in r["results"]:
        assert row["exit"] == 0
        for stream in ("stdout", "stderr"):
            assert sha(folder / (row["label"] + "." + stream + ".txt")) == row[stream + "_sha256"]
        p = row["proof"]
        assert p["uid"] == 1000 and p["home"] == "/home/tester"
        if count:
            assert p["cases"] == count and p["errors"] == p["failures"] == p["skips"] == 0
            assert p["cases_by_file"] == {"test_entry_payload.py": count}
        else:
            assert len(p["tools"]) == 3 and all(t["exit"] == 0 for t in p["tools"])
    return {"path": (folder / "receipt.json").relative_to(here).as_posix(), "sha256": sha(folder / "receipt.json"), "platform": r["platform_requested"], "test_epoch": "final82" if final else "preceding80", "results": [{"label": row["label"], "exit": row["exit"], "cases": row["proof"].get("cases")} for row in r["results"]]}

finalruns = [checked_run(7, None, True), checked_run(8, 82, True), checked_run(9, 82, True)]
oldruns = [checked_run(3, None, False), checked_run(4, 80, False), checked_run(5, 80, False)]
m = here / "mutation-run0001"
mut = json.loads((m / "receipt.json").read_bytes())
assert mut["exit"] == 0 and mut["source_before"] == mut["source_after"]
assert mut["source_before"][relative_source] == pins[relative_source]
assert mut["source_before"][relative_test] == sha(oldtest)
rows = mut["proof"]["rows"]
assert len(rows) == 11
for row in rows:
    assert row["errors"] == row["skips"] == 0
    if row["id"] == "BASELINE":
        assert row["cases"] == 6 and row["failures"] == row["exit"] == 0
    else:
        assert row["cases"] == row["failures"] == row["exit"] == 1
    for stream in ("stdout", "stderr"):
        raw = base64.b64decode(row[stream + "_b64"], validate=True)
        assert hashlib.sha256(raw).hexdigest() == row[stream + "_sha256"] == sha(m / (row["id"] + "." + stream + ".txt"))
g = json.loads((here / "literal-golden-run0001/receipt.json").read_bytes())
for stream in ("stdout", "stderr"):
    assert sha(here / ("literal-golden-run0001/" + stream + ".txt")) == g[stream + "_sha256"]
history = []
for number in [1, 2, 6]:
    p = here / "runs" / ("run" + str(number).zfill(4)) / "receipt.json"
    r = json.loads(p.read_bytes())
    assert any(row["exit"] != 0 for row in r["results"])
    history.append({"path": p.relative_to(here).as_posix(), "sha256": sha(p), "status": "Static RED retained with exact own source/test snapshot; not transferred to final82."})

proposal = logical / "index-entry-next-scope-01a16039.json"
root_scope = logical / "entry-payload-root-scope-01a16039.json"
assert sha(root_scope) == "39feba467aa4c38e7b1e684e892b023ce1b133b0de84c1463b72be80537f3b25"
external = [proposal, root_scope, logical / "authenticated-payload-v1/nonce-callback-v2/packet.json", logical / "authenticated-payload-v1/nonce-callback-v2/root-review-01a16039.json", logical / "../.." / "linux-design/result.json"]
externalpins = [{"path": str(p.relative_to(logical)).replace("\\", "/"), "sha256": sha(p)} for p in external]
evidence = {p.relative_to(here).as_posix(): {"sha256": sha(p), "bytes": p.stat().st_size} for p in sorted(here.rglob("*")) if p.is_file() and p.name != "packet.json"}
packet = {
    "status": "CACHE_ONLY_ENTRY_PRIMITIVE_FINAL82_FOCUSED_GREEN_PENDING_ROOT_INDEPENDENT_REVIEW",
    "source": relative_source, "tests": relative_test, "source_pins": pins,
    "scope": "Only SealedValue(nonce,sealed), seal_value and open_value. Accepted base30 byte exact, two files added. No actual source/docs/memory/git/MANIFEST/router/account/mail action.",
    "runtime": finalruns, "preceding80_runtime": oldruns, "static_red_history": history,
    "contract": {
        "AAD": "Literal b'trader-vault/1/entry\\0' +16byte key_id+native validated ASCII namespace+b'\\0'+native validated ASCII entry name. Existing validators unchanged (namespace3..64, name2..41), existing K_entry nativeAESGCM, never K_index.",
        "seal": "Exact nativeSecret with real view.nbytes1..65536. Copy to private native mutablebytearray and release borrowed view before external nonce callback. Capture key-id/native entryAEAD/AAD before callback; no callback reread/donation. Call source exactlyonce12; exactnativebytes12 required. All postallocation success/refusal paths wipe private snapshot; callerSecret stays caller-owned and may be wiped during callback while original selected plaintext is sealed.",
        "open": "Exact nativeSealedValue fields; nativebytesnonce12 and sealed<=65552 checked before decrypt. Derived65536+16 bound, no additional parser minimum. InvalidTag/wrongcontext/malformedcipher/invalidsuccessfulempty-or-oversized/non-nativeplaintext => fixedFILE_CORRUPT. Return only newly caller-ownedSecret, no public rawplaintext API.",
        "errors": "FixedInvalidNameError for input names, SecretTooLargeError for oversizeseal, SecretWipedError for wipedcallerSecret; closed FILE_CORRUPT for cipher/authentication refusals. Callback/othercrypto/shape refused with fixedVaultUnavailableError; callback cannot impersonate input-stage exceptions. Foreign exception context/cause cleared before final refusal.",
        "privacy": "Held-reference snapshot wipe on success and every postallocation nonce/crypto refusal; explicit captured seal_value locals checked after nonce/crypto refusal: sensitive params removed, key/AAD/AEAD/cipher/snapshot refsNone. Own _refuse frame contains only closed reason. No caller/test frames audited. No Secret.reveal, I/O, JSON, clock, environment, logging or trader* imports.",
        "limits": "Best-effort owned mutable snapshot wiping only. AESGCM/library/interpreter immutable copies and immutable plaintext returned by decrypt cannot be guaranteed erased. Captured references prevent callback field donation, not arbitrary same-process Python frame introspection or isolation. No nonce uniqueness/reuse policy, securememory claim, index/EntryRecord/schema/timestamp/storage/runtime claim.",
    },
    "golden": {"path": "literal-golden-run0001/receipt.json", "sha256": sha(here / "literal-golden-run0001/receipt.json"), "construction": "Candidate-free stdlibHMAC extract/expand with public bytes(range32), exact entry/key-id domains and independently concatenatedAAD; public19byte plaintext and nonce(range12). Literal35byte cipher/tag in test. AESGCM uses the same pinned50.0.2 backend, NOT second independentAES implementation."},
    "mutation_controls": {"path": "mutation-run0001/receipt.json", "sha256": sha(m / "receipt.json"), "baseline": "6 selected controls PASS", "results": "10/10 one causal functionalFAIL each, zero errors/skips; fresh imported final production source1e4 with prior80 testepoch. All tested functions/helpers and whole module except newlocals function AST exact in final82.", "ids": [r["id"] for r in rows[1:]], "not_claimed": "No final82-local-assertions runtime claim for old80 mutations; final82 A/Bx64+ARM prove newlocals separately. No old foundation/mutant routine rerun or automatic evidence transfer."},
    "unresolved_index_decisions": ["Pydantic/TW2 conflict", "binary nonce/sealed JSON representation", "canonical bytes and array ordering", "duplicate and unknown-field rules", "timestamp API gap", "expected namespace binding layer", "unknown index-schema error taxonomy", "schema depth/size bounds"],
    "remaining": ["Parent independent review of this exact source/test/base/evidence packet.", "Actual placement/import/grant reconciliation remains required before adoption; cache split does not amend userpolicy or SI3 grants.", "VaultIndex/EntryRecord encoding/API; authenticated wholefile integration; permissions/flock/atomic writes/rotation/root FIFO/container lifecycle/fullSI3; mandatorymail/outside-router heartbeat remain incomplete."],
    "external_pins": externalpins, "evidence_pins": evidence,
}
out = here / "packet.json"
assert not out.exists()
out.write_bytes((json.dumps(packet, indent=2, ensure_ascii=False) + "\n").encode())
print(out, sha(out), len(evidence))
