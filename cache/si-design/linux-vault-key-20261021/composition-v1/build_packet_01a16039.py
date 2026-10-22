"""Pin new composition duties only; all base34 bytes and historical epochs stay."""
from pathlib import Path
import ast
import base64
import copy
import hashlib
import json

here = Path(__file__).resolve().parent
logical = here.parent
project = logical.parents[2]
source = here / "source"
sha = lambda p: hashlib.sha256(p.read_bytes()).hexdigest()
name = "src/trader_safebox/vault/composition.py"
tests = "tests/safebox/vault/test_composition.py"
pins = {p.relative_to(source).as_posix(): sha(p) for p in sorted(source.rglob("*")) if p.is_file()}
basepins = json.loads((here / "base-pins.json").read_bytes())
assert len(pins) == 36 and len(basepins) == 34
assert set(pins) - set(basepins) == {name, tests}
for relative, digest in basepins.items():
    assert pins[relative] == sha(logical / "index-codec-v1/source" / relative) == digest
assert pins[name] == "b0f6b910d44c6a8d5b5796dc650b8ae71f8afc3f12987b91fbe5f46dc150660a"
assert pins[tests] == "5f0c4d5479b1d7813cffb829db2ae25d3a983cf71307ed63afb6e1099b4419f8"
oldtest = here / "runs/run0005/source" / tests
assert sha(here / "runs/run0005/source" / name) == pins[name]
oldtree, newtree = ast.parse(oldtest.read_bytes()), ast.parse((source / tests).read_bytes())
oldhelper = next(n for n in oldtree.body if isinstance(n, ast.FunctionDef) and n.name == "assert_private")
newhelper = next(n for n in newtree.body if isinstance(n, ast.FunctionDef) and n.name == "assert_private")
oldguard = next(n for n in ast.walk(oldhelper) if isinstance(n, ast.Assert) and isinstance(n.test, ast.UnaryOp) and isinstance(n.test.operand, ast.BinOp))

class RestoreOracleGuard(ast.NodeTransformer):
    def visit_For(self, node):
        if isinstance(node.target, ast.Name) and node.target.id == "parameter":
            assert len(node.body) == 1 and isinstance(node.body[0], ast.Assert)
            test = node.body[0].test
            assert isinstance(test, ast.Compare) and isinstance(test.ops[0], ast.Is)
            assert isinstance(test.comparators[0], ast.Constant) and test.comparators[0].value is None
            return copy.deepcopy(oldguard)
        return self.generic_visit(node)

restored = RestoreOracleGuard().visit(copy.deepcopy(newhelper))
assert ast.dump(restored, include_attributes=False) == ast.dump(oldhelper, include_attributes=False)
newtree.body[newtree.body.index(newhelper)] = oldhelper
assert ast.dump(newtree, include_attributes=False) == ast.dump(oldtree, include_attributes=False)
reuse = {
    "base34": "Every final independently reviewed codec/base34 source/test/config byte exact; composition.py and test_composition.py only added. No old171/82/73 or priorfoundation suite rerun.",
    "base_source_pins": basepins,
    "test_oracle_correction": "All133 original case/function/helper/module ASTs exact except one assert_private guard. Restoring the new parameter-name loop's identityNone assertion to the former name-absence assert restores complete helper/module AST exactly. Grant permits removed OR None. Former guard wrongly treated open_index_file outputlocal index=None as a retained callerinput; no source bug/reduction in retained-reference rejection.",
    "old_red_test": sha(oldtest), "new_test": pins[tests], "production_unchanged_after_early_root_read": pins[name],
    "causal_check": "C09 omits payload cleanup and final oracle fails at retained nonNone payload. C10 also catches real foreigncontext retention. Corrected helper did not permit live sensitive references.",
}
(here / "reuse-proof.json").write_bytes((json.dumps(reuse, indent=2) + "\n").encode())

def verify_raw(folder, receipt):
    for row in receipt["results"]:
        for stream in ("stdout", "stderr"):
            assert sha(folder / (row["label"] + "." + stream + ".txt")) == row[stream + "_sha256"]

runtime = []
for number in [6, 7, 8]:
    folder = here / "runs" / ("run" + str(number).zfill(4))
    r = json.loads((folder / "receipt.json").read_bytes())
    assert r["source_before"] == r["source_after"] == pins
    verify_raw(folder, r)
    for row in r["results"]:
        assert row["exit"] == 0
        p = row["proof"]
        assert p["source_pins"] == pins and p["uid"] == 1000 and p["home"] == "/home/tester"
        if p["kind"] == "pytest":
            assert p["cases"] == 133 and p["errors"] == p["failures"] == p["skips"] == 0
            assert p["cases_by_file"] == {"test_composition.py": 133}
        else:
            assert len(p["tools"]) == 3 and all(t["exit"] == 0 for t in p["tools"])
    runtime.append({"path": (folder / "receipt.json").relative_to(here).as_posix(), "sha256": sha(folder / "receipt.json"), "platform": r["platform_requested"], "results": [{"label": row["label"], "exit": row["exit"], "cases": row["proof"].get("cases")} for row in r["results"]]})
