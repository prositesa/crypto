"""Additive closed DATA builder proof; immutable delivered issuer is byte-held."""
import hashlib
import json
import subprocess
from pathlib import Path

C = Path("C:/Users/NSDAA/CRYPTO")
W = C / ".claude/worktrees/p6-default-portal-ca-01a20b61"
O = C / ".cache/integration/p6-default-native-control-01a20b61/v1/issuer-source"
FIRST = O / "tests/unit/service/default_ca_native_issuer.py"
P = O / "tests/unit/service/default_ca_native_inputs.py"
if hashlib.sha256(FIRST.read_bytes()).hexdigest() != "e94ecd00f3eae8a9507d7b5fb7b74b2c73b0f64b2173c2cb0038009d863624bf":
    raise RuntimeError("immutable delivered issuer changed")
results = {}
for name, argv in (
    ("ruff", [str(C / ".venv/Scripts/ruff.exe"), "check", str(P)]),
    ("format", [str(C / ".venv/Scripts/ruff.exe"), "format", "--check", str(P)]),
    ("mypy", [str(C / ".venv/Scripts/mypy.exe"), "--strict", str(P)]),
):
    done = subprocess.run(argv, cwd=W, capture_output=True, timeout=300)
    (O / ("inputs-" + name + ".stdout.txt")).write_bytes(done.stdout)
    (O / ("inputs-" + name + ".stderr.txt")).write_bytes(done.stderr)
    results[name] = done.returncode
    if done.returncode:
        raise RuntimeError("closed native DATA inputs static refused")
result = {"status": "CACHE_ADDITIVE_STATIC_GREEN_UNREVIEWED_UNRUN", "source7012": True,
    "issuer_e94ecd00_bytes_held": True, "inputs_sha256": hashlib.sha256(P.read_bytes()).hexdigest(),
    "static1": results, "API": "declared_public_records(authenticated_installed_source_basis:bytes)->fixed_original_path_to_publicbytes",
    "pins": "exact declared canonical sbgk1a/bench2b PA1 DATA from tests/safebox/gate/test_held_pins.py + test_bound_start.py; actual parse_held_pins/require_init_pins, no ADV12 native credit",
    "basis": "Caller must use actual original authenticated installed source basis/census from original IMAGE/role machinery; no invented empty census, active config or bootstrap.toml read.",
    "fixed_layout_helper": "fixed_layout()->original parent ownership/mode requirements; creates/repairs NOTHING",
    "original_listener_paths": ["/run/trader-sbox/sbox.sock", "/run/sbox-local/root.sock", "/run/sbox-local/web.sock", "/run/trader-attest/attest.sock"],
    "additional_actual_start_files": "Original sbx.serve creates journal, real bound sbox.db tables/Outbox/device stores and guard stars.db inside declared /data/sb/state; production-layout local status/journal metadata in /run/sbox-local. The full installed trader_safebox data/MANIFEST/ceilings/ladders/templates/dependency files stay immutable through original role machinery.",
    "no_authentication_bypass": "Actual verify_bound_state/Root0400 metadata3/nativeUID1010/NNP/caps/SO_PEERCRED and original root tls.portal_leaf matrix unchanged. This is bound issuer mechanism, not original full IMAGE/confirmed-slot/SF1 or phase acceptance.",
    "runtime": "UNRUN", "native_jobs": 0, "default_acceptance": "OPEN"}
(O / "ISSUER-INPUTS-ADDITIVE.json").write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
print(json.dumps({"inputs_sha256": result["inputs_sha256"], "static1": results, "issuer_e94_held": True}))
