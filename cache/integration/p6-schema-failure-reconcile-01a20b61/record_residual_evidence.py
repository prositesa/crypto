"""Source-only and byte-pinned terminal evidence; no product imports or probing."""
import ast
import hashlib
import json
from pathlib import Path
import subprocess

O = Path(__file__).resolve().parent
R = Path("C:/Users/NSDAA/CRYPTO/.claude/worktrees/p6-service-observers-01a20b61")
H = "4c2399027f0b965601146b8a547e6bbeddbb40fd"
log_path = O.parent / "p6-phase-join-01a20b61/4c-terminal-inspection-v1/pytest-B.log"
raw = log_path.read_bytes()
digest = hashlib.sha256(raw).hexdigest()
assert digest == "d2dc40da919baffedae64501d64c2151c2d04b287d03e4b368ae157cd2198219"
text = raw.decode()


def source(path: str) -> bytes:
    return subprocess.check_output(["git", "-C", str(R), "show", H + ":" + path])


wire = ast.parse(source("src/trader_domain/health_wire.py"))
actual_verbs = ast.literal_eval(next(n for n in wire.body if isinstance(n, ast.AnnAssign) and isinstance(n.target, ast.Name) and n.target.id == "READ_ONLY_VERBS").value)
health = next(n for n in wire.body if isinstance(n, ast.ClassDef) and n.name == "CoreHealth")
actual_fields = sorted(n.target.id for n in health.body if isinstance(n, ast.AnnAssign))
selfcheck = ast.parse(source("src/trader/sys/service/selfcheck.py"))
function = next(n for n in selfcheck.body if isinstance(n, ast.FunctionDef) and n.name == "check")
conditions = function.body[1].body
old_verbs = ast.literal_eval(conditions[1].test.comparators[0])
old_fields = sorted(ast.literal_eval(conditions[2].test.comparators[0]))
assert actual_verbs != old_verbs and actual_fields == old_fields
traces = {}
for name in (
    "test_service_pending_observation_retains_same_startup_on_cancel_until_release",
    "test_the_module_reaches_no_store_brain_vault_or_socket",
    "test_selfcheck_validates_metadata_without_opening_content",
    "test_selfcheck_cli_is_guarded_and_accepts_no_key_descriptor",
):
    lines = text.splitlines(True)
    index = next(i for i, line in enumerate(lines) if line.startswith("_") and name in line)
    end = next((i for i in range(index + 1, len(lines)) if lines[i].startswith("_") or lines[i].startswith("=========================== short test summary")), len(lines))
    traces[name] = "".join(lines[index:end])
assert "observed.wait(), timeout=5" in traces["test_service_pending_observation_retains_same_startup_on_cancel_until_release"]
assert "'types'" in traces["test_the_module_reaches_no_store_brain_vault_or_socket"]
proof = {
    "status": "TERMINAL_AND_AST_FIRST_CAUSE_PROOF_RUNTIME_UNRUN",
    "head": H, "log_sha256": digest,
    "selfcheck": {"actual_public_verbs": actual_verbs, "retired_runtime_census": old_verbs,
                  "unconditional_false_at_old_verb_census": True,
                  "CoreHealth_fields_match_old_census": actual_fields,
                  "repair": "Remove both cancelled own-code census conditions and unused import; no replacement tuple/count/authority.",
                  "vault_OS_path_guards": "AST exact held; no metadata reads outside original source test fixtures performed"},
    "pending": {"primary": "observed.wait5s expires before original8s observation wait yields Heartbeat",
                "secondary": "No service.cancel reached after primary, so finally releases un-cancelled startup and reaches a different FakeWiring server assertion. Preserve that existing closure and noSocket assertions; change only the measured observer wait."},
    "operating": {"primary": "Only retired expected 'types' import absent, with all actual behavioral paths unchanged",
                  "repair": "Replace full own-code import inventory with the original real forbidden brain/vault/socket dependency intent; preserve import extraction and all other behavior tests."},
    "actual_traces": traces,
    "unchanged_source_pins": {p: hashlib.sha256(source(p)).hexdigest() for p in ("src/trader/sys/service/app.py", "src/trader/sys/service/execution_bootstrap.py", "src/trader/sys/service/operating_reader.py", "src/trader_domain/health_wire.py", "tests/unit/service/test_selfcheck.py")},
}
destination = O / "residual-v1/TERMINAL-CAUSES.json"
assert not destination.exists()
destination.write_bytes((json.dumps(proof, indent=2, sort_keys=True) + "\n").encode())
print(json.dumps({"sha256": hashlib.sha256(destination.read_bytes()).hexdigest(), "actual_public_verbs": actual_verbs, "old_selfcheck_verbs": old_verbs}))
