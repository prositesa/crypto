"""Isolated corrected-oracle controls, new ARM64 slice and one causal mutant."""
import base64
from concurrent.futures import ThreadPoolExecutor, as_completed
import hashlib
import json
from pathlib import Path
import shutil
import subprocess
import time
import uuid

here = Path(__file__).resolve().parent
previous = here.parent
sha = lambda p: hashlib.sha256(p.read_bytes()).hexdigest()
pins = json.loads((here / "pins.json").read_bytes())
assert all(sha(here / "source" / n) == v for n, v in pins.items())
root = here / "checks"
root.mkdir()
target = "test_a_valid_current_key_is_wiped_when_next_key_parse_fails"
node = "tests/safebox/vault/test_key_intake.py::" + target
jobs = [("amd64-A", "amd64", "pytest", "A", 1), ("amd64-B", "amd64", "pytest", "B", 1),
        ("arm64-A", "arm64", "pytest", "A", 44), ("arm64-B", "arm64", "pytest", "B", 44),
        ("statics", "amd64", "statics", "B", 0),
        ("amd64-mutant", "amd64", "mutant", "B", 1),
        ("arm64-mutant", "arm64", "mutant", "B", 1)]

def run(job):
    label, arch, kind, leg, count = job
    folder = root / label
    folder.mkdir()
    source = folder / "source"
    shutil.copytree(here / "source", source)
    (folder / "pins.json").write_text(json.dumps(pins, indent=2) + "\n", encoding="utf-8")
    shutil.copyfile(previous / "pytest.ini", folder / "pytest.ini")
    if kind == "mutant":
        inner = (previous / "run_mutations_inner.py").read_text(encoding="utf-8")
        plan = json.loads((previous / "mutation-run0001/plan.json").read_bytes())
        plan["baseline_tests"] = [target]
        plan["mutants"] = [r for r in plan["mutants"] if r["id"] == "I05-partial-key-wipe"]
        assert len(plan["mutants"]) == 1
        (folder / "plan.json").write_text(json.dumps(plan, indent=2) + "\n", encoding="utf-8")
        args = []
        marker = "INTAKE_MUTATION_RESULT "
    else:
        inner = (previous / "run_inner.py").read_text(encoding="utf-8")
        if kind == "pytest":
            end = "'--junitxml='+str(report),'tests/safebox/vault']"
            assert inner.count(end) == 1
            targets = repr(node) if arch == "amd64" else "'tests/safebox/vault/test_key_intake.py','tests/safebox/vault/test_vault_key.py::test_foundation_and_fifo_intake_keep_closed_imports_and_never_open_paths'"
            inner = inner.replace(end, "'--junitxml='+str(report)," + targets + "]")
            inner = inner.replace("leg=sys.argv[2]", "leg=sys.argv[2]\n    assert sys.flags.utf8_mode == (0 if leg == 'A' else 1)")
        args = [kind, leg] if kind == "pytest" else [kind]
        marker = "SECRET_MASKER_RESULT "
    if arch == "arm64":
        assert inner.count("platform.machine()=='x86_64'") == 1
        inner = inner.replace("platform.machine()=='x86_64'", "platform.machine()=='aarch64'")
    (folder / "run_inner.py").write_text(inner, encoding="utf-8")
    image = ("sha256:b04f04597a1f5fc35beac8ef4b61a2d8080135fdaf3740d476cf50b22d3c70ba" if arch == "amd64" else
             "sha256:6be338f89ab4a3dff7328ad516db6cceb970f0dbf5c1e407f4ddb125bf79445e")
    argv = ["docker", "run", "--rm", "--pull=never", "--name", "si3-oracle-" + uuid.uuid4().hex[:12],
            "--label", "codex.task=si3-wipe-oracle-v2-01a16039", "--platform", "linux/" + arch,
            "--network", "none", "--read-only", "--user", "1000:1000", "--memory", "512m",
            "--cap-drop", "ALL", "--security-opt", "no-new-privileges",
            "--tmpfs", "/tmp:rw,exec,mode=1777,size=268435456",
            "--mount", "type=bind,source=" + str(source) + ",target=/prototype,readonly",
            "--mount", "type=bind,source=" + str(folder) + ",target=/control,readonly",
            "--workdir", "/prototype", "--env", "LC_ALL=" + ("C" if leg == "A" else "C.UTF-8"),
            "--entrypoint", "/opt/venv/bin/python", image,
            "-I", "-B", "-X", "utf8=" + ("0" if leg == "A" else "1"), "/control/run_inner.py", *args]
    started = time.monotonic()
    done = subprocess.run(argv, capture_output=True, timeout=120, check=False)
    (folder / "stdout.txt").write_bytes(done.stdout)
    (folder / "stderr.txt").write_bytes(done.stderr)
    row = {"label": label, "image": image, "command": argv, "exit": done.returncode,
           "seconds": round(time.monotonic() - started, 3), "source_before": pins,
           "stdout_sha256": sha(folder / "stdout.txt"), "stderr_sha256": sha(folder / "stderr.txt")}
    for line in done.stdout.decode("ascii", errors="backslashreplace").splitlines():
        if line.startswith(marker):
            row["proof"] = json.loads(line.split(" ", 1)[1])
    row["source_after"] = {p.relative_to(source).as_posix(): sha(p) for p in source.rglob("*") if p.is_file()}
    assert row["source_after"] == pins
    if kind == "mutant" and "proof" in row:
        for child in row["proof"]["rows"]:
            for stream in ("stdout", "stderr"):
                raw = base64.b64decode(child[stream + "_b64"], validate=True)
                assert hashlib.sha256(raw).hexdigest() == child[stream + "_sha256"]
                (folder / (child["id"] + "." + stream + ".txt")).write_bytes(raw)
    if kind == "pytest":
        p = row.get("proof", {})
        good = done.returncode == 0 and p.get("cases") == count and p.get("failures") == p.get("errors") == p.get("skips") == 0
    elif kind == "statics":
        good = done.returncode == 0 and len(row.get("proof", {}).get("tools", [])) == 3 and all(t["exit"] == 0 for t in row["proof"]["tools"])
    else:
        p = row.get("proof", {}).get("rows", [])
        good = done.returncode == 0 and len(p) == 2 and p[0]["cases"] == 1 and p[0]["failures"] == p[0]["errors"] == p[0]["skips"] == 0 and p[1]["cases"] == p[1]["failures"] == 1 and p[1]["errors"] == p[1]["skips"] == 0
    row["validated"] = good
    (folder / "receipt.json").write_text(json.dumps(row, indent=2) + "\n", encoding="utf-8")
    print(label, "PASS" if good else "RED", row["exit"], row["seconds"], flush=True)
    return row

results = []
with ThreadPoolExecutor(max_workers=2) as pool:
    futures = [pool.submit(run, job) for job in jobs]
    for future in as_completed(futures):
        results.append(future.result())
assert all(sha(here / "source" / n) == v for n, v in pins.items())
receipt = {"status": "PASS" if all(r["validated"] for r in results) else "RED_PRESERVED", "results": results,
           "scope": "One corrected held-reference oracle on AMD64 A/B; complete new FD module plus adapted boundary44 on ARM64 A/B; current-oracle causal explicit-wipe mutant each architecture; new-test statics3.",
           "network": "none", "HOME_override": False, "account_mounts": False, "root_repo_mount": False,
           "no_553_full_current_epoch_claim": True, "no_mutation_credit_transferred_from_older_epoch": True}
(here / "correction-receipt.json").write_text(json.dumps(receipt, indent=2) + "\n", encoding="utf-8")
print(json.dumps({"path": str(here / "correction-receipt.json"), "sha256": sha(here / "correction-receipt.json"), "status": receipt["status"]}), flush=True)
raise SystemExit(0 if receipt["status"] == "PASS" else 1)
