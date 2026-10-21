"""Ten causal new entry controls; fresh imported source and functional FAIL required."""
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
inner = inner.replace("vaultkey", "entry_payload").replace("test_key_intake", "test_entry_payload")
(folder / "run_mutations_inner.py").write_bytes(inner.encode("utf-8"))
shutil.copyfile(here / "pytest.ini", folder / "pytest.ini")
mutants = [{'id': 'V01-entry-domain', 'before': '_AAD_PREFIX = b"trader-vault/1/entry\\0"', 'after': '_AAD_PREFIX = b"trader-vault/1/index\\0"', 'tests': ['test_literal_golden_and_entry_domain']}, {'id': 'V02-snapshot-wipe', 'before': 'for offset in range(len(snapshot)):', 'after': 'for offset in range(0):', 'tests': ['test_literal_golden_and_entry_domain']}, {'id': 'V03-real-byte-cap', 'before': 'if window.nbytes > _MAX_VALUE_BYTES:', 'after': 'if value.byte_length > _MAX_VALUE_BYTES:', 'tests': ['test_real_byte_limit_precedes_nonce_even_with_hostile_owner_length']}, {'id': 'V04-predecrypt-cap', 'before': 'and len(ciphertext) <= _MAX_SEALED_BYTES', 'after': 'and True', 'tests': ['test_ciphertext_limit_precedes_decrypt']}, {'id': 'V05-callback-field-donation', 'before': 'ciphertext = entry_aead.encrypt(nonce, snapshot, aad)', 'after': 'ciphertext = subkeys.entry.encrypt(nonce, snapshot, aad)', 'tests': ['test_callback_cannot_donate_fields_or_change_selected_plaintext']}, {'id': 'V06-private-copy', 'before': 'return bytearray(window)', 'after': 'return value._buffer', 'tests': ['test_literal_golden_and_entry_domain']}, {'id': 'V07-nonce-once', 'before': 'nonce = nonce_source(_NONCE_BYTES)', 'after': 'nonce = nonce_source(_NONCE_BYTES)\n            nonce = nonce_source(_NONCE_BYTES)', 'tests': ['test_callback_cannot_donate_fields_or_change_selected_plaintext']}, {'id': 'V08-foreign-context', 'before': 'except Exception as error:  # noqa: BLE001 -- Never retain foreign callback/crypto text.\n        if stage', 'after': 'except Exception as error:  # Unsafe test mutant: foreign context would escape.\n        raise VaultUnavailableError("vault entry operation refused")\n        if stage', 'tests': ['test_callback_exception_cannot_impersonate_input_refusal[RuntimeError]']}, {'id': 'V09-authentication-bypass', 'before': 'plaintext = entry_aead.decrypt(nonce, ciphertext, aad)', 'after': 'plaintext = b"public entry canary"', 'tests': ['test_every_bit_of_nonce_cipher_and_tag_is_authenticated[sealed]']}, {'id': 'V10-index-key-misuse', 'before': 'key_id, entry_aead = subkeys.key_id, subkeys.entry\n            aad = _AAD_PREFIX + key_id + namespace_bytes + b"\\0" + name_bytes\n            stage = "VALUE"', 'after': 'key_id, entry_aead = subkeys.key_id, subkeys.index\n            aad = _AAD_PREFIX + key_id + namespace_bytes + b"\\0" + name_bytes\n            stage = "VALUE"', 'tests': ['test_literal_golden_and_entry_domain']}]

baseline = sorted({test for row in mutants for test in row["tests"]})
(folder / "plan.json").write_text(json.dumps({"baseline_tests": baseline, "mutants": mutants}, indent=2) + "\n", encoding="utf-8")
image = "sha256:b04f04597a1f5fc35beac8ef4b61a2d8080135fdaf3740d476cf50b22d3c70ba"
argv = ["docker", "run", "--rm", "--pull=never", "--name", "si3-entry-payload-mutants-" + uuid.uuid4().hex[:12],
        "--label", "codex.task=si3-entry-payload-mutants-01a16039", "--platform", "linux/amd64",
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
