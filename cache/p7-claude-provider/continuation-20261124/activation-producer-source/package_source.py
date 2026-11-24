"""Package and prove CACHE-only source; no product import/test/runtime execution."""

import ast
import difflib
import hashlib
import json
import os
import subprocess
import tomllib
from pathlib import Path

ROOT = Path("C:/Users/NSDAA/CRYPTO")
OUT = Path(__file__).parent
SOURCE = OUT / "source"
BASE = "81dd5fdb01092ad4d593bc51253680e5f6a1044a"


def git(*args: str, env: dict[str, str] | None = None) -> bytes:
    return subprocess.run(["git", *args], cwd=ROOT, env=env, check=True, capture_output=True).stdout


def sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def blob_id(data: bytes) -> str:
    return hashlib.sha1(b"blob " + str(len(data)).encode() + b"\0" + data).hexdigest()


tracked = ["src/trader_safebox/ledger.py", "src/trader_safebox/data/MANIFEST.toml"]
new = ["src/trader_safebox/attestd/export_owner.py", "tests/safebox/attestd/test_export_owner.py"]
parts = []
inputs = []
for path in tracked + new:
    before = git("show", BASE + ":" + path) if path in tracked else b""
    after = (SOURCE / path).read_bytes()
    header = f"diff --git a/{path} b/{path}\n"
    if path in new:
        assert not git("ls-tree", BASE, "--", path)
        header += "new file mode 100644\n"
    header += "index " + (blob_id(before) if path in tracked else "0" * 40) + ".." + blob_id(after)
    header += " 100644\n" if path in tracked else "\n"
    diff = "".join(difflib.unified_diff(before.decode().splitlines(keepends=True), after.decode().splitlines(keepends=True), fromfile="a/" + path if path in tracked else "/dev/null", tofile="b/" + path))
    parts.append(header + diff)
    inputs.append({"path": path, "new_file": path in new, "base_sha256": sha(before) if path in tracked else None, "candidate_sha256": sha(after), "candidate_git_blob": blob_id(after), "bytes": len(after)})

ledger_path = "src/trader_safebox/ledger.py"
ledger_before = git("show", BASE + ":" + ledger_path)
ledger_after = (SOURCE / ledger_path).read_bytes()
assert ledger_after.replace(b'    SBOX_EXPORT_RESERVED = "SBOX_EXPORT_RESERVED"\n', b"") == ledger_before

manifest_path = "src/trader_safebox/data/MANIFEST.toml"
old_manifest = tomllib.loads(git("show", BASE + ":" + manifest_path).decode())
manifest = tomllib.loads((SOURCE / manifest_path).read_text())
old_rows = {row["path"]: row for row in old_manifest["file"]}
rows = {row["path"]: row for row in manifest["file"]}
assert len(rows) == len(manifest["file"])
assert rows.keys() - old_rows.keys() == set(new)
assert not old_rows.keys() - rows.keys()
for path, row in old_rows.items():
    expected = {**row, "sha256": sha(ledger_after)} if path == ledger_path else row
    assert rows[path] == expected, path
assert {key: value for key, value in manifest.items() if key != "file"} == {key: value for key, value in old_manifest.items() if key != "file"}
for path in new:
    assert rows[path]["sha256"] == sha((SOURCE / path).read_bytes())

patch = OUT / "export-owner-81dd.full-index.patch"
patch.write_text("".join(parts), encoding="utf-8", newline="\n")
index = OUT / "patch-check.index"
assert index.resolve().is_relative_to(OUT.resolve())
env = os.environ.copy()
env["GIT_INDEX_FILE"] = str(index)
git("read-tree", BASE, env=env)
git("apply", "--check", "--cached", str(patch), env=env)
index.unlink()

checks = []
for path in [ledger_path, *new]:
    data = (SOURCE / path).read_bytes()
    ast.parse(data)
    checked = subprocess.run([str(ROOT / ".venv/Scripts/ruff.exe"), "check", "--stdin-filename", path, "-"], cwd=ROOT, input=data, capture_output=True)
    formatted = subprocess.run([str(ROOT / ".venv/Scripts/ruff.exe"), "format", "--check", "--stdin-filename", path, "-"], cwd=ROOT, input=data, capture_output=True)
    checks.append({"path": path, "ast": "PASS", "ruff": checked.returncode, "format": formatted.returncode, "stderr": checked.stderr.decode() + formatted.stderr.decode()})
    assert checked.returncode == formatted.returncode == 0, (path, checked.stdout, formatted.stdout)
