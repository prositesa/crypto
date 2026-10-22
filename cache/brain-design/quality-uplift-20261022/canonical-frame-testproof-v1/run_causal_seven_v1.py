"""Prepared finite7 harness; hard stop without a separately pinned root release."""

import ast
import base64
import hashlib
import json
from pathlib import Path
import shutil
import subprocess
import time
import uuid

ROOT = Path("C:/Users/NSDAA/CRYPTO")
HERE = Path(__file__).resolve().parent
sha = lambda raw: hashlib.sha256(raw).hexdigest()
plan_path = HERE / "causal-seven-metadata-v1.json"
plan_raw = plan_path.read_bytes()
plan = json.loads(plan_raw)
release_path = HERE / "causal-runtime-root-grant-20261022.json"
assert release_path.is_file(), "STOP: separate root causal runtime release required"
release = json.loads(release_path.read_bytes())
assert release["status"] == "ROOT_GRANT_PRIVATE_TEST_ONLY_FINITE7_CAUSAL_AMD64_B"
assert release["causal_metadata_sha256"] == sha(plan_raw)
assert plan["guarded_host"]["sha256"] == sha(Path(__file__).read_bytes())
assert sha((HERE / "run_causal_inner_v1.py").read_bytes()) == plan["prepared_inner"]["sha256"]
pins = plan["source24_baseline_pins"]
fixture = plan["fixture_path"]
base_fixture = (HERE / "source" / fixture).read_bytes()
assert len(plan["recipes"]) == 7
for rel, h in pins.items():
    assert sha((HERE / "source" / rel).read_bytes()) == h
