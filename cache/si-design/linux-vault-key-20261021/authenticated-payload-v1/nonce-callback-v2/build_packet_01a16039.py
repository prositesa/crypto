"""Pin the corrected opaque primitive and fresh focused evidence, cache only."""
from pathlib import Path
import ast
import base64
import copy
import hashlib
import json

here = Path(__file__).resolve().parent
previous = here.parent
logical = previous.parent
base = logical / "subkeys-v1/source"
source = here / "source"
sha = lambda p: hashlib.sha256(p.read_bytes()).hexdigest()
pins = {p.relative_to(source).as_posix(): sha(p) for p in sorted(source.rglob("*")) if p.is_file()}
basepins = json.loads((here / "base-pins.json").read_bytes())
assert len(pins) == 30 and len(basepins) == 28
changed = [n for n, h in basepins.items() if pins[n] != h]
assert changed == ["src/trader_safebox/vault/errors.py"]
for n, h in basepins.items():
    assert sha(base / n) == h
    if n not in changed:
        assert sha(source / n) == h
old_errors = ast.parse((base / changed[0]).read_bytes())
new_errors = ast.parse((source / changed[0]).read_bytes())
assert ast.dump(ast.Module(body=new_errors.body[:-2], type_ignores=[]), include_attributes=False) == ast.dump(old_errors, include_attributes=False)
assert [n.name for n in new_errors.body[-2:]] == ["VaultKeyMissingError", "VaultKeyWrongError"]
name = "src/trader_safebox/vault/envelope.py"
old = ast.parse((previous / "source" / name).read_bytes())
new = ast.parse((source / name).read_bytes())
old_seal = next(n for n in old.body if isinstance(n, ast.FunctionDef) and n.name == "seal_payload")
new_seal = next(n for n in new.body if isinstance(n, ast.FunctionDef) and n.name == "seal_payload")


class RestoreCapturedReferences(ast.NodeTransformer):
    def visit_Assign(self, node):
        names = {n.id for t in node.targets for n in ast.walk(t) if isinstance(n, ast.Name)}
        if names & {"chosen_id", "chosen_index"}:
            return None
        return self.generic_visit(node)

    def visit_Name(self, node):
        if isinstance(node.ctx, ast.Load) and node.id in ("chosen_id", "chosen_index"):
            return ast.Attribute(value=ast.Name(id="subkeys", ctx=ast.Load()), attr="key_id" if node.id == "chosen_id" else "index", ctx=ast.Load())
        return node


restored = RestoreCapturedReferences().visit(copy.deepcopy(new_seal))
assert ast.dump(restored, include_attributes=False) == ast.dump(old_seal, include_attributes=False)
for i, n in enumerate(new.body):
    if n is new_seal:
        new.body[i] = old_seal
assert ast.dump(new, include_attributes=False) == ast.dump(old, include_attributes=False)
testpath = "tests/safebox/vault/test_authenticated_payload.py"
methods = lambda p: {n.name: n for n in ast.parse(p.read_bytes()).body if isinstance(n, ast.FunctionDef) and n.name.startswith("test_")}
oldtests, newtests = methods(previous / "source" / testpath), methods(source / testpath)
for n, node in oldtests.items():
    assert ast.dump(node, include_attributes=False) == ast.dump(newtests[n], include_attributes=False)
assert set(newtests) - set(oldtests) == {"test_nonce_callback_cannot_replace_validated_id_or_dispatch_payload_to_donor"}
reuse = {"base28": "27 files raw exact; old errors wholeAST exact plus documented2 fixed-message additions", "parser_and_subkeys_old125_and39_tests": "raw bytes exact, no rerun", "old8d7_preserved": "../source and all ../runs/../mutation-run0001/0002 retained historical only", "old8d7_whole_module": "wholeAST exact after restoring seal_payload only", "seal_delta": "Whole old seal AST exactly restored by removing3 chosen-reference assignments and substituting2 captured reference reads; no other semantic changes", "test_delta": "All preceding72 test function ASTs exact; one new callback-donor regression added. Literal golden and full body/tag-byte coverage retained.", "base_pins": basepins}
(here / "reuse-proof.json").write_bytes((json.dumps(reuse, indent=2) + "\n").encode())
runs = []
for folder in sorted((here / "runs").iterdir()):
    receipt = json.loads((folder / "receipt.json").read_bytes())
    assert receipt["source_before"] == receipt["source_after"] == pins
    for row in receipt["results"]:
        assert row["exit"] == 0
        for stream in ("stdout", "stderr"):
            assert sha(folder / (row["label"] + "." + stream + ".txt")) == row[stream + "_sha256"]
        if row["proof"]["kind"] == "pytest":
            p = row["proof"]
            assert p["cases"] == 73 and p["failures"] == p["errors"] == p["skips"] == 0
            assert p["cases_by_file"] == {"test_authenticated_payload.py": 73}
        else:
            assert len(row["proof"]["tools"]) == 3 and all(t["exit"] == 0 for t in row["proof"]["tools"])
    runs.append({"path": (folder / "receipt.json").relative_to(here).as_posix(), "sha256": sha(folder / "receipt.json"), "platform": receipt["platform_requested"], "results": [{"label": row["label"], "exit": row["exit"], "cases": row["proof"].get("cases")} for row in receipt["results"]]})
