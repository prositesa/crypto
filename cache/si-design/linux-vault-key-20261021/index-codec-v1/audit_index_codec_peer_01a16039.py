"""Independent cache-only custody/raw audit. Never imports or executes candidates."""

import ast
import base64
import hashlib
import json
from pathlib import Path
import re


HERE = Path(__file__).resolve().parent
REPO = HERE.parents[3]
PACKET_SHA = "041aac7a17aaa51a4510a79aa05324c431aefef27fd996c942d23a5fa614fbe8"
SOURCE = "src/trader_safebox/vault/index_codec.py"
TEST = "tests/safebox/vault/test_index_codec.py"
X64 = "sha256:b04f04597a1f5fc35beac8ef4b61a2d8080135fdaf3740d476cf50b22d3c70ba"
ARM = "sha256:6be338f89ab4a3dff7328ad516db6cceb970f0dbf5c1e407f4ddb125bf79445e"


def sha(data):
    return hashlib.sha256(data).hexdigest()


def load(path):
    return json.loads(path.read_bytes())


def pin(path):
    raw = path.read_bytes()
    return {"sha256": sha(raw), "bytes": len(raw)}


def tree(path):
    return {
        file.relative_to(path).as_posix(): sha(file.read_bytes())
        for file in path.rglob("*") if file.is_file()
    }


def tagged(raw, tag):
    rows = [json.loads(line[len(tag):]) for line in raw.decode("utf-8").splitlines()
            if line.startswith(tag)]
    assert len(rows) == 1, (tag, len(rows))
    return rows[0]


def command_scope(argv, folder, image, platform):
    assert argv[:3] == ["docker", "run", "--rm"]
    assert "--pull=never" in argv and "--read-only" in argv
    required = {"--network": "none", "--user": "1000:1000", "--memory": "512m",
                "--cap-drop": "ALL", "--security-opt": "no-new-privileges",
                "--platform": platform,
                "--tmpfs": "/tmp:rw,exec,mode=1777,size=268435456",
                "--entrypoint": "/opt/venv/bin/python"}
    for key, value in required.items():
        assert argv.count(key) == 1 and argv[argv.index(key) + 1] == value, key
    assert image in argv and "-I" in argv and "-B" in argv
    mounts = [argv[i + 1] for i, arg in enumerate(argv) if arg == "--mount"]
    expected = {
        "type=bind,source=" + str(folder / "source") + ",target=/prototype,readonly",
        "type=bind,source=" + str(folder) + ",target=/control,readonly",
    }
    assert set(mounts) == expected and len(mounts) == 2, mounts
    envs = [argv[i + 1] for i, arg in enumerate(argv) if arg == "--env"]
    assert all(value in {"LC_ALL=C", "LC_ALL=C.UTF-8"} for value in envs)
    assert not any(value.startswith("HOME=") for value in envs)


packet_path = HERE / "packet.json"
assert sha(packet_path.read_bytes()) == PACKET_SHA
packet = load(packet_path)
assert len(packet["evidence_pins"]) == 317 and len(packet["external_pins"]) == 8
for relative, expected in packet["evidence_pins"].items():
    assert pin(HERE / relative) == expected, relative
for relative, expected in packet["external_pins"].items():
    assert pin(REPO / relative) == expected, relative
source_pins = packet["source_pins"]
assert len(source_pins) == 34 and tree(HERE / "source") == source_pins
assert source_pins[SOURCE] == "24c47ac3aadab1de438ba984a36d4ed7cf93abf783a03df3249733d23174785e"
assert source_pins[TEST] == "34a1dd2faf0edc9404484b5f4a5b00041af59b3caaef2393bfc9c117243929c1"
base = load(HERE / "base-pins.json")
base_packet = load(HERE.parent / "entry-payload-v1/packet.json")
assert len(base) == 32 and base == base_packet["source_pins"]
assert set(source_pins) - set(base) == {SOURCE, TEST}
for relative, digest in base.items():
    assert source_pins[relative] == digest
    assert sha((HERE.parent / "entry-payload-v1/source" / relative).read_bytes()) == digest
reuse = load(HERE / "reuse-proof.json")
assert reuse["base_source_pins"] == base

# AST parsing only: no imports/eval of product, tests, or test harnesses.
module = ast.parse((HERE / "source" / SOURCE).read_bytes())
public = [node.name for node in module.body if isinstance(node, ast.FunctionDef)
          and not node.name.startswith("_")]
assert public == ["make_record", "make_index", "encode_index", "decode_index"]
imports = []
for node in ast.walk(module):
    if isinstance(node, ast.Import):
        imports.extend(item.name for item in node.names)
    elif isinstance(node, ast.ImportFrom):
        imports.append(node.module)
assert set(imports) == {
    "base64", "binascii", "json", "dataclasses", "typing",
    "trader_safebox.vault.errors", "trader_safebox.vault.fileformat",
    "trader_safebox.vault.vault",
}
test_module = ast.parse((HERE / "source" / TEST).read_bytes())
test_names = {node.name for node in test_module.body if isinstance(node, ast.FunctionDef)
              and node.name.startswith("test_")}
