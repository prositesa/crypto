"""Bind pure header26 candidate, predecessor preservation and fresh Linux proofs."""
import ast
import base64
import hashlib
import json
from pathlib import Path

here = Path(__file__).resolve().parent
source = here / "source"
out = here / "packet.json"
assert not out.exists()
sha = lambda p: hashlib.sha256(p.read_bytes()).hexdigest()
dump = lambda n: ast.dump(n, include_attributes=False)
scope = json.loads((here / "initial-scope.json").read_bytes())
base = here.parent / "vault-contract-v1/source"
basepins = json.loads((here / "base-pins.json").read_bytes())
assert len(basepins) == 24 and all(sha(base / name) == pin for name, pin in basepins.items())
assert sha(here.parent / "vault-contract-v1/packet.json") == scope["base_packet_sha256"]
pins = {p.relative_to(source).as_posix(): sha(p) for p in sorted(source.rglob("*")) if p.is_file()}
assert len(pins) == 26
changed = [name for name, pin in basepins.items() if pins[name] != pin]
assert changed == ["src/trader_safebox/vault/errors.py"]
old_errors = ast.parse((base / changed[0]).read_bytes())
new_errors = ast.parse((source / changed[0]).read_bytes())
assert dump(ast.Module(body=new_errors.body[:-2], type_ignores=[])) == dump(old_errors)
assert [n.name for n in new_errors.body[-2:]] == ["VaultFileCorruptError", "VaultFormatError"]
for n, message in zip(new_errors.body[-2:], ("FILE_CORRUPT", "FORMAT_UNSUPPORTED"), strict=True):
    assert [ast.unparse(b) for b in n.bases] == ["VaultUnavailableError"]
    init = next(m for m in n.body if isinstance(m, ast.FunctionDef))
    assert init.name == "__init__" and [a.arg for a in init.args.args] == ["self"]
    assert len(init.body) == 1 and dump(init.body[0]) == dump(ast.parse(f"super().__init__({message!r})").body[0])

header_name = "src/trader_safebox/vault/fileformat.py"
test_name = "tests/safebox/vault/test_file_header.py"
header = ast.parse((source / header_name).read_bytes())
imports = [n.module for n in header.body if isinstance(n, ast.ImportFrom)]
assert set(imports) == {"dataclasses", "struct", "trader_safebox.vault.errors"}
assert not any(isinstance(n, ast.Import) for n in header.body)
assert [n.name for n in header.body if isinstance(n, ast.FunctionDef)] == ["read_header"]
assert [n.name for n in header.body if isinstance(n, ast.ClassDef)] == ["VaultHeader"]
constants = {n.targets[0].id: n.value for n in header.body if isinstance(n, ast.Assign) and isinstance(n.targets[0], ast.Name)}
assert ast.literal_eval(constants["MAGIC"]) == b"TRDVAULT"
assert ast.literal_eval(constants["HEADER_BYTES"]) == 64
assert ast.unparse(constants["_HEADER"]) == "Struct('>8sHHHH16sQQ12sI')"
assert all(ast.literal_eval(constants[n]) == 1 for n in ("FORMAT_VERSION", "AEAD_AES_256_GCM", "KDF_HKDF_SHA256"))
definition = next(n for n in header.body if isinstance(n, ast.ClassDef))
assert [ast.unparse(d) for d in definition.decorator_list] == ["dataclass(frozen=True, slots=True)"]
field_shapes = [(n.target.id, ast.unparse(n.annotation)) for n in definition.body if isinstance(n, ast.AnnAssign)]
assert field_shapes == [("magic", "bytes"), ("format_version", "int"), ("aead_id", "int"), ("kdf_id", "int"), ("flags", "int"), ("key_id", "bytes"), ("generation", "int"), ("written_utc_ns", "int"), ("nonce", "bytes"), ("body_len", "int")]
test_tree = ast.parse((source / test_name).read_bytes())
golden_node = next(n.value for n in test_tree.body if isinstance(n, ast.Assign) and isinstance(n.targets[0], ast.Name) and n.targets[0].id == "_GOLDEN")
assert isinstance(golden_node, ast.BinOp) and isinstance(golden_node.left, ast.Call)
golden_hex = ast.literal_eval(golden_node.left.args[0])
assert golden_hex == "5452445641554c540001000100010000000102030405060708090a0b0c0d0e0f01020304050607081112131415161718202122232425262728292a2b00000005"
assert ast.literal_eval(golden_node.right) == b"body!"