assert len(runs) == 3
m = here / "mutation-run0001"
mut = json.loads((m / "receipt.json").read_bytes())
assert mut["exit"] == 0 and mut["source_before"] == mut["source_after"] == pins
rows = mut["proof"]["rows"]
assert len(rows) == 10
for row in rows:
    assert row["errors"] == row["skips"] == 0
    if row["id"] == "BASELINE":
        assert row["cases"] == 6 and row["failures"] == row["exit"] == 0
    else:
        assert row["cases"] == row["failures"] == row["exit"] == 1
    for stream in ("stdout", "stderr"):
        raw = base64.b64decode(row[stream + "_b64"], validate=True)
        assert hashlib.sha256(raw).hexdigest() == row[stream + "_sha256"] == sha(m / (row["id"] + "." + stream + ".txt"))
old_red = rows[-1]
assert old_red["source_sha256"] == "8d7faa436429f5347fd6a130f59983bfb194f12d055001c9dba4426edb902c34"
assert "assert called == []" in (m / (old_red["id"] + ".stdout.txt")).read_text()
golden = previous / "literal-golden-run0001"
g = json.loads((golden / "receipt.json").read_bytes())
for stream in ("stdout", "stderr"):
    assert sha(golden / (stream + ".txt")) == g[stream + "_sha256"]
assert g["result"]["bytes"] == 110 and g["result"]["sha256"] == "5c9b81dcfdc3594f4750fbe2221fecc73c000c92ea7667d620c02952cee50504"
history = []
for p in [previous / "epoch8d7-pins.json", here / "epoch8d7-pins.json", logical / "authenticated-payload-next-scope-01a16039.json", golden / "receipt.json", golden / "guard-failure.json"]:
    if p.exists():
        history.append({"path": str(p.relative_to(logical)).replace("\\", "/"), "sha256": sha(p), "bytes": p.stat().st_size})
for p in sorted((previous / "runs").glob("*/receipt.json")):
    history.append({"path": str(p.relative_to(logical)).replace("\\", "/"), "sha256": sha(p), "scope": "Historical8d7 epoch only, not transferred to corrected source"})
for p in [previous / "mutation-run0001/receipt.json", previous / "mutation-run0002/receipt.json"]:
    history.append({"path": str(p.relative_to(logical)).replace("\\", "/"), "sha256": sha(p), "scope": "Historical8d7 epoch only"})