collected_reference = None
runtime_rows = []
for run, image, machine, platform in (
    ("run0003", X64, "x86_64", "linux/amd64"),
    ("run0004", X64, "x86_64", "linux/amd64"),
    ("run0005", ARM, "aarch64", "linux/arm64"),
):
    folder = HERE / "runs" / run
    receipt = load(folder / "receipt.json")
    assert receipt["image"] == image and receipt["platform_requested"] == platform
    assert receipt["network"] == "none"
    assert receipt["root_repo_mount"] is False and receipt["account_mounts"] is False
    assert receipt["source_before"] == receipt["source_after"] == source_pins
    assert tree(folder / "source") == load(folder / "pins.json") == source_pins
    inner = (folder / "run_inner.py").read_text()
    expected_inner = (HERE / "run_inner.py").read_text()
    if machine == "aarch64":
        expected_inner = expected_inner.replace("platform.machine()=='x86_64'",
                                                "platform.machine()=='aarch64'")
    assert inner == expected_inner
    assert (folder / "pytest.ini").read_bytes() == (HERE / "pytest.ini").read_bytes()
    for result in receipt["results"]:
        command_scope(result["command"], folder, image, platform)
        assert result["exit"] == 0
        streams = {}
        for stream in ("stdout", "stderr"):
            raw = (folder / (result["label"] + "." + stream + ".txt")).read_bytes()
            assert sha(raw) == result[stream + "_sha256"]
            streams[stream] = raw
        proof = tagged(streams["stdout"], "SECRET_MASKER_RESULT ")
        assert proof == result["proof"]
        assert proof["source_pins"] == source_pins and proof["uid"] == 1000
        assert proof["home"] == "/home/tester" and proof["machine"] == machine
        assert proof["python"].startswith("3.14.8 ")
        row = {"run": run, "label": result["label"], "machine": machine,
               "receipt": pin(folder / "receipt.json"), "seconds": result["seconds"],
               "stdout": pin(folder / (result["label"] + ".stdout.txt")),
               "stderr": pin(folder / (result["label"] + ".stderr.txt"))}
        if result["label"] == "statics":
            tools = proof["tools"]
            assert len(tools) == 3 and [tool["exit"] for tool in tools] == [0, 0, 0]
            assert tools[0]["command"][1] == "check"
            assert tools[1]["command"][1:3] == ["format", "--check"]
            assert "--strict" in tools[2]["command"]
            assert "30 files already formatted" in tools[1]["stdout"]
            assert "30 source files" in tools[2]["stdout"]
            row["tools_exit"] = [0, 0, 0]
        else:
            assert proof["cases"] == 171 and proof["cases_by_file"] == {"test_index_codec.py": 171}
            assert proof["exit"] == proof["failures"] == proof["errors"] == proof["skips"] == 0
            collected = proof["collected"]
            assert len(collected) == len(set(collected)) == 171
            assert {name[2:].split("[", 1)[0] for name in collected} == test_names
            if collected_reference is None:
                collected_reference = collected
            assert collected == collected_reference
            assert proof["leg"] == result["label"][-1]
            assert proof["utf8_mode"] == (0 if proof["leg"] == "A" else 1)
            assert proof["hypothesis"] == {"database": None, "deadline": None,
                                            "derandomize": True, "max_examples": 500}
            assert re.search(rb"171 passed, 2 warnings in [0-9.]+s", streams["stdout"])
            assert not re.search(rb"\b(?:failed|error|skipped)\b", streams["stdout"].split(b"SECRET_MASKER_RESULT ")[0])
            row.update({"cases": 171, "unique_ids": 171, "failures": 0, "errors": 0,
                        "skips": 0, "leg": proof["leg"], "warnings": 2})
        runtime_rows.append(row)

