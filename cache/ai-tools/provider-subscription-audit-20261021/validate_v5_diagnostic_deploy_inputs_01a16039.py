"""Local pre-copy check only; never contacts router or launches an installation."""
import hashlib
import json
from pathlib import Path
import subprocess
import sys
import time

root = Path(__file__).resolve().parent
candidate = root / "candidates-v5-diagnostic"
expected = {
    "install_verified_dsh.py": "7188ab7141132a61a6e0c1341b84d608acc96ab46b43e737f742aa067cd97529",
    "test_install_verified_dsh.py": "09f92109ce824ed8d0c844a016d35ad4d9d5c2aea89f12a252e0e567794c1e40",
    "previous-v1-records.json": "a1fe5dbe3d2fa0d980ac71e0459c31294d0fe9c1f1e0bc678a966e28eb5dd17e",
}
sha = lambda p: hashlib.sha256(p.read_bytes()).hexdigest()
read = lambda p: json.loads(p.read_text(encoding="utf-8"))
assert all(sha(candidate / name) == digest for name, digest in expected.items())
assert read(root / "frozen-v5-diagnostic-pins.json") == expected
packet_path = root / "v5-diagnostic-candidate-packet-01a16039.json"
assert sha(packet_path) == "bb574f58bd7a73341db425408fd7677e388af9be594f637d5d7aa5374a5e5413"
packet = read(packet_path)
assert packet["candidate_pins"] == expected
assert packet["status"] == "CACHE_ONLY_CANDIDATE_LOCAL_PROOFS_PASS_PENDING_INDEPENDENT_REVIEW"
for name, digest in packet["evidence_pins"].items():
    assert sha(root / name) == digest, name
for mode, pinned in packet["validation"]["receipts"].items():
    receipt_path = root / pinned["path"]
    assert sha(receipt_path) == pinned["sha256"]
    receipt = read(receipt_path)
    assert receipt["exit"] == 0 and receipt["candidate_pins"] == expected
    assert receipt["source_or_identity_injection_into_actual_CLI"] is False
    for name, digest in receipt["raw_sha256"].items():
        assert sha(root / name) == digest
    if mode != "windows-tests":
        assert receipt["image_id"] == "sha256:6be338f89ab4a3dff7328ad516db6cceb970f0dbf5c1e407f4ddb125bf79445e"
        assert receipt["network"] == "none" and receipt["account_mounts"] is False
assert sha(root / "install_verified_dsh.py") == "fe6ef143bb4bc8df9f7eab175fa9b013b73e90b40caa0b6a2440bc0d5420bedf"
assert sha(root / "candidates-v4f/install_verified_dsh.py") == "fe6ef143bb4bc8df9f7eab175fa9b013b73e90b40caa0b6a2440bc0d5420bedf"
wheel = root.parent / "dsh-account-router-20261021/deepseek_harness_runtime_bin-0.2.1rc2-py3-none-manylinux_2_28_aarch64.whl"
assert not wheel.is_symlink() and wheel.is_file() and wheel.stat().st_size == 96833408
digest = hashlib.sha256()
with wheel.open("rb") as stream:
    while block := stream.read(1048576):
        digest.update(block)
assert digest.hexdigest() == "71ed869e3e9a0e3ea398521730889d2d7e154767834165f1553755818e3f2a78"
result = subprocess.run(
    [sys.executable, "-I", "-S", "-B", str(candidate / "test_install_verified_dsh.py")],
    cwd=root, capture_output=True, timeout=120,
)
assert all(sha(candidate / name) == digest for name, digest in expected.items())
stem = "v5-diagnostic-precopy-" + str(time.time_ns())
raws = {}
for suffix, data in ((".stdout", result.stdout), (".stderr", result.stderr)):
    path = root / (stem + suffix)
    with path.open("xb") as output:
        output.write(data)
    raws[path.name] = sha(path)
receipt = {
    "exit": result.returncode, "candidate_pins": expected, "host": sys.platform,
    "public_wheel_sha256": digest.hexdigest(), "raw_sha256": raws,
    "prior_exact_Linux76_and_actual_CLI_missing_full_raws_verified": True,
    "packet_sha256": sha(packet_path), "router_commands": 0,
    "source_or_identity_injection_into_actual_CLI": False,
    "synthetic_historical_v1_fixture": True,
    "scope": "This local pre-copy check is not independent review, live router authority, deployment or install success.",
}
with (root / (stem + ".json")).open("x", encoding="utf-8") as output:
    output.write(json.dumps(receipt, indent=2)+"\n")
print("Pinned v5 candidate/public wheel, local Linux76 and actual CLI raws verified.")
print(result.stderr.decode(errors="replace")[-450:])
raise SystemExit(result.returncode)
