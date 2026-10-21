"""Six causal parser mutants, fresh imports and independent fixed-offset controls."""
import base64
import hashlib
import json
from pathlib import Path
import shutil
import subprocess
import time
import uuid

here = Path(__file__).resolve().parent
folder = here / "mutation-run0001"
folder.mkdir()
source = folder / "source"
shutil.copytree(here / "source", source)
sha = lambda p: hashlib.sha256(p.read_bytes()).hexdigest()
pins = {p.relative_to(source).as_posix(): sha(p) for p in sorted(source.rglob("*")) if p.is_file()}
(folder / "pins.json").write_text(json.dumps(pins, indent=2) + "\n", encoding="utf-8")
inner = (here.parent / "keyintake-v1/run_mutations_inner.py").read_text(encoding="utf-8")
inner = inner.replace("vaultkey", "fileformat").replace("test_key_intake", "test_file_header")
(folder / "run_mutations_inner.py").write_bytes(inner.encode("utf-8"))
shutil.copyfile(here / "pytest.ini", folder / "pytest.ini")
mutants = [
    {"id": "H01-endian", "before": 'Struct(">8sHHHH16sQQ12sI")', "after": 'Struct("<8sHHHH16sQQ12sI")',
     "tests": ["test_independent_literal_golden_header_has_every_documented_field"]},
    {"id": "H02-file-cap", "before": "MAX_FILE_BYTES = 1024 * 1024", "after": "MAX_FILE_BYTES = 1024 * 1024 + 1",
     "tests": ["test_one_byte_above_documented_mib_limit_is_corrupt"]},
    {"id": "H03-extra-byte", "before": "if size != HEADER_BYTES + header.body_len:", "after": "if size < HEADER_BYTES + header.body_len:",
     "tests": ["test_extra_byte_is_corrupt_even_with_a_complete_declared_body"]},
    {"id": "H04-kdf-id", "before": "or header.kdf_id != KDF_HKDF_SHA256", "after": "or False",
     "tests": ["test_unknown_version_aead_kdf_and_nonzero_flags_are_unsupported[12-2]"]},
    {"id": "H05-native-bytes", "before": "if type(data) is not bytes:", "after": "if not isinstance(data, bytes):",
     "tests": ["test_bytes_subclasses_are_rejected_before_any_override"]},
    {"id": "H06-owned-locals", "before": "header = VaultHeader(*_HEADER.unpack_from(data))\n    del data", "after": "header = VaultHeader(*_HEADER.unpack_from(data))",
     "tests": ["test_closed_errors_drop_parser_owned_untrusted_bytes_and_metadata[format]"]},
]
baseline = sorted({test for row in mutants for test in row["tests"]})
(folder / "plan.json").write_text(json.dumps({"baseline_tests": baseline, "mutants": mutants}, indent=2) + "\n", encoding="utf-8")
image = "sha256:b04f04597a1f5fc35beac8ef4b61a2d8080135fdaf3740d476cf50b22d3c70ba"
argv = ["docker", "run", "--rm", "--pull=never", "--name", "si3-header-mutants-" + uuid.uuid4().hex[:12],
        "--label", "codex.task=si3-header-mutants-01a16039", "--platform", "linux/amd64",
        "--network", "none", "--read-only", "--memory", "512m", "--user", "1000:1000",
        "--cap-drop", "ALL", "--security-opt", "no-new-privileges",
        "--tmpfs", "/tmp:rw,exec,mode=1777,size=268435456",
        "--mount", "type=bind,source=" + str(source) + ",target=/prototype,readonly",
        "--mount", "type=bind,source=" + str(folder) + ",target=/control,readonly",
        "--entrypoint", "/opt/venv/bin/python", image, "-I", "-B", "/control/run_mutations_inner.py"]
started = time.monotonic()
done = subprocess.run(argv, capture_output=True, timeout=120, check=False)
(folder / "stdout.txt").write_bytes(done.stdout)
(folder / "stderr.txt").write_bytes(done.stderr)
receipt = {"command": argv, "image": image, "exit": done.returncode,
           "seconds": round(time.monotonic() - started, 3), "source_before": pins,
           "stdout_sha256": sha(folder / "stdout.txt"), "stderr_sha256": sha(folder / "stderr.txt"),
           "network": "none", "account_mounts": False, "root_repo_mount": False,
           "raw_hash_semantics": "literal subprocess bytes and decoded literal per-child byte streams"}
for line in done.stdout.decode("ascii", errors="backslashreplace").splitlines():
    if line.startswith("INTAKE_MUTATION_RESULT "):
        receipt["proof"] = json.loads(line.split(" ", 1)[1])
for row in receipt.get("proof", {}).get("rows", []):
    for stream in ("stdout", "stderr"):
        raw = base64.b64decode(row[stream + "_b64"], validate=True)
        assert hashlib.sha256(raw).hexdigest() == row[stream + "_sha256"]
        (folder / (row["id"] + "." + stream + ".txt")).write_bytes(raw)
after = {p.relative_to(source).as_posix(): sha(p) for p in source.rglob("*") if p.is_file()}
assert after == pins
receipt["source_after"] = after
(folder / "receipt.json").write_text(json.dumps(receipt, indent=2) + "\n", encoding="utf-8")
print(json.dumps({"receipt": str(folder / "receipt.json"), "sha256": sha(folder / "receipt.json"),
                  "exit": done.returncode, "rows": len(receipt.get("proof", {}).get("rows", []))}), flush=True)
raise SystemExit(done.returncode)