folder = HERE / "mutation-run0001"
receipt = load(folder / "receipt.json")
assert receipt["exit"] == 0 and receipt["image"] == X64
assert receipt["network"] == "none" and receipt["root_repo_mount"] is False
assert receipt["account_mounts"] is False
assert receipt["source_before"] == receipt["source_after"] == source_pins
assert tree(folder / "source") == load(folder / "pins.json") == source_pins
command_scope(receipt["command"], folder, X64, "linux/amd64")
raw = (folder / "stdout.txt").read_bytes()
assert sha(raw) == receipt["stdout_sha256"]
assert sha((folder / "stderr.txt").read_bytes()) == receipt["stderr_sha256"]
assert tagged(raw, "INTAKE_MUTATION_RESULT ") == receipt["proof"]
assert receipt["proof"]["original_source_exact"] is True
plan = load(folder / "plan.json")
rows = receipt["proof"]["rows"]
assert len(rows) == 14 and rows[0]["id"] == "BASELINE"
assert [r["id"] for r in rows[1:]] == packet["mutations"]["ids"]
assert len(plan["mutants"]) == 13
text = (HERE / "source" / SOURCE).read_text()
mutation_rows = []
for row, spec in zip(rows, [{"id": "BASELINE", "tests": plan["baseline_tests"]},
                            *plan["mutants"]], strict=True):
    assert row["id"] == spec["id"] and row["tests"] == spec["tests"]
    if row["id"] == "BASELINE":
        assert row["exit"] == 0 and row["cases"] == 13 and row["failures"] == 0
        assert row["source_sha256"] == source_pins[SOURCE]
    else:
        assert text.count(spec["before"]) == 1
        mutated = text.replace(spec["before"], spec["after"]).encode("utf-8")
        assert sha(mutated) == row["source_sha256"] != source_pins[SOURCE]
        assert row["exit"] == 1 and row["cases"] == row["failures"] == 1
    assert row["errors"] == row["skips"] == 0
    for stream in ("stdout", "stderr"):
        decoded = base64.b64decode(row[stream + "_b64"], validate=True)
        assert sha(decoded) == row[stream + "_sha256"]
        assert decoded == (folder / (row["id"] + "." + stream + ".txt")).read_bytes()
        if stream == "stdout":
            imported = tagged(decoded, "SOURCE_PROOF ")
            assert imported["sha256"] == row["source_sha256"]
            assert imported["path"] == "/tmp/" + row["id"] + "/" + SOURCE
            if row["id"] == "BASELINE":
                assert re.search(rb"13 passed", decoded)
            else:
                assert re.search(rb"1 failed", decoded) and b"short test summary info" in decoded
                assert b"ERROR collecting" not in decoded and b"ImportError" not in decoded
                assert b"ModuleNotFoundError" not in decoded and b"SyntaxError" not in decoded
    mutation_rows.append({key: row[key] for key in
                          ("id", "tests", "source_sha256", "exit", "cases", "failures", "errors", "skips")})

# The initial two static failures remain pinned history, never final-source PASS.
history = []
for row in packet["history"]:
    path = HERE / row["path"]
    assert sha(path.read_bytes()) == row["sha256"]
    old = load(path)
    assert any(result["exit"] != 0 for result in old["results"])
    history.append({"path": row["path"], "sha256": row["sha256"],
                    "preserved_status": "HISTORICAL_STATIC_RED"})

report = {
    "status": "CLEAR_CACHE_SOURCE_AND_LOCAL_EVIDENCE_ONLY",
    "reviewer": "worker_failure_review / 01a16039",
    "method": "Read source, test, policy/proposal and harnesses; stdlib local raw/pin/AST audit only. No candidate import, crypto, pytest, Docker, SSH, vendor or actual writes.",
    "packet": pin(packet_path), "evidence_pins_checked": 317,
    "external_pins_checked": 8, "source_pins_checked": 34,
    "base32_byte_exact": True, "source": {SOURCE: source_pins[SOURCE], TEST: source_pins[TEST]},
    "four_legs_same_171_unique_ids": True, "runtime": runtime_rows,
    "mutation_baseline_and_13_functional_kills": mutation_rows,
    "history": history,
    "source_review": [
        "Four public APIs only; exact native types precede offered len/serialization protocols. Frozen models are revalidated and make_index captures independent records.",
        "Validated ASCII alphabets exclude JSON escapes. Exact physical size calculation precedes every base64/JSON output allocation; 1048496-byte boundary and one-over have independent stdlib test oracles.",
        "Input byte/depth limits precede parser; closed fields/duplicate keys/names, bounded unsigned64 parse, exact unpadded base64, sorted records, canonical reencode equality and mandatory namespace context are enforced.",
        "Four public refusal paths clear offered references then raise fixed errors outside foreign exception handlers; parser-hook own locals are dropped. Private generated dataclass constructors are outside the stated public exception-frame privacy boundary.",
        "No new Secret construction, AEAD/decryption, callback, I/O, clock, generic wire registry, network or business-source import in codec. Accepted foundation32 stays byte exact.",
        "No concrete source blocker found within this closed cache primitive and its declared threat boundary. Mutation coverage demonstrates sensitivity of thirteen controls, not proof of every redundant check or arbitrary same-process tampering resistance."
    ],
    "limitations": [
        "Cached focused primitive only; no actual adoption, actual SI3 placement/grants, full gate, FileVault storage, authentication, durable writes, rotation or runtime/mail completion.",
        "Decode validates canonical plaintext structure/context; callers must authenticate the envelope before decode. Zero-length synthetic sealed data is structurally allowed, no ciphertext validity claim.",
        "Two pytest warnings in each leg remain in literal raw output. Earlier staticRED epochs remain RED, not transferred to final source.",
        "Current actual working tree changed under parent-owned guard18 adoption. This review makes no whole-repository freeze/cleanliness claim and does not apply historical freeze968 to current state."
    ],
    "auditor": pin(Path(__file__)),
}
out = HERE / "index-codec-peer-review-worker-01a16039.json"
assert not out.exists()
out.write_bytes((json.dumps(report, indent=2, ensure_ascii=True) + "\n").encode("utf-8"))
print(json.dumps({"path": str(out.relative_to(REPO)), **pin(out),
                  "status": report["status"], "raw_legs": 4, "cases_per_leg": 171,
                  "mutants_killed": 13}, indent=2))