history = []
for number in [1, 2, 3, 4, 5]:
    folder = here / "runs" / ("run" + str(number).zfill(4))
    r = json.loads((folder / "receipt.json").read_bytes())
    assert r["source_before"] == r["source_after"]
    verify_raw(folder, r)
    status = "Historical staticGREEN preceding old-oracle testepoch" if number == 4 else ("Historical A/B133 RED oracle; source already finalb0f" if number == 5 else "Historical staticRED source/test correction epoch")
    if number != 4:
        assert any(row["exit"] != 0 for row in r["results"])
    history.append({"path": (folder / "receipt.json").relative_to(here).as_posix(), "sha256": sha(folder / "receipt.json"), "status": status, "source": r["source_before"][name], "test": r["source_before"][tests]})

mutation = here / "mutation-run0001"
m = json.loads((mutation / "receipt.json").read_bytes())
plan = json.loads((mutation / "plan.json").read_bytes())
assert m["exit"] == 0 and m["source_before"] == m["source_after"] == pins
rows = m["proof"]["rows"]
assert len(rows) == 14
for row in rows:
    assert row["errors"] == row["skips"] == 0
    if row["id"] == "BASELINE":
        assert row["cases"] == len(plan["baseline_tests"]) and row["failures"] == row["exit"] == 0
    else:
        assert row["cases"] == row["failures"] == row["exit"] == 1
    for stream in ("stdout", "stderr"):
        raw = base64.b64decode(row[stream + "_b64"], validate=True)
        assert hashlib.sha256(raw).hexdigest() == row[stream + "_sha256"] == sha(mutation / (row["id"] + "." + stream + ".txt"))
golden = here / "literal-golden-run0002"
g = json.loads((golden / "receipt.json").read_bytes())
assert g["exit"] == 0 and g["candidate_import"] is False
for stream in ("stdout", "stderr"):
    assert sha(golden / (stream + ".txt")) == g[stream + "_sha256"]
assert g["result"]["sealed_bytes"] == 126 and g["result"]["plaintext_bytes"] == 46
assert g["result"]["sealed_sha256"] == "63acc27d0efc16f034405a4e37ec0b10d35adf7510fff0d112c69b8c7c536903"
testtree = ast.parse((source / tests).read_bytes())
literal = next(ast.literal_eval(n.value.args[0]) for n in testtree.body if isinstance(n, ast.Assign) and any(isinstance(t, ast.Name) and t.id == "GOLDEN" for t in n.targets))
assert bytes.fromhex(literal) == bytes.fromhex(g["result"]["sealed_hex"])

