"""Seven causal derive-only mutants, fresh imports and held-reference/oracle controls."""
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
inner = inner.replace("vaultkey", "subkeys").replace("test_key_intake", "test_subkeys")
(folder / "run_mutations_inner.py").write_bytes(inner.encode("utf-8"))
shutil.copyfile(here / "pytest.ini", folder / "pytest.ini")
mutants = [{'id': 'S01-index-domain', 'before': '_INDEX_INFO = b"trader-vault/1/index"', 'after': '_INDEX_INFO = b"trader-vault/1/entry"', 'tests': ['test_domains_lengths_and_stability_match_independent_hmac_oracle[\\x00\\x01\\x02\\x03\\x04\\x05\\x06\\x07\\x08\\t\\n\\x0b\\x0c\\r\\x0e\\x0f\\x10\\x11\\x12\\x13\\x14\\x15\\x16\\x17\\x18\\x19\\x1a\\x1b\\x1c\\x1d\\x1e\\x1f]']}, {'id': 'S02-key-id-domain', 'before': '_KEY_ID_INFO = b"trader-vault/1/key-id"', 'after': '_KEY_ID_INFO = b"trader-vault/1/index"', 'tests': ['test_domains_lengths_and_stability_match_independent_hmac_oracle[\\x00\\x01\\x02\\x03\\x04\\x05\\x06\\x07\\x08\\t\\n\\x0b\\x0c\\r\\x0e\\x0f\\x10\\x11\\x12\\x13\\x14\\x15\\x16\\x17\\x18\\x19\\x1a\\x1b\\x1c\\x1d\\x1e\\x1f]']}, {'id': 'S03-nonempty-salt', 'before': 'KEY_BYTES, salt=None, info=_INDEX_INFO', 'after': 'KEY_BYTES, salt=b"public salt", info=_INDEX_INFO', 'tests': ['test_domains_lengths_and_stability_match_independent_hmac_oracle[\\x00\\x01\\x02\\x03\\x04\\x05\\x06\\x07\\x08\\t\\n\\x0b\\x0c\\r\\x0e\\x0f\\x10\\x11\\x12\\x13\\x14\\x15\\x16\\x17\\x18\\x19\\x1a\\x1b\\x1c\\x1d\\x1e\\x1f]']}, {'id': 'S04-owned-buffer-wipe', 'before': 'material[offset] = 0', 'after': 'material[offset] = material[offset]', 'tests': ['test_held_derivation_buffers_are_wiped_and_foreign_error_context_is_dropped[None]']}, {'id': 'S05-real-buffer-size', 'before': 'if value.nbytes == KEY_BYTES:', 'after': 'if value.nbytes >= KEY_BYTES:', 'tests': ['test_actual_buffer_size_is_rechecked_and_master_remains_caller_owned[64]']}, {'id': 'S06-foreign-exception-context', 'before': '# Raise outside the foreign handler: no arbitrary exception context/text.\n        result = None', 'after': '# Unsafe regression: raise while foreign handler is active.\n        raise VaultUnavailableError("vault key derivation refused")', 'tests': ['test_held_derivation_buffers_are_wiped_and_foreign_error_context_is_dropped[1]']}, {'id': 'S07-caller-owned-master', 'before': 'finally:\n        del key', 'after': 'finally:\n        key.wipe()\n        del key', 'tests': ['test_domains_lengths_and_stability_match_independent_hmac_oracle[\\x00\\x01\\x02\\x03\\x04\\x05\\x06\\x07\\x08\\t\\n\\x0b\\x0c\\r\\x0e\\x0f\\x10\\x11\\x12\\x13\\x14\\x15\\x16\\x17\\x18\\x19\\x1a\\x1b\\x1c\\x1d\\x1e\\x1f]']}]

baseline = sorted({test for row in mutants for test in row["tests"]})
(folder / "plan.json").write_text(json.dumps({"baseline_tests": baseline, "mutants": mutants}, indent=2) + "\n", encoding="utf-8")
image = "sha256:b04f04597a1f5fc35beac8ef4b61a2d8080135fdaf3740d476cf50b22d3c70ba"
argv = ["docker", "run", "--rm", "--pull=never", "--name", "si3-subkeys-mutants-" + uuid.uuid4().hex[:12],
        "--label", "codex.task=si3-subkeys-mutants-01a16039", "--platform", "linux/amd64",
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
