"""Fresh ARM64 proof of the FD extension only; unchanged foundation already proven."""
import hashlib
import json
from pathlib import Path
import shutil
import subprocess
import time
import uuid

here = Path(__file__).resolve().parent
packet = json.loads((here / "packet.json").read_bytes())
folder = here / "arm64-extension-run0001"
folder.mkdir()
source = folder / "source"
shutil.copytree(here / "source", source)
sha = lambda p: hashlib.sha256(p.read_bytes()).hexdigest()
pins = {p.relative_to(source).as_posix(): sha(p) for p in sorted(source.rglob("*")) if p.is_file()}
assert pins == packet["current_candidate_pins"]
(folder / "pins.json").write_text(json.dumps(pins, indent=2) + "\n", encoding="utf-8")
shutil.copyfile(here / "pytest.ini", folder / "pytest.ini")
inner = (here / "run_inner.py").read_text(encoding="utf-8")
old = "platform.machine()=='x86_64'"
assert inner.count(old) == 1
inner = inner.replace(old, "platform.machine()=='aarch64'")
old = "leg=sys.argv[2]"
assert inner.count(old) == 1
inner = inner.replace(old, old + "\n    assert sys.flags.utf8_mode == (0 if leg == 'A' else 1)")
old = "'--junitxml='+str(report),'tests/safebox/vault']"
assert inner.count(old) == 1
inner = inner.replace(old, "'--junitxml='+str(report),'tests/safebox/vault/test_key_intake.py','tests/safebox/vault/test_vault_key.py::test_foundation_and_fifo_intake_keep_closed_imports_and_never_open_paths']")
(folder / "run_inner.py").write_text(inner, encoding="utf-8")
image = "sha256:6be338f89ab4a3dff7328ad516db6cceb970f0dbf5c1e407f4ddb125bf79445e"
rows = []
for leg, utf8 in (("B", "1"), ("A", "0")):
    name = "si3-intake-arm64-" + uuid.uuid4().hex[:12]
    argv = ["docker", "run", "--rm", "--pull=never", "--name", name,
            "--label", "codex.task=si3-intake-arm64-01a16039", "--platform", "linux/arm64",
            "--network", "none", "--read-only", "--user", "1000:1000", "--memory", "512m",
            "--cap-drop", "ALL", "--security-opt", "no-new-privileges",
            "--tmpfs", "/tmp:rw,exec,mode=1777,size=268435456",
            "--mount", "type=bind,source=" + str(source) + ",target=/prototype,readonly",
            "--mount", "type=bind,source=" + str(folder) + ",target=/control,readonly",
            "--workdir", "/prototype", "--env", "LC_ALL=" + ("C" if utf8 == "0" else "C.UTF-8"),
            "--entrypoint", "/opt/venv/bin/python", image,
            "-I", "-B", "-X", "utf8=" + utf8, "/control/run_inner.py", "pytest", leg]
    started = time.monotonic()
    done = subprocess.run(argv, capture_output=True, timeout=60, check=False)
    paths = [folder / ("pytest-" + leg + suffix) for suffix in (".stdout.txt", ".stderr.txt")]
    paths[0].write_bytes(done.stdout)
    paths[1].write_bytes(done.stderr)
    row = {"leg": leg, "command": argv, "exit": done.returncode,
           "seconds": round(time.monotonic() - started, 3),
           "raw_sha256": {p.name: sha(p) for p in paths}}
    for line in done.stdout.decode("ascii", errors="backslashreplace").splitlines():
        if line.startswith("SECRET_MASKER_RESULT "):
            row["proof"] = json.loads(line.split(" ", 1)[1])
    rows.append(row)
    print(leg, row["exit"], row.get("proof", {}).get("cases"), row["seconds"], flush=True)
after = {p.relative_to(source).as_posix(): sha(p) for p in sorted(source.rglob("*")) if p.is_file()}
assert after == pins
receipt = {"status": "ARM64_EXTENSION_FOCUSED_PROOF_PENDING_VALIDATION", "image": image,
           "platform": "linux/arm64", "network": "none", "HOME_override": False,
           "root_repo_mount": False, "account_mounts": False, "source_before": pins,
           "source_after": after, "results": rows, "raw_hash_semantics": "literal subprocess byte streams",
           "scope": "Only new complete test_key_intake module plus adapted key/fd import boundary; not a full553 ARM64 rerun or SI3 acceptance.",
           "prior_foundation_ARM64": "Key385 source269d/test3484 and Secret125 remain separate immutable proofs; no mutation credits transferred."}
passed = all(r["exit"] == 0 and r.get("proof", {}).get("cases") == 44 and
             r["proof"]["failures"] == r["proof"]["errors"] == r["proof"]["skips"] == 0 and
             r["proof"]["utf8_mode"] == (0 if r["leg"] == "A" else 1) for r in rows)
receipt["status"] = "PASS_ARM64_FOCUSED44_EACH_A_B" if passed else "RED_PRESERVED"
(folder / "receipt.json").write_text(json.dumps(receipt, indent=2) + "\n", encoding="utf-8")
print(json.dumps({"receipt": str(folder / "receipt.json"), "sha256": sha(folder / "receipt.json"),
                  "status": receipt["status"]}), flush=True)
raise SystemExit(0 if passed else 1)