evidence = {p.relative_to(here).as_posix(): {"sha256": sha(p), "bytes": p.stat().st_size} for p in sorted(here.rglob("*")) if p.is_file() and p.name != "packet.json"}
packet = {
    "status": "CACHE_ONLY_CORRECTED_OPAQUE_AUTHENTICATED_PRIMITIVE_FOCUSED_GREEN_PENDING_ROOT_PEER_REVIEW",
    "source_pins": pins, "source": name, "tests": testpath,
    "base": "Accepted subkeys-v1 base28 unchanged at original snapshot; new snapshot preserves27 raw files and complete old errors AST, adding2 fixed-message errors only.",
    "runtime": runs,
    "nonce_callback_fix": {"old_source": "8d7faa436429f5347fd6a130f59983bfb194f12d055001c9dba4426edb902c34", "new_source": pins[name], "issue": "After validating Subkeys, old seal invoked external nonce_source then reread mutable-by-object.__setattr__ bundle fields; callback could donate encrypt and receive plaintext.", "fix": "Hold validated immutable key_id and native opaque AESGCM index before external callback. Use only held references for header/encryption after callback, then drop them in finally.", "regression": "Callback changes key_id and index to a donor. New source proves nonceonce12/donor.called==[]/original key-id/actual original-key decrypt. Exact old8d7 against same final test has one causal FAIL at called==[] with public synthetic payload captured;0errors/skips."},
    "contract": {"names": ["seal_payload", "open_payload"], "scope": "Exact documented64-byte header as AES-256-GCM AAD plus opaque bytes only. Not seal_file/open_file, VaultIndex, EntryRecord, storage, runtime, JSON validation, entry namespace authentication or signing authority.", "framing": ">8sHHHH16sQQ12sI reused from unchanged parser's internal _HEADER, no duplicated layout. Physical<=1048576 and exact64+body_len. Seal budgets header64/tag16 before nonce/encryption; empty opaque payload allowed.", "nonce": "Explicit callback called once with12, requires native bytes12. No reuse cache, fallback, deadline or new production count policy.", "open_order": "Original read_header first; then exact native tuple of exact valid-shape Subkeys. Empty=>KEY_MISSING; no16-byte id match=>KEY_WRONG; matching candidates must authenticate wholeheader/body or FILE_CORRUPT; unknown identifiers keep parser FORMAT_UNSUPPORTED. KEY_WRONG authenticates no metadata or cause.", "bounds": "Generation/time native unsigned64 inclusive0..max, bool excluded. No generation minimum, clock-order/current-time or new candidate numeric limit.", "secrecy": "Native input types, fixed safe error messages outside foreign handlers, drop owned data/payload/candidates/callback/derived-owner references before refusals. No log/print/I/O/env/export. Opaque AESGCM and immutable/library/caller copies cannot be guaranteed wiped.", "errors": ["VaultKeyMissingError: KEY_MISSING", "VaultKeyWrongError: KEY_WRONG", "VaultFileCorruptError: FILE_CORRUPT", "VaultFormatError: FORMAT_UNSUPPORTED", "VaultUnavailableError: fixed seal/open refusal for invalid inputs/foreign callback or nonauthentication failures"]},
    "golden": {"bytes": 110, "sha256": g["result"]["sha256"], "construction": "Candidate-independent stdlib HMAC extract/expand, explicit field offsets, public bytes(range32)/nonce(range12)/30-byte opaque payload; AESGCM is the same pinned library/backend, not a second independent AES implementation.", "test": "Literal spaced-hex PUBLIC_GOLDEN plus independently constructed header and actual decrypt. Complete generation/time/nonce/body/tag-bit flips, every truncation, ids/lengths, physical limits, wrong/missing keys and caller privacy are covered.", "builder_history": "First local builder guessed109 and stopped before candidate write; completed public oracle raw110 reused and preserved. Test extended its body loop to include final tag byte; earlier72 raws retained. Final corrected source gets fresh73 A/Bx64+ARM, statics3 and mutations9."},
    "mutations": {"path": "mutation-run0001/receipt.json", "sha256": sha(m / "receipt.json"), "baseline": "6selected controls PASS", "new_source_controls": "9/9 one functionalFAIL each,0import/collection errors/skips, fresh against final corrected source/test pins", "ids": [r["id"] for r in rows[1:]], "old_epochs": "No8d7 or previousfoundation mutation result is transferred automatically."},
    "placement_and_policy_debt": ["Cache-only envelope and subkeys split is not a user-policy/grant amendment; original fileformat-only crypto import wording and grants need explicit root reconciliation before actual SI3 adoption.", "TW2 stays stdlib allow-list/cryptography/websockets only; no Pydantic or trader* import.", "Pydantic VaultIndex/EntryRecord vsTW2, binary nonce/sealed JSON representation and exact canonical ordering remain unresolved; this primitive intentionally accepts authenticated non-JSON bytes.", "FullFileVault permissions/flock/atomic writes/rotation/root FIFO/container proof and mandatory mail/outside-router heartbeat remain incomplete."],
    "required_next": "Independent root/peer review of exact source32f1/test5ac2/errorsfc402,30candidate pins,AST reuse,4raw73/statics3/literalgolden/fresh9 controls. Parent alone owns claim/adoption/grants/MANIFEST/normal deploy; no actual edits made here.",
    "history_pins": history, "evidence_pins": evidence,
}
out = here / "packet.json"
assert not out.exists()
out.write_bytes((json.dumps(packet, indent=2, ensure_ascii=False) + "\n").encode())
print(out, sha(out), len(evidence))