OUT = HERE / "causal-runtime/run0001"
assert not OUT.exists()
OUT.mkdir(parents=True)
records = []
image = "sha256:b04f04597a1f5fc35beac8ef4b61a2d8080135fdaf3740d476cf50b22d3c70ba"
for case in plan["recipes"]:
    folder = OUT / case["id"]
    folder.mkdir()
    source = folder / "source"
    shutil.copytree(HERE / "source", source)
    changed = base_fixture
    for recipe in case["recipe"]:
        old, new = recipe["before_utf8"].encode(), recipe["after_utf8"].encode()
        assert changed.count(old) == recipe["required_count"] == 1
        changed = changed.replace(old, new, 1)
    assert sha(changed) == case["expected_mutant_fixture_sha256"]
    assert sha(ast.dump(ast.parse(changed), include_attributes=False).encode()) == case["whole_mutant_AST_sha256"]
    (source / fixture).write_bytes(changed)
    mutant_pins = dict(pins)
    mutant_pins[fixture] = sha(changed)
    assert {p.relative_to(source).as_posix(): sha(p.read_bytes()) for p in source.rglob("*") if p.is_file()} == mutant_pins
    shutil.copyfile(HERE / "run_causal_inner_v1.py", folder / "run_inner.py")
    (folder / "pins.json").write_bytes((json.dumps(mutant_pins, indent=2) + "\n").encode())
    (folder / "case.json").write_bytes((json.dumps(case, indent=2) + "\n").encode())
    name = "frame-causal-" + uuid.uuid4().hex[:12]
    command = ["docker", "run", "--rm", "--pull=never", "--name", name, "--label", "codex.task=canonical-frame-causal7-01a16039", "--platform", "linux/amd64", "--network", "none", "--read-only", "--user", "1000:1000", "--memory", "512m", "--pids-limit", "128", "--cap-drop", "ALL", "--security-opt", "no-new-privileges", "--tmpfs", "/tmp:rw,exec,mode=1777,size=268435456", "--mount", "type=bind,source=" + str(source) + ",target=/prototype,readonly", "--mount", "type=bind,source=" + str(folder) + ",target=/control,readonly", "--workdir", "/prototype", "--env", "PYTHONUTF8=1", "--env", "LANG=C.UTF-8", "--env", "TZ=UTC", "--entrypoint", "/opt/venv/bin/python", image, "-I", "-B", "-X", "utf8=1", "/control/run_inner.py", "B", "x86_64", case["target"]]
    start = {"command": command, "case": case, "expected_single_nodeid": case["target"], "source_pins": mutant_pins, "release_sha256": sha(release_path.read_bytes()), "metadata_sha256": sha(plan_raw), "host_sha256": sha(Path(__file__).read_bytes()), "inner_sha256": sha((folder / "run_inner.py").read_bytes())}
    (folder / "start.json").write_bytes((json.dumps(start, indent=2) + "\n").encode())
    print(json.dumps({"started": case["id"], "target": case["target"]}), flush=True)
    started = time.monotonic()
    try:
        done = subprocess.run(command, capture_output=True, timeout=180, check=False)
        stdout, stderr, code = done.stdout, done.stderr, done.returncode
    except subprocess.TimeoutExpired as error:
        stdout, stderr, code = error.stdout or b"", error.stderr or b"", -999
        cleanup = subprocess.run(["docker", "stop", "--time", "2", name], capture_output=True, timeout=10)
        (folder / "timeout-stop.stdout").write_bytes(cleanup.stdout)
        (folder / "timeout-stop.stderr").write_bytes(cleanup.stderr)
    (folder / "stdout.txt").write_bytes(stdout)
    (folder / "stderr.txt").write_bytes(stderr)
    proof = None
    for line in stdout.decode("utf-8", errors="backslashreplace").splitlines():
        if line.startswith("FRAME_HOOK_BASE64 "):
            (folder / "hook.json").write_bytes(base64.b64decode(line.split(" ", 1)[1], validate=True))
        elif line.startswith("FRAME_XML_BASE64 "):
            (folder / "junit.xml").write_bytes(base64.b64decode(line.split(" ", 1)[1], validate=True))
        elif line.startswith("FRAME_RESULT "):
            proof = json.loads(line.split(" ", 1)[1])
    stable = all(sha((HERE / "source" / rel).read_bytes()) == h for rel, h in pins.items()) and all(sha((source / rel).read_bytes()) == h for rel, h in mutant_pins.items())
    original_stable = all(sha((ROOT / rel).read_bytes()) == h for rel, h in pins.items() if rel not in {fixture, plan["unchanged_test_path"]})
    hook = json.loads((folder / "hook.json").read_bytes()) if (folder / "hook.json").exists() else None
    valid_single = hook is not None and hook["collected"] == [case["target"]] and hook["deselected"] == [] and all(r["outcome"] == "passed" for r in hook["collection_reports"]) and all(r["outcome"] == "passed" for r in hook["reports"] if r["when"] in {"setup", "teardown"})
    if valid_single:
        valid_single = len(hook["reports"]) == 3 and all(len([r for r in hook["reports"] if r["when"] == phase and r["nodeid"] == case["target"]]) == 1 for phase in ["setup", "call", "teardown"])
    if proof is not None:
        valid_single = valid_single and proof["collected"] == proof["unique"] == 1 and proof["source_before"] == proof["source_after"] == mutant_pins and proof["exit"] == proof["session_exit"] == code
    incidental = b"TypeError:" in stdout or b"ImportError:" in stdout or b"ModuleNotFoundError:" in stdout
    status = "OBSERVED_FAILED_NEEDS_CAUSAL_RAW_AUDIT" if code == 1 else "SURVIVOR_ZERO_KILL_CREDIT" if code == 0 else "INFRASTRUCTURE_STOP"
    if not stable or not original_stable or not valid_single or proof is None or incidental:
        status = "INVALID_OR_INFRASTRUCTURE_STOP_NO_KILL_CREDIT"
    record = {"id": case["id"], "status": status, "exit": code, "seconds": round(time.monotonic() - started, 3), "source_stable": stable, "originals_stable": original_stable, "single_exact_ID": valid_single, "incidental_type_import_error": incidental, "proof": proof, "source_before": mutant_pins, "source_after": {rel: sha((source / rel).read_bytes()) for rel in mutant_pins}, "stdout_sha256": sha(stdout), "stderr_sha256": sha(stderr), "kill_credit": "NONE_PENDING_ROOT_AND_PEER_CAUSAL_AUDITS"}
    (folder / "receipt.json").write_bytes((json.dumps(record, indent=2) + "\n").encode())
    records.append({"id": case["id"], "status": status, "receipt_sha256": sha((folder / "receipt.json").read_bytes())})
    print(json.dumps({"terminal": case["id"], "exit": code, "status": status}), flush=True)
    if "STOP" in status:
        break
(OUT / "terminal.json").write_bytes((json.dumps({"status": "FINITE7_TERMINAL_NEEDS_DUAL_CAUSAL_AUDIT" if len(records) == 7 and not any("STOP" in r["status"] for r in records) else "STOP_PRESERVED_NO_CONTINUATION", "metadata_sha256": sha(plan_raw), "release_sha256": sha(release_path.read_bytes()), "records": records, "baseline52_rerun": False, "kill_credit": "NONE_PENDING_CAUSAL_AUDITS"}, indent=2) + "\n").encode())
