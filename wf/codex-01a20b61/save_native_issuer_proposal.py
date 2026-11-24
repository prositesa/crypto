"""Save source/static/ABI proposal only; never imports or executes the product fixture."""
import hashlib
import json
import subprocess
from pathlib import Path

C = Path("C:/Users/NSDAA/CRYPTO")
W = C / ".claude/worktrees/p6-default-portal-ca-01a20b61"
O = C / ".cache/integration/p6-default-native-control-01a20b61/v1/issuer-source"
P = O / "tests/unit/service/default_ca_native_issuer.py"
results = {}
for name, argv in (
    ("ruff", [str(C / ".venv/Scripts/ruff.exe"), "check", str(P)]),
    ("format", [str(C / ".venv/Scripts/ruff.exe"), "format", "--check", str(P)]),
    ("mypy", [str(C / ".venv/Scripts/mypy.exe"), "--strict", str(P)]),
):
    done = subprocess.run(argv, cwd=W, capture_output=True, timeout=300)
    (O / (name + ".stdout.txt")).write_bytes(done.stdout)
    (O / (name + ".stderr.txt")).write_bytes(done.stderr)
    results[name] = done.returncode
    if done.returncode:
        raise RuntimeError("CACHE issuer static refused")
result = {"status": "CACHE_SOURCE_STATIC1_GREEN_UNREVIEWED_UNRUN", "source_head": "7012e6137ef057a649a981dd97112153398c6283",
    "source_sha256": hashlib.sha256(P.read_bytes()).hexdigest(), "static1": results,
    "child_argv": ["/opt/sbox-bootstrap/venv/bin/python", "-I", "-B", "/usr/local/lib/trader-vps/native_default_ca.py", "--issuer"],
    "child_role": {"uid": 1010, "gid": 1010, "groups": [], "NNP": 1, "capabilities": 0},
    "original_transports": {"FD3": "actual1010-owned0600 readonly FIFO containing declared synthetic Root key payload, original read_key_intake", "FD4": "/data/sb/releases/INIT_INTENT Root0400 single-link readonly", "FD5": "/data/sb/trust/pins.json Root0400 single-link readonly", "FD6": "/data/sb/releases/INIT_BASIS Root0400 single-link readonly", "extra_control_FDs": []},
    "root_record_builder": "root_public_records(state_id=declared32hex,pins=actual_declared_test_complete_pins_bytes,basis=actual_declared_source_basis_bytes)->dict[fixed_path,public_bytes]",
    "root_setup": ["Original case owner proves fresh owned /data/sb/state and original fixed public/native layout; state is actual1010:1010/0700.", "Root writes original correlated records0:0/0400 and opens read-only before drop; uses original _fork_exec incoming3+metadata4/5/6 (ordinary Supervisor.start('sbox') does not supply them).", "Root creates only declared synthetic sbweb P256 key in its private0600 store using original Root key/CSR producer; exports ONLY public CSR at /run/trader-sbox/native-default-sbweb.csr.pem root0:0/0444, single-link <=4096.", "Fixed native_default_ca.py entry must import this fixture from a literal staged module/file; isolated-I does not inherit tests/PYTHONPATH. No arbitrary module/path/UID interface."],
    "child_setup": ["Original bootstrap._native_process validates real1010/groups/NNP/caps/keyFIFO/metadata; original read_key_intake consumes3.", "Only empty declared fixture state creates FileVault, one synthetic marker, real original initialize authenticated InitIntent/SBOX_INIT/Ledger binding, and one TlsCa.initialize with Root public sbweb CSR.", "Original verify_bound_state builds the real BoundState from all Root-held records, authenticated Vault and full existing Ledger; no fake Bound/DirectLease/admission.", "Original sbx.bootstrap_bound supplies production seams, actual native PA1/root tls.portal_leaf ACL and actual Gate server; native SystemClock only.", "Existing/restart never invokes CA initialize: partial/missing/expired CA refuses; original metadata4/5/6 and key intake retire independently."],
    "public_report": {"path": "/run/trader-sbox/native-default-public.json", "cap": 4096, "secret_fields": [], "fields": ["format", "scope", "uid", "gid", "fresh_fixture_setup", "terminal", "ca_sha256", "native_mono_ns", "native_utc_ns", "portal_issuances", "portal_due_rows"]},
    "limits": ["No fixture/native execution yet; Source17 production/runtime bytes untouched.", "This verifies a real bound issuer mechanism on declared data, not original full IMAGE initialization/confirmation/slot/SF1/default phase acceptance.", "No new issuer/gate verb or response barrier: deterministic lost-reply must use an actual Root request socket disconnect plus retained original Root CSR under existing case ownership; there is no new public issuer control hook.", "Actual365-day/30-day/21-day calendar passage is not faked; original x86 boundaries and native actual clocks/timing remain separate.", "Production operation/retirement budgets remainNone until actual native measurement/review.", "Outer existing180s case owner must contain/reap every actual child/group and clean only its proved owned native layout; no RouterOS/provider/user credentials/trust operations."],
    "native_jobs": 0, "default_acceptance": "OPEN"}
(O / "ISSUER-PROPOSAL.json").write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
print(json.dumps({"source_sha256": result["source_sha256"], "static1": results, "status": result["status"]}))
