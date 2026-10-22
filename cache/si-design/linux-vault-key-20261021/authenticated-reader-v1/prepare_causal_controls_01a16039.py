"""Small fresh reader controls on source RO/private tmpfs, no historical suite."""
from pathlib import Path
import json

here = Path(__file__).resolve().parent
source = (here / "source/src/trader_safebox/vault/filevault.py").read_bytes().decode()
mutants = [
    {"id": "R01-primary-nofollow", "before": "_FILE_FLAGS = os.O_RDONLY | os.O_NOFOLLOW | os.O_CLOEXEC | os.O_NONBLOCK", "after": "_FILE_FLAGS = os.O_RDONLY | os.O_CLOEXEC | os.O_NONBLOCK", "tests": ["test_real_primary_symlink_fifo_and_directory_refuse_without_read[symlink]"]},
    {"id": "R02-file-mode", "before": "and stat.S_IMODE(info.st_mode) == _FILE_MODE", "after": "and True", "tests": ["test_real_primary_exact_mode_and_special_bits[416]"]},
    {"id": "R03-preallocation-size", "before": "if before.st_size < 0 or before.st_size > MAX_FILE_BYTES:", "after": "if False:", "tests": ["test_pre_stat_oversize_refuses_before_read_or_composition"]},
    {"id": "R04-read-growth-cap", "before": "if size > MAX_FILE_BYTES:", "after": "if False:", "tests": ["test_controlled_read_and_stat_changes_refuse_before_auth[cap_growth]"]},
    {"id": "R05-auth-omission", "before": 'return _authenticate(b"".join(chunks), keys, namespace)', "after": 'return "UNAVAILABLE", None', "tests": ["test_all_bounded_complete_bad_files_reach_original_parser_once[0]"]},
    {"id": "R06-prev-as-primary", "before": '_acquire("vault.tv1", _FILE_FLAGS, fds, dir_fd=parent)', "after": '_acquire("vault.tv1.prev", _FILE_FLAGS, fds, dir_fd=parent)', "tests": ["test_absent_primary_is_not_missing_ancestor_or_prev_fallback"]},
    {"id": "R07-close-omission", "before": "close_failed = _close_once(fds, unwinding=unwinding)", "after": "close_failed = False", "tests": ["test_real_fd_stability_on_success_and_refusals"]},
    {"id": "R08-close-failure-ignored", "before": "if answer is not None and close_failed:", "after": "if False:", "tests": ["test_close_once_reverse_order_failure_precedence_and_process_control[success]"]},
    {"id": "R09-registration-close-omission", "before": 'try:  # noqa: SIM105 -- Avoid allocating a context manager on registration failure.\n            _close(fd)', "after": 'try:  # noqa: SIM105 -- Avoid allocating a context manager on registration failure.\n            pass', "tests": ["test_registration_failure_closes_new_untracked_native_fd_once"]},
    {"id": "R10-key-holder-alias", "before": "captured.append(held)", "after": "captured.append(item)", "tests": ["test_all_original_key_and_namespace_refs_deleted_before_first_io_and_selected_is_detached"]},
    {"id": "R11-original-ref-retained", "before": "del candidates, expected_namespace", "after": "pass", "tests": ["test_all_original_key_and_namespace_refs_deleted_before_first_io_and_selected_is_detached"]},
    {"id": "R12-index-name-map-lost", "before": 'if type(error) is InvalidNameError:\n        return "NAME"', "after": 'if False:\n        return "NAME"', "tests": ["test_exact_existing_crypto_and_namespace_precedence[invalid_namespace-InvalidNameError-vault name or namespace refused]"]},
]
collected = set(json.loads((here / "runs/run0007/receipt.json").read_bytes())["results"][0]["proof"]["collected"])
for row in mutants:
    assert source.count(row["before"]) == 1, row["id"]
    assert all("::" + test in collected for test in row["tests"]), row["id"]
template = here.parents[2] / "brain-design/quality-uplift-20261022/precall-grounded-context-v1/run_causal_controls_01a16039.py"
text = template.read_bytes().decode()
text = text.replace('folder = here / "mutation-run0002"', 'folder = here / "mutation-run0001"')
start, end = text.index("innerpath = "), text.index("(folder / \"run_mutations_inner.py\")")
newinner = '''innerpath = here.parent / "keyintake-v1/run_mutations_inner.py"
inner = innerpath.read_bytes().decode()
inner = inner.replace("trader_safebox/vault/vaultkey.py", "trader_safebox/vault/filevault.py")
inner = inner.replace("trader_safebox.vault.vaultkey", "trader_safebox.vault.filevault")
inner = inner.replace("test_key_intake.py", "test_file_vault_read.py")
inner = inner.replace("    rows.append(proof)", "    rows.append(proof)\\n    print('CONTROL_FINISHED '+json.dumps(proof,sort_keys=True),flush=True)")
'''
text = text[:start] + newinner + text[end:]
start, end = text.index("mutants = ["), text.index("baseline = ")
text = text[:start] + "mutants = " + repr(mutants) + "\n" + text[end:]
text = text.replace('"--tmpfs", "/tmp:rw,exec,mode=1777,size=268435456",', '"--tmpfs", "/tmp:rw,exec,mode=1777,size=268435456",\n        "--tmpfs", "/vault-test:rw,noexec,mode=0700,uid=1000,gid=1000,size=16777216",')
text = text.replace("precall-grounded-context", "authenticated-reader")
(here / "run_causal_controls_01a16039.py").write_bytes(text.encode())