typing = json.loads((OUT / "typing-result.json").read_text())
assert typing["exit"] == 0
test = ast.parse((SOURCE / new[1]).read_bytes())
functions = [n for n in test.body if isinstance(n, ast.FunctionDef) and n.name.startswith("test_")]
cases = 0
for function in functions:
    count = 1
    for decorator in function.decorator_list:
        if isinstance(decorator, ast.Call) and isinstance(decorator.func, ast.Attribute) and decorator.func.attr == "parametrize":
            values = decorator.args[1]
            assert isinstance(values, (ast.List, ast.Tuple))
            count *= len(values.elts)
    cases += count

record = {
    "status": "CACHE_SOURCE_PREPARED_RUNTIME_UNRUN_PRODUCTION_READER_UNWIRED",
    "base": BASE,
    "scope": "One bounded SafeBox export owner component, one closed ledger kind, direct Linux tests and matching MANIFEST rows; no Root approval/slot/reader/publication implementation",
    "patch": {"path": str(patch), "sha256": sha(patch.read_bytes()), "exact_base_private_index_apply_check": "PASS"},
    "files": inputs,
    "inverse": "Removing only the new SBOX_EXPORT_RESERVED enum row restores the entire old ledger byte-for-byte; all old manifest rows except that file's digest and all lock/top metadata are unchanged, with two new FILE rows only.",
    "static": checks,
    "mypy": {"result": str(OUT / "typing-result.json"), "sha256": sha((OUT / "typing-result.json").read_bytes()), "scope": "3 files, exact-base full static projection, PASS; no product import/test"},
    "prepared_linux_tests": {"functions": len(functions), "cases": cases, "executed": False},
    "production_port": {
        "name": "ConfirmedSlotReader.confirmed(lease, payload, descriptors)",
        "return": "held context of immutable ConfirmedSlot(sv, archive, manifest, bundle_sha256, confirmation_sha256)",
        "required_real_owner_work": ["Actual Root confirmed-slot/approved-source/local-health authority, actual installed archive/MANIFEST hash binding and fixed three-public-readonly-FD custody, retained original operation/slot and exit recheck", "Native root.sock closed release.export peer verb and descriptor framing/default SafeBox composition; existing-only bound sbox.db and actual in-vault approval producer", "Root public metadata reply decoder and original publication to /data/sb-active and /run/trader-sbrel; no UID1010 directory permission expansion", "Explicit original approval-key initialization only if truly missing; normal signer never creates/rotates/imports keys"],
        "default": "None -> EXPORT_CONFIRMATION_OWNER_UNAVAILABLE; standalone module returns78 and has no signing/publication route",
    },
    "wire": {"verb": "release.export", "request": {"format": "trader.sbox.export-request.v1", "operation_id": "32 lowercase hex, correlation only"}, "result_fields": ["format", "operation_id", "confirmation_sha256", "statement", "signature_hex", "approval_pub_pem", "approval_sha256"], "result_format": "trader.sbox.export-result.v1", "private_material": False},
    "reservation": "Real Ledger.transaction existing sbox.db WAL/FULL; seq is reserved ledger row sequence. One nonblocking actual operation Lock. No new database, independent counter, key, financial authority, self-code registry or donor fence.",
    "plan_clarification": "Unchanged create_signed_export combines archive validation/signature and requires seq first. Cheap Root eligibility/custody/bounds precede reservation; validation/key/sign failure afterwards leaves a durable seq gap and no result. Validate_archive is not called twice to predict the same failure. Frozen PLAN not modified.",
    "control_scope": "Tests use real isolated FileVault/Ed25519/SQLite, real reservation-failing trigger, persistent gaps/reopen/parent higher seq, actual Lock/context cleanup, and actual Root kernel socket while test process UID1000 refuses. DATA context helper is never a production confirmation implementation. No positive Root1010/confirmed-slot/default/native acceptance is claimed.",
    "causal_mutants_to_run_linux": ["Replace reserved sequence with1: actual durable/public sequence assertions must fail", "Move signing before actual reservation: reservation-trigger+missing-key first-error control must change from SQLite IntegrityError and fail", "Remove native process guard: actual Root-socket/UID1000 first-error control must fail before any DATA reader claim"],
    "remaining": ["Same integrated independent source review after sole owner adoption", "Actual Root reader/slot/health/build/archive and public publication/native framing/default composition", "Official full pre-gate and tool-selected Linux B/required I/O A with all affected importers, causal mutants and native test2 acceptance", "Actual phase dependencies/whole gates/release/deploy/user-only session unchanged"],
    "execution": "Only source copying/editing, AST/Ruff/format/Mypy and Git patch/index checks on Windows. No product imports/tests, SSH, provider/key/credential reads, native job, actual tracked-source changes or commits.",
}
(OUT / "source-package.json").write_text(json.dumps(record, indent=2) + "\n", encoding="utf-8")
print(json.dumps({"patch_sha256": sha(patch.read_bytes()), "package_sha256": sha((OUT / "source-package.json").read_bytes()), "functions": len(functions), "cases": cases, "checks": checks}, indent=2))
