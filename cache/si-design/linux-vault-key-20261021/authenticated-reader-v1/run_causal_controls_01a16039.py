"""Fresh isolated functional controls of the final fake-only dispatch seam."""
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
(folder / "pins.json").write_bytes((json.dumps(pins, indent=2) + "\n").encode())
innerpath = here.parent / "keyintake-v1/run_mutations_inner.py"
inner = innerpath.read_bytes().decode()
inner = inner.replace("trader_safebox/vault/vaultkey.py", "trader_safebox/vault/filevault.py")
inner = inner.replace("trader_safebox.vault.vaultkey", "trader_safebox.vault.filevault")
inner = inner.replace("test_key_intake.py", "test_file_vault_read.py")
inner = inner.replace("    rows.append(proof)", "    rows.append(proof)\n    print('CONTROL_FINISHED '+json.dumps(proof,sort_keys=True),flush=True)")
(folder / "run_mutations_inner.py").write_bytes(inner.encode())
shutil.copyfile(here / "pytest.ini", folder / "pytest.ini")
mutants = [{'id': 'R01-primary-nofollow', 'before': '_FILE_FLAGS = os.O_RDONLY | os.O_NOFOLLOW | os.O_CLOEXEC | os.O_NONBLOCK', 'after': '_FILE_FLAGS = os.O_RDONLY | os.O_CLOEXEC | os.O_NONBLOCK', 'tests': ['test_real_primary_symlink_fifo_and_directory_refuse_without_read[symlink]']}, {'id': 'R02-file-mode', 'before': 'and stat.S_IMODE(info.st_mode) == _FILE_MODE', 'after': 'and True', 'tests': ['test_real_primary_exact_mode_and_special_bits[416]']}, {'id': 'R03-preallocation-size', 'before': 'if before.st_size < 0 or before.st_size > MAX_FILE_BYTES:', 'after': 'if False:', 'tests': ['test_pre_stat_oversize_refuses_before_read_or_composition']}, {'id': 'R04-read-growth-cap', 'before': 'if size > MAX_FILE_BYTES:', 'after': 'if False:', 'tests': ['test_controlled_read_and_stat_changes_refuse_before_auth[cap_growth]']}, {'id': 'R05-auth-omission', 'before': 'return _authenticate(b"".join(chunks), keys, namespace)', 'after': 'return "UNAVAILABLE", None', 'tests': ['test_all_bounded_complete_bad_files_reach_original_parser_once[0]']}, {'id': 'R06-prev-as-primary', 'before': '_acquire("vault.tv1", _FILE_FLAGS, fds, dir_fd=parent)', 'after': '_acquire("vault.tv1.prev", _FILE_FLAGS, fds, dir_fd=parent)', 'tests': ['test_absent_primary_is_not_missing_ancestor_or_prev_fallback']}, {'id': 'R07-close-omission', 'before': 'close_failed = _close_once(fds, unwinding=unwinding)', 'after': 'close_failed = False', 'tests': ['test_real_fd_stability_on_success_and_refusals']}, {'id': 'R08-close-failure-ignored', 'before': 'if answer is not None and close_failed:', 'after': 'if False:', 'tests': ['test_close_once_reverse_order_failure_precedence_and_process_control[success]']}, {'id': 'R09-registration-close-omission', 'before': 'try:  # noqa: SIM105 -- Avoid allocating a context manager on registration failure.\n            _close(fd)', 'after': 'try:  # noqa: SIM105 -- Avoid allocating a context manager on registration failure.\n            pass', 'tests': ['test_registration_failure_closes_new_untracked_native_fd_once']}, {'id': 'R10-key-holder-alias', 'before': 'captured.append(held)', 'after': 'captured.append(item)', 'tests': ['test_all_original_key_and_namespace_refs_deleted_before_first_io_and_selected_is_detached']}, {'id': 'R11-original-ref-retained', 'before': 'del candidates, expected_namespace', 'after': 'pass', 'tests': ['test_all_original_key_and_namespace_refs_deleted_before_first_io_and_selected_is_detached']}, {'id': 'R12-index-name-map-lost', 'before': 'if type(error) is InvalidNameError:\n        return "NAME"', 'after': 'if False:\n        return "NAME"', 'tests': ['test_exact_existing_crypto_and_namespace_precedence[invalid_namespace-InvalidNameError-vault name or namespace refused]']}]
baseline = sorted({test for row in mutants for test in row["tests"]})
(folder / "plan.json").write_bytes((json.dumps({"baseline_tests": baseline, "mutants": mutants}, indent=2) + "\n").encode())
image = "sha256:b04f04597a1f5fc35beac8ef4b61a2d8080135fdaf3740d476cf50b22d3c70ba"
argv = ["docker", "run", "--rm", "--pull=never", "--name", "authenticated-reader-mutants-" + uuid.uuid4().hex[:12],
        "--label", "codex.task=authenticated-reader-mutants-01a16039", "--platform", "linux/amd64",
        "--network", "none", "--read-only", "--memory", "512m", "--user", "1000:1000",
        "--cap-drop", "ALL", "--security-opt", "no-new-privileges",
        "--tmpfs", "/tmp:rw,exec,mode=1777,size=268435456",
        "--tmpfs", "/vault-test:rw,noexec,mode=0700,uid=1000,gid=1000,size=16777216",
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
(folder / "receipt.json").write_bytes((json.dumps(receipt, indent=2) + "\n").encode())
print(json.dumps({"receipt": str(folder / "receipt.json"), "sha256": sha(folder / "receipt.json"),
                  "exit": done.returncode, "rows": len(receipt.get("proof", {}).get("rows", []))}), flush=True)
raise SystemExit(done.returncode)