statics = json.loads((here / "runs/run0002/receipt.json").read_bytes())
assert statics["source_before"] == statics["source_after"] == pins
assert len(statics["results"]) == 1 and statics["results"][0]["exit"] == 0
assert [t["exit"] for t in statics["results"][0]["proof"]["tools"]] == [0, 0, 0]
runtime = {}
for run, arch in (("run0003", "x86_64"), ("run0004", "aarch64")):
    receipt = json.loads((here / "runs" / run / "receipt.json").read_bytes())
    assert receipt["source_before"] == receipt["source_after"] == pins
    assert receipt["network"] == "none" and not receipt["account_mounts"] and not receipt["root_repo_mount"]
    assert len(receipt["results"]) == 2
    for r in receipt["results"]:
        assert r["exit"] == 0
        p = r["proof"]
        assert p["cases"] == 125 and p["failures"] == p["errors"] == p["skips"] == 0
        assert p["cases_by_file"] == {"test_file_header.py": 125}
        assert len(p["collected"]) == len(set(p["collected"])) == 125
        assert p["machine"] == arch and p["uid"] == 1000 and p["home"] == "/home/tester" and p["python"].startswith("3.14.8")
        assert p["source_pins"] == pins and p["utf8_mode"] == (0 if p["leg"] == "A" else 1)
        for stream in ("stdout", "stderr"):
            assert sha(here / "runs" / run / (r["label"] + "." + stream + ".txt")) == r[stream + "_sha256"]
        runtime[arch + "-" + p["leg"]] = {"cases": 125, "failures": 0, "errors": 0, "skips": 0, "seconds": r["seconds"], "receipt": "runs/" + run + "/receipt.json"}

mutation = json.loads((here / "mutation-run0001/receipt.json").read_bytes())
assert mutation["exit"] == 0 and mutation["source_before"] == mutation["source_after"] == pins
assert sha(here / "mutation-run0001/stdout.txt") == mutation["stdout_sha256"]
assert sha(here / "mutation-run0001/stderr.txt") == mutation["stderr_sha256"]
rows = mutation["proof"]["rows"]
assert len(rows) == 7
assert rows[0]["id"] == "BASELINE" and rows[0]["cases"] == 6 and rows[0]["exit"] == rows[0]["failures"] == rows[0]["errors"] == rows[0]["skips"] == 0
assert rows[0]["source_sha256"] == pins[header_name]
for row in rows[1:]:
    assert row["exit"] == 1 and row["cases"] == row["failures"] == 1 and row["errors"] == row["skips"] == 0
    assert row["source_sha256"] != pins[header_name]
for row in rows:
    for stream in ("stdout", "stderr"):
        raw = base64.b64decode(row[stream + "_b64"], validate=True)
        assert hashlib.sha256(raw).hexdigest() == row[stream + "_sha256"]
        assert (here / "mutation-run0001" / (row["id"] + "." + stream + ".txt")).read_bytes() == raw
    proof_lines = [line for line in base64.b64decode(row["stdout_b64"]).decode("utf-8").splitlines() if line.startswith("SOURCE_PROOF ")]
    assert len(proof_lines) == 1 and json.loads(proof_lines[0].split(" ", 1)[1])["sha256"] == row["source_sha256"]
style = json.loads((here / "style-only-reuse.json").read_bytes())
assert all(r["AST_exact"] for r in style)
for row in style:
    assert row["after_sha256"] == pins[row["path"]]

evidence = {}
for directory in (here / "runs", here / "mutation-run0001"):
    for p in sorted(directory.rglob("*")):
        if p.is_file() and "source" not in p.relative_to(directory).parts:
            evidence[p.relative_to(here).as_posix()] = sha(p)
for name in ("initial-scope.json", "base-pins.json", "pins-initial.json", "design-section5.txt", "style-only-reuse.json", "prepare_harness_01a16039.py", "format_initial_01a16039.py", "run_linux.py", "run_inner.py", "run_mutations_01a16039.py", "pytest.ini"):
    evidence[name] = sha(here / name)
