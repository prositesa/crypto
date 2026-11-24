"""Read-only Git/AST audit; this file never imports or executes product modules."""

import ast
import hashlib
import json
import subprocess
import tomllib
from datetime import UTC, datetime
from pathlib import Path

ROOT = Path("C:/Users/NSDAA/CRYPTO")
OUT = Path(__file__).parent


def git(*words: str) -> bytes:
    return subprocess.run(["git", *words], cwd=ROOT, check=True, capture_output=True).stdout


def digest(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


head = git("rev-parse", "81dd5fdb").decode().strip()
heads = {}
for name, ref in {
    "producer": "f1302c750e",
    "canary": "b7f996ed01",
    "version": head,
    "portal": "586da4d173",
    "phase_join": "332881845f",
    "canonical_main_at_read": "main",
}.items():
    exact = git("rev-parse", ref).decode().strip()
    result = subprocess.run(
        ["git", "grep", "-n", "-E", "create_signed_export|publish_export|ApprovalKeyProducer", exact, "--", "src", "deploy", "scripts"],
        cwd=ROOT, check=False, capture_output=True,
    )
    assert result.returncode in {0, 1}, result.stderr
    heads[name] = {"head": exact, "named_reference_search": result.stdout.decode().splitlines()}

paths = {
    "src/trader_safebox/attestd/export.py": ["canonical_statement", "validate_archive", "SignedExport", "create_signed_export", "publish_export"],
    "src/trader_safebox/approve/keys.py": ["ApprovalKeyProducer"],
    "src/trader_safebox/vault/init_owner.py": ["initialize", "BoundState", "verify_bound_state"],
    "src/trader_safebox/sbx.py": ["bootstrap_bound", "_root_table"],
    "src/trader_safebox/ledger.py": ["LedgerKind", "LedgerTransaction", "Ledger"],
    "src/trader_safebox/gate/rootsock.py": ["serve_root", "serve_root_init"],
    "src/trader_safebox/gate/admission.py": ["AcceptedConnection"],
    "src/trader_safebox/fsio.py": ["WritePolicy", "write_atomic"],
    "deploy/router/brain_cli_install.py": ["_report", "install_tree", "list_installed"],
    "deploy/router/brain_root_policy.py": ["RootPolicy", "tree_sha256"],
    "deploy/router/brain_release.py": ["verify_snapshot", "read_export", "_pin_and_sequence", "_check_sequence", "load_verified_release"],
    "deploy/router/supervisor_image.py": ["verified_brain_release", "_sbox_init", "_sbox_program"],
    "scripts/deploy/build_sbox_bootstrap.py": ["distribution"],
    "scripts/deploy/build_image_context.py": [],
    "deploy/router/Dockerfile": [],
    "src/trader_safebox/data/peers.toml": [],
    "src/trader_safebox/attestd/data/deciders.toml": [],
    "src/trader_safebox/data/MANIFEST.toml": [],
}
inputs = []
for path, names in paths.items():
    data = git("show", f"{head}:{path}")
    anchors = []
    if names:
        tree = ast.parse(data)
        for name in names:
            matching = [node for node in ast.walk(tree) if isinstance(node, (ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef)) and node.name == name]
            assert len(matching) == 1, (path, name, len(matching))
            node = matching[0]
            anchors.append({"name": name, "line": node.lineno, "end_line": node.end_lineno, "ast_sha256": digest(ast.dump(node, include_attributes=False).encode())})
    inputs.append({"path": path, "git_blob": git("rev-parse", f"{head}:{path}").decode().strip(), "sha256": digest(data), "bytes": len(data), "anchors": anchors})

table = tomllib.loads(git("show", f"{head}:src/trader_safebox/attestd/data/deciders.toml").decode())
claude = next(row for row in table["profiles"] if row["provider"] == "claude_cli")
assert claude["tree_sha256"] == ""
assert claude["version"] == "2.1.292"
record = {
    "utc": datetime.now(UTC).isoformat(),
    "status": "SOURCE_CONTRACT_DESIGN_NOT_IMPLEMENTED_OR_ACCEPTED",
    "head": head,
    "heads_searched": heads,
    "search_limit": "Named source-reference search of src/deploy/scripts at each frozen Git head. Results contain primitive definitions/imports only; no actual production caller or confirmed-slot owner was found. Not an assertion about unknown dynamic code.",
    "inputs": inputs,
    "claude_current_profile": {key: claude[key] for key in ("provider", "runner_uid", "cli_uid", "binary", "version", "tree_sha256", "outer_timeout_ms")},
    "image_approved_expected_tree_sha256": "4e07572b4c67375cb0821c15dd042fcc62e9f2102a02c0113c0e035830725238",
    "observations": [
        "CLI installer only installs/measures an immutable IMAGE-approved tree; report states activated=false/executed=false.",
        "SafeBox deciders Claude tree_sha256 is empty; RootPolicy cannot select it.",
        "create_signed_export validates archive/manifest then uses an existing in-vault approval key; no candidate-confirmation, sequence allocation or key creation authority.",
        "SafeBox INIT/BoundState and IMAGE bootstrap census explicitly do not confirm a release or confer signing permission.",
        "IMAGE bootstrap build creates a wheel/source census, not an original confirmed release.tar archive.",
        "The existing IMAGE reader requires a real signed export, fixed read-only mount, first-use approval pin, nondecreasing sequence and unchanged signed identity at equal sequence.",
        "Existing normal root.sock handler shape cannot pass a native accepted lease/held FDs through a plain RootHandler mapping; mirror the native InitOwner handling rather than inventing an authority boolean.",
    ],
    "execution": "Only static Git/hash/AST/TOML reads. No product imports/tests, SSH, key/credential reads, install or deployment.",
}
output = OUT / "source-contracts-81dd.json"
output.write_text(json.dumps(record, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
print(json.dumps({"output": str(output), "sha256": digest(output.read_bytes()), "source_files": len(inputs), "heads": len(heads)}, indent=2))
