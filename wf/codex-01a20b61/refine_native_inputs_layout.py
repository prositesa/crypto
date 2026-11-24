"""Retain v1 proposal bytes then use actual original0755 mount-parent contract."""
import hashlib
import json
import subprocess
from pathlib import Path

C = Path("C:/Users/NSDAA/CRYPTO")
W = C / ".claude/worktrees/p6-default-portal-ca-01a20b61"
O = C / ".cache/integration/p6-default-native-control-01a20b61/v1/issuer-source"
P = O / "tests/unit/service/default_ca_native_inputs.py"
raw = P.read_bytes()
if hashlib.sha256(raw).hexdigest() != "676064e377a3109b6a5d45ae64d6e6ef09977c2fcbe2c824ebb97f475c7a36cb":
    raise RuntimeError("exact prior additive input proposal required")
saved = O / "input-versions/676064e3"
saved.mkdir(parents=True, exist_ok=False)
(saved / P.name).write_bytes(raw)
for name in ("ISSUER-INPUTS-ADDITIVE.json", "inputs-ruff.stdout.txt", "inputs-ruff.stderr.txt", "inputs-format.stdout.txt", "inputs-format.stderr.txt", "inputs-mypy.stdout.txt", "inputs-mypy.stderr.txt"):
    (saved / name).write_bytes((O / name).read_bytes())
old = b'"/data/sb": (0, 0, 0o711),'
new = b'"/data/sb": (0, 0, 0o755),'
if raw.count(old) != 1:
    raise RuntimeError("one original parent-mode correction required")
P.write_bytes(raw.replace(old, new, 1))
results = {}
for name, argv in (
    ("ruff", [str(C / ".venv/Scripts/ruff.exe"), "check", str(P)]),
    ("format", [str(C / ".venv/Scripts/ruff.exe"), "format", "--check", str(P)]),
    ("mypy", [str(C / ".venv/Scripts/mypy.exe"), "--strict", str(P)]),
):
    done = subprocess.run(argv, cwd=W, capture_output=True, timeout=300)
    (O / ("inputs-v2-" + name + ".stdout.txt")).write_bytes(done.stdout)
    (O / ("inputs-v2-" + name + ".stderr.txt")).write_bytes(done.stderr)
    results[name] = done.returncode
    if done.returncode:
        raise RuntimeError("actual mount-parent contract proposal static refused")
receipt = json.loads((O / "ISSUER-INPUTS-ADDITIVE.json").read_bytes())
receipt.update(inputs_sha256=hashlib.sha256(P.read_bytes()).hexdigest(), static1=results,
    correction="One /data/sb parent mode0711->actual0755 from safebox_state original mount checks and confirmed_slot._private_mount; no runtime or privilege bypass.",
    prior676_source_and_receipt_saved=str(saved))
(O / "ISSUER-INPUTS-ADDITIVE-v2.json").write_text(json.dumps(receipt, indent=2) + "\n", encoding="utf-8")
print(json.dumps({"inputs_v2_sha256": receipt["inputs_sha256"], "static1": results, "issuer_e94_held": True}))
