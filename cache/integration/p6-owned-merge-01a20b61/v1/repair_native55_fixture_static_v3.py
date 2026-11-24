"""Keep the independent CLI-call oracle while flattening the fixture's nested helper."""

import difflib
import hashlib
import json
import os
from pathlib import Path
import subprocess


CANON = Path("C:/Users/NSDAA/CRYPTO")
REPO = CANON / ".claude/worktrees/p6-version-01a20b61"
ROOT = CANON / ".cache/integration/p6-version-simplify-01a20b61/native55-adoption-20261124"
test_path = "tests/unit/scaffold/test_linux_gate_precondition.py"
test = ROOT / "candidate" / test_path
before = test.read_bytes()
if hashlib.sha256(before).hexdigest() != "044d82f4388e2204466cd75574863f8afa3a3d66d6cddeb05992ca4c63e24fc9":
    raise RuntimeError("Preserve measured second input")
OUT = ROOT / "static-third"
OUT.mkdir(exist_ok=False)
(ROOT / "static-second/second-checked-test.py.txt").write_bytes(before)
source = before.decode()


def replace(old, new):
    global source
    if source.count(old) != 1:
        raise RuntimeError("Expected one static repair anchor")
    source = source.replace(old, new, 1)


replace("from dataclasses import dataclass, field\n", "from dataclasses import dataclass, field\nfrom functools import partial\n")
replace('        def cli_runner() -> dict[str, Any]:\n            events.append("run_cli_install")\n            return {}\n\n', "")
replace("        module.run_cli_install = cli_runner\n", "        module.run_cli_install = partial(_cli_fixture_run, events)\n")
replace('@pytest.fixture\ndef s3_env(', 'def _cli_fixture_run(events: list[str]) -> dict[str, Any]:\n    events.append("run_cli_install")\n    return {}\n\n\n@pytest.fixture\ndef s3_env(')
test.write_bytes(source.encode())
run = subprocess.run([str(CANON / ".venv/Scripts/ruff.exe"), "format", "--no-cache", "--config", str(REPO / "pyproject.toml"), str(test)], cwd=REPO, capture_output=True, check=True, timeout=60)
(OUT / "format.stdout.txt").write_bytes(run.stdout)
reports = []
for operation in ("check", "format"):
    argv = [str(CANON / ".venv/Scripts/ruff.exe"), operation, "--no-cache", "--stdin-filename", test_path, "-"]
    if operation == "format":
        argv.insert(2, "--check")
    run = subprocess.run(argv, cwd=REPO, input=test.read_bytes(), capture_output=True, timeout=60)
    (OUT / ("ruff-" + operation + ".stdout.txt")).write_bytes(run.stdout)
    (OUT / ("ruff-" + operation + ".stderr.txt")).write_bytes(run.stderr)
    reports.append({"name": "ruff-" + operation, "exit": run.returncode})
manifest = json.loads((ROOT / "preparation.json").read_text(encoding="utf-8"))
argv = [str(CANON / ".venv/Scripts/mypy.exe"), "--strict", "--no-incremental"]
for path in manifest["rows"]:
    argv += ["--shadow-file", path, str(ROOT / "candidate" / path)]
argv += [test_path]
env = dict(os.environ)
env["MYPY_CACHE_DIR"] = str(OUT / "mypy-cache")
run = subprocess.run(argv, cwd=REPO, env=env, capture_output=True, timeout=300)
(OUT / "mypy.stdout.txt").write_bytes(run.stdout)
(OUT / "mypy.stderr.txt").write_bytes(run.stderr)
reports.append({"name": "mypy", "exit": run.returncode})
proof = {"status": "STATIC_ONLY_NO_RUNTIME_OR_ADOPTION", "reports": reports, "test_sha256": hashlib.sha256(test.read_bytes()).hexdigest(), "prior_failed_test_sha256": hashlib.sha256(before).hexdigest(), "source2_evidence_reused": "Exact R4 scripts remain unchanged from first Ruff/format2 and strictMypy3 GREEN. Only direct fixture was edited and rechecked.", "repair": "Flatten CLI recording helper out of s3_env with partial; CLI/legacy call oracles remain distinct, no noqa or assertion removed.", "windows_product_tests_run": False}
(OUT / "results.json").write_bytes((json.dumps(proof, indent=2) + "\n").encode())
print(json.dumps(proof))
if any(row["exit"] for row in reports):
    for row in reports:
        if row["exit"]:
            for suffix in ("stdout", "stderr"):
                path = OUT / (row["name"] + "." + suffix + ".txt")
                print(path.name + "\n" + path.read_text(encoding="utf-8", errors="replace")[-6000:])
    raise RuntimeError("Changed fixture failure preserved")
old = (ROOT / "before" / test_path).read_bytes()
patch = "".join(difflib.unified_diff(old.decode().splitlines(True), test.read_text(encoding="utf-8").splitlines(True), fromfile="a/" + test_path, tofile="b/" + test_path)).encode()
(ROOT / "patches" / (test_path.replace("/", "__") + ".patch")).write_bytes(patch)
manifest["rows"][test_path]["candidate_sha256"] = proof["test_sha256"]
manifest["rows"][test_path]["patch_sha256"] = hashlib.sha256(patch).hexdigest()
manifest["status"] = "CURRENT_SOURCE_CACHE_READY_STATIC_GREEN_ADOPTION_UNRUN"
manifest["static"] = {"source2": "static-first/results.json", "current_test1": "static-third/results.json", "source2_green_reused_exact_bytes": True, "first_two_fixture_refusals_preserved": True}
(ROOT / "READY.json").write_bytes((json.dumps(manifest, indent=2) + "\n").encode())
print(json.dumps({"ready_sha256": hashlib.sha256((ROOT / "READY.json").read_bytes()).hexdigest()}))