scope = logical / "composition-root-scope-01a16039.json"
assert sha(scope) == "523b043d9ea54696222ccdfb119733dc3d06478483b6b98295152d7eafda1310"
inputs = [scope, logical / "composition-next-scope-01a16039.json", logical / "index-codec-v1/packet.json", logical / "index-codec-v1/root-review-01a16039.json", logical / "index-codec-v1/index-codec-peer-review-worker-01a16039.json", project / ".cache/linux-design/result.json"]
external = {p.relative_to(project).as_posix(): {"sha256": sha(p), "bytes": p.stat().st_size} for p in inputs}
evidence = {p.relative_to(here).as_posix(): {"sha256": sha(p), "bytes": p.stat().st_size} for p in sorted(here.rglob("*")) if p.is_file() and p.name != "packet.json"}
packet = {
    "status": "CACHE_ONLY_BYTES_COMPOSITION_133_FOCUSED_GREEN_PENDING_INDEPENDENT_ROOT_REVIEW",
    "source": name, "tests": tests, "source_pins": pins, "runtime": runtime, "history": history,
    "scope": "Four reviewed wrappers only. Accepted base34 raw exact, composition.py/newtest added. No actual source/docs/memory/git/contracts/grants/wire/MANIFEST/router/account/network/mail action or oldsuite rerun.",
    "api": ["seal_index_file(subkeys,index,generation,written_utc_ns,nonce_source,*,expected_namespace)->bytes", "open_index_file(data,candidates,*,expected_namespace)->(VaultHeader,_VaultIndex,selectedSubkeys)", "seal_entry_record(subkeys,namespace,name,Secret,nonce_source,*,created_utc_ns,updated_utc_ns)->_EntryRecord", "open_entry_record(subkeys,namespace,record)->new caller-ownedSecret"],
    "new_duties": {
        "file_seal": "Native context/key/generation/time checks plus detached captured native index/keyholders; contextmatches captured namespace before encoding/nonce. Encode once with unchanged exact-size preflight, then envelope once. No postcallback caller model reread, new rawkey derivation, nonce retry or output fallback.",
        "file_open": "Unchanged open_payload FIRST exactlyonce; original data shape/physical/exactlength then headerformat then candidate/key/auth precedence preserved even with invalid expectednamespace. Only after auth decode_index once with mandatory configurednamespace. Return validated index, originalheader and selectedcandidate identity. No raw indexplaintext return or entrydecrypt/Secret construction while opening/listing index.",
        "record_seal": "Explicit native timestamps and user name/namespace validated before value operation or nonce. Delegate the sole private mutable snapshot to unchanged seal_value; wrapper has no reveal/view/copy/wipe. Capture returned nonce/sealed and explicit immutable metadata in make_record. CallerSecret preserved unless its own callbackwipes it. Metadata timestamps authenticated only by wholefile index, not entryAAD alone.",
        "record_open": "Capture native stored record fields before valueopen; malformed stored name/time/cipher shape=>FILE_CORRUPT. Configurednamespace remains explicit. One open_value returns a new callerownedSecret. Wrong privatecontext/cipher/key=>FILE_CORRUPT, no keyrouting/header inference.",
        "closed_stages": "Exact exceptionclass+stage table, not isinstance or error text. FILE_OPEN permits corrupt/format/missing/wrong; INDEX_OPEN permits name/corrupt; explicit NAMES permits name; VALUE_SEAL permits size/wiped; VALUE_OPEN permits corrupt. Expected genericUnavailable and every other ordinary error map to fresh fixed compositionUnavailable. Unrelated stage key/header/size/name exceptions cannot impersonate another reason.",
        "privacy": "Finally deletes inputs and clears held model/key/index/header/selected/payload/recordfield/sealed refs before fresh fixed refusal outside foreignhandlers. Ownframe tests cover validations/stages/context/cause/rendering; absent OR identityNone references are safe. No raw plaintext snapshot owned by wrapper, logging/I/O/clock/crypto implementation or callerSecret consumption.",
    },
    "golden": {"path": "literal-golden-run0002/receipt.json", "sha256": sha(golden / "receipt.json"), "bytes": 126, "sha256_bytes": g["result"]["sealed_sha256"], "oracle": "Candidate-independent stdlibHMAC HKDF extract/expand, manualheaderoffsets, literal46byte empty canonicalindex, public master(range32)/nonce(range12)/gen7/time11. Same pinned50.0.2 AESGCM backend explicitly NOT a secondAES implementation.", "historical_builder_stop": "literal-golden-run0001 preserved: host nonraw triplequote interpreted header byte escapes, causing ValueError embeddednull BEFOREcontainer launch. Fixed raw-source builder in run0002; no candidate/source change or failedruntime relabeled."},
    "mutations": {"path": "mutation-run0001/receipt.json", "sha256": sha(mutation / "receipt.json"), "baseline_count": len(plan["baseline_tests"]), "result": "13 new causal mutations, each exactly1functionalFAIL/0errors/skips against fresh final production/test pins. No prior mutation evidence transferred.", "ids": [r["id"] for r in rows[1:]], "duties": "Schema/context bypass, parserprecedence, metadata-before-nonce, codec preflight bypass, accidental privateopen during indexopen, storedname routing, stage reasonforgery, ownpayload retention, foreigncontext, selectedkey identity, explicitmetadata substitution and callerSecret consumption. No claim that redundant wrappercapture alone bypasses deeper primitive capture."},
    "epoch_notes": "Productionb0f unchanged since root earlyread. StaticRED1/2 were private-member access/importstyle/typeannotation/namehelper fixes before rootread; staticRED3 was newtesttyping/style. Old133 A/B RED5 exposed helper namecollision with cleared outputlocal index=None; final helper accepts only absent/None as grant allows. Complete remaining test AST exact, source unchanged, C09 proves retainednonnull payload still fails. New final133 gets fresh all4legs/statics3/mutants13; old evidence retained separately.",
    "limits": ["Only bytes/model composition, no FileVault/IO/atomiccommit/permissions/flock/rotation/state/signing authority or runtime.", "No hostclock/randomness fallback/nonce cache/uniqueness/deadline or new threshold. All explicit u64 endpoints/backsteps inherited.", "Immutable/library/caller copies cannot be guaranteed erased; detached holders do not isolate arbitrary same-process Python/privategraph mutation. Public wrapper privacy excludes callerframes and private generated dataclass init.", "ActualSI3 remains after P4-V plus root placement/import/grant reconciliation. No oldwire/contracts/dependencies or acceptedfoundation bytes changed. Fullvault/runtime/container/mail/outside-router heartbeat remain incomplete."],
    "next": "Parent independently reviews finalb0f/test5f0c/36candidate/base34, four raw133/statics3, golden126, oracle-only AST correction/history and thirteen causalcontrols. Root alone owns later actual adoption; no completion or deployment implied.",
    "external_pins": external, "evidence_pins": evidence,
}
out = here / "packet.json"
assert not out.exists()
out.write_bytes((json.dumps(packet, indent=2, ensure_ascii=False) + "\n").encode())
print(out, sha(out), len(evidence))