packet = {
    "status": "CACHE_ONLY_PURE_HEADER125_EACH_A_B_X64_ARM64_STATICS3_NEW6_MUTANTS_PASS_PENDING_REVIEW",
    "scope": "Pure read_header(native bytes)->frozen slots VaultHeader for exact documented64 big-endian shape only",
    "predecessor24_packet_sha256": scope["base_packet_sha256"],
    "predecessor24_snapshot_preserved_raw": True,
    "base23_paths_raw_exact": {n: v for n, v in basepins.items() if n != changed[0]},
    "sole_base_change": "errors.py old entire module/class/method AST exact with only two appended fixed-message exception subclasses",
    "new_source_paths": [header_name, test_name],
    "candidate_pins": pins,
    "design": {"source_sha256": scope["design_file_sha256"], "report": "research[1] VAULT DESIGN FOR LINUX", "section5_sha256": scope["report_section5_sha256"], "layout": ">8sHHHH16sQQ12sI", "size": 64, "maximum_file_bytes": 1048576},
    "parser": [
        "Native bytes exact type only; no coercion or callbacks on byte subclasses. File length must be64..1MiB inclusive and equal64+declared u32 body_len.",
        "Validate exact magicTRDVAULT, format1, AEAD1, KDF1 and flags0. Struct field widths yield unsigned native integers and fixed key_id16/nonce12 bytes.",
        "Bad native type/size/framing=>fixed FILE_CORRUPT; unsupported fixed identifiers=>fixed FORMAT_UNSUPPORTED. Parser-owned data/header references deleted before each refusal; error args fixed and no untrusted attributes.",
        "All u64 generation/time values including0 and maxima, and body_len0/1/15 are accepted structurally when exact file shape fits. No generation, clock or GCM-tag minimum policy invented."
    ],
    "not_guaranteed": ["No AEAD, HKDF, key derivation, seal/open body or entry processing", "No authentication or arbitrary header/body bit-flip detection; key_id/nonce remain untrusted metadata", "No KEY_WRONG or matched delivered-key guarantee", "No file path/FD/storage/permissions/flock/durable-write/rotate/backup/state/root shim", "No fullSI3, actual source/MANIFEST/runtime/mail/heartbeat adoption"],
    "tests": "125 new test_file_header cases only: literal independent golden/offsets, all69 truncations, extra/declared length, exact1MiB and+1, unknown IDs/reservedAEAD2, native types/subclass callbacks, fixed errors/owned locals/frozen metadata, bounds and explicit nonauthentication controls. Earlier Secret125/Key385/FD44/contract86 modules not rerun.",
    "runtime": runtime,
    "statics": "runs/run0002 at exact final26pins: Ruff check0/format-check0/mypy strict0 across22 source/test files",
    "mutations": {"receipt": "mutation-run0001/receipt.json", "baseline": "6PASS/0error/0skip", "new_causal_kills": 6, "each": "one actual failed selected test,0 collection errors/skips; isolated imported mutant hash proved", "domains": ["big endian", "exact file1MiB cap", "reject extra byte", "KDF1 guard", "native-bytes guard", "parser-owned error locals"], "older_epochs": "No old mutation credits reused or rerun"},
    "Linux_environment": "Immutable AMD64b04f/ARM646be338; Python3.14.8 uid/gid1000 defaultHOME/home/tester, localeA C+utf8mode0/B C.UTF8+mode1, networknone/read-only source snapshots/copied private tmpfs/no accounts/rootrepo imports",
    "preserved_failures": ["run0001 statics Ruff1/format1 and mypy0 from only new raw-regex/test formatting/error-class spacing; source semantics unchanged by AST-exact repair", "Formatter helper first stopped before any candidate write because Docker stdin lacked --interactive; corrected transport only, no product failure or runtime claim"],
    "remaining_conflicts": ["Original VaultIndex/EntryRecord pydantic suggestion conflicts with closed safe-box dependencies; no Pydantic introduced", "ctypes/getpass/root-wrapper/TMP-SB-L6 frozen boundary conflict and actual SI3 adoption still root-owned", "Future open_file must authenticate exact64 AAD/body, derive/check key_id, validate index and enforce cryptographic tag/integrity states per design"],
    "evidence_pins": evidence,
}
out.write_text(json.dumps(packet, indent=2) + "\n", encoding="utf-8")
print(json.dumps({"packet": str(out), "sha256": sha(out), "status": packet["status"], "header_sha256": pins[header_name], "errors_sha256": pins[changed[0]], "test_sha256": pins[test_name]}, indent=2))
