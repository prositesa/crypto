"""Read-only bounded Windows-vs-Linux deployment/dependency/placement inventory."""

import hashlib
import json
import re
import subprocess
import tomllib
from pathlib import Path

ROOT = Path("C:/Users/NSDAA/CRYPTO")
WT = ROOT / ".claude/worktrees/kimi-p6-chatgpt"
OUT = ROOT / ".cache/continuation-20261024/windows-runtime-audit/deploy-config-locks"
pattern = re.compile(r"windows|win32|win_amd|mswin|msvcrt|pywin|powershell|\.exe\b|winreg|credential.manager|job object", re.IGNORECASE)
paths = sorted({
    *(path for directory in (ROOT / "deploy", ROOT / "config", ROOT / "deps/locks") for path in directory.rglob("*") if path.is_file() and not any(term in path.name.lower() for term in (".env", ".pem", ".key", ".p12", ".pfx"))),
    ROOT / "pyproject.toml", ROOT / "requirements.lock", ROOT / "deps/README.md",
    ROOT / "deps/lock-manifest.json", ROOT / "bootstrap.example.toml",
    ROOT / "src/trader_dash/__init__.py", ROOT / "src/trader_harness/supervisor/__init__.py",
    WT / "src/trader_harness/supervisor/__init__.py", WT / "src/trader_harness/supervisor/env.py",
    WT / "src/trader_harness/supervisor/runner.py", WT / "src/trader_safebox/attestd/server.py",
})


def sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


before = {str(path): sha(path.read_bytes()) for path in paths}
matches = []
for path in paths:
    for number, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
        if pattern.search(line):
            matches.append({"path": str(path), "line": number, "text": line})
project = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))
runtime_groups = {name: values for name, values in project["project"]["optional-dependencies"].items() if name != "dev"}
assert not any(pattern.search(requirement) for requirements in runtime_groups.values() for requirement in requirements)
assert project["project"]["classifiers"][1] == "Operating System :: POSIX :: Linux"
lock_manifest = json.loads((ROOT / "deps/lock-manifest.json").read_text(encoding="utf-8"))
wheels = [wheel for rows in lock_manifest["locks"].values() for row in rows for wheel in row["wheels"]]
bad_wheels = [wheel for wheel in wheels if re.search(r"win32|win_amd|win_arm|windows", wheel["wheel"], re.IGNORECASE)]
assert bad_wheels == []
lock_hits = [row for row in matches if "/deps/locks/" in row["path"].replace("\\", "/") or row["path"].endswith("requirements.lock") or row["path"].endswith("lock-manifest.json")]
assert lock_hits == []
after = {str(path): sha(path.read_bytes()) for path in paths}
assert before == after
findings = [
    {"id": "STALE-CREDMAN-GUIDANCE", "classification": "CONFIRMED_OUTDATED_WINDOWS_TEXT_NOT_A_DEPENDENCY_DECLARATION", "locations": [{"path": "pyproject.toml", "lines": [350, 377, 386, 459]}], "fact": "Active import-contract names/guidance still describe Vault reading Windows Credential Manager/DPAPI and win32cred. Actual forbidden_modules deny boundaries are not installed runtime dependencies. This text conflicts with the same file's explicit Linux-only port and removed-pywin32 statement.", "minimal_followup": "ROOT/KR4 coordinate naming/guidance cleanup after actual source reach review; preserve deny boundaries and do not add a Windows runtime dependency or blanket allowance."},
    {"id": "STALE-JOB-OBJECT-STUB", "classification": "CONFIRMED_OUTDATED_CANONICAL_INERT_DOCSTRING_ALREADY_REPLACED_IN_PR13", "locations": [{"path": "src/trader_harness/supervisor/__init__.py", "lines": [1]}, {"path": ".claude/worktrees/kimi-p6-chatgpt/src/trader_harness/supervisor/__init__.py", "lines": [1, 3, 6]}, {"path": ".claude/worktrees/kimi-p6-chatgpt/src/trader_harness/supervisor/runner.py", "lines": [3, 62, 68, 204, 206]}], "fact": "Canonical stub says Job Object supervisor (Windows concept) but contains no implementation. Existing PR13 typed B6 component uses AMEND6 attestd/IMAGE execution ownership and an explicit unavailable-backend refusal. It does not install Windows process machinery.", "minimal_followup": "Reuse the already-written PR13 component through its existing review/integration; do not recreate B6 or treat the old canonical placeholder as the target architecture."},
    {"id": "LEGACY-DISTRIBUTION-NAME", "classification": "LEGACY_LABEL_NOT_OS_REQUIREMENT", "locations": [{"path": "pyproject.toml", "lines": [10, 11, 23, 25, 32]}], "fact": "Distribution remains trader-desktop; neighboring comment explicitly calls package/distribution names placeholders, while description and classifier say Linux/router. Label is not a Windows runtime requirement.", "minimal_followup": "Clarify legacy naming if useful; no package rename/dependency change justified by this audit alone."},
    {"id": "UI-HOST-AMBIGUITY", "classification": "PLACEMENT_CLARIFICATION_NOT_CONFIRMED_WINDOWS_REQUIREMENT", "locations": [{"path": "pyproject.toml", "lines": [53, 58, 77, 78, 79]}, {"path": "bootstrap.example.toml", "lines": [1, 3, 4, 29]}, {"path": "src/trader_dash/__init__.py", "lines": [1, 3, 4]}], "fact": "Local web UI/127.0.0.1 wording does not name a Windows host. Bootstrap explicitly belongs inside the Linux router container; the dash package is an inert Phase17 stub. FastAPI/Starlette/Uvicorn are declared, former PySide6 UI shell was removed. Actual portal/forwarding/deployment is not shown here.", "minimal_followup": "Document router/container loopback or the approved service access path when implemented; a laptop browser client must not be described as hosting product runtime. Do not invent an existing portal route."},
]
positive = [
    {"path": "pyproject.toml", "lines": [25, 28, 32, 77, 78, 79, 204, 205], "fact": "Product description/classifier/mypy platform explicitly Linux; pywin32/PySide6 removed."},
    {"path": "config/settings/defaults.export.toml", "lines": [120, 121, 122, 123], "fact": "Harness identity/root explicitly Linux trader uid1000 and /home/trader."},
    {"path": "bootstrap.example.toml", "lines": [1, 3, 15, 16, 17, 32], "fact": "Only safe example read; Linux absolute paths and unix_socket/loopback service endpoint, no actual bootstrap/auth files opened."},
    {"path": "deploy/router/Dockerfile", "lines": [1, 2, 18, 58, 66, 77], "fact": "Pinned Linux/arm64 Debian image, Linux shell PID1 entrypoint, SSH22. No Windows executable at runtime."},
    {"path": "deploy/router/entrypoint.sh", "lines": [1, 407, 429], "fact": "POSIX shell launches Linuxsshd; no Windows host-process launcher."},
    {"path": ".claude/worktrees/kimi-p6-chatgpt/src/trader_safebox/attestd/server.py", "lines": [74, 80, 191], "fact": "Current component uses Linux SO_PEERCRED/AF_UNIX and start_unix_server; trusted concrete executor still required."},
]
allowed = [
    {"path": "deploy/router/README.md", "lines": [15, 19, 40], "fact": "Docker Desktop/buildx, certutil and .venv/Scripts/python.exe are expressly build/export conversion commands on the development laptop, not image/product runtime."},
    {"path": "pyproject.toml", "lines": [258, 259], "fact": "Windows-only/realCredentialManager pytest marker descriptions are legacy test classification, not a Linux dependency grant. Actual old source import reach is KR4's separate audit."},
    {"path": "deps/README.md", "lines": [8, 15, 16, 24, 38, 40, 79, 115], "fact": "Records Windows removal, historical throwaway test and Linux lock resolution/refusal of Windows-only distributions; not a runtime requirement."},
]
receipt = {
    "status": "BOUNDED_DEPLOY_CONFIG_LOCK_PLACEMENT_AUDIT_COMPLETE_WITH_EXACT_STALE_TEXT",
    "canonical_head_observed": subprocess.run(["git", "rev-parse", "HEAD"], cwd=ROOT, check=True, capture_output=True, text=True).stdout.strip(),
    "scope": "deploy/, config/, pyproject, requirements and process locks/manifest, safe bootstrap example, canonical UI/supervisor stubs and existing PR13 supervisor/server placement only. Not a whole-src Windows API/import reach audit.",
    "file_count": len(paths),
    "all_before_after_pins_exact": True,
    "file_pins": before,
    "raw_windows_term_matches": matches,
    "findings": findings,
    "positive_Linux_target_evidence": positive,
    "allowed_laptop_development_or_historical_test_mentions": allowed,
    "declared_runtime_groups": runtime_groups,
    "runtime_lock_windows_matches": lock_hits,
    "lock_manifest_targets": lock_manifest["targets"],
    "runtime_lock_count": len(list((ROOT / "deps/locks").glob("*.lock"))),
    "manifest_wheel_records_inspected": len(wheels),
    "Windows_wheel_records": bad_wheels,
    "deployment_limit": {"locations": [{"path": "deploy/router/Dockerfile", "lines": [7, 8, 66, 77]}], "fact": "Existing trader-vps base image explicitly does NOT install the trading product/CLI runtime and launches SSH only. Full core/risk/execution/storage/portal/brain/sbox/workshop deployment remains incomplete. That is no evidence they should run on Windows, nor proof all planned containers already exist."},
    "no_blanket_claim": "No Windows requirement found in these deployment/runtime dependency declarations. Confirmed stale Windows language exists. Actual legacy Windows production import reach is assigned to KR4; this audit does not certify the entire source Windows-free or declare full Phase5/6/router deployment complete.",
    "no_credential_files_product_imports_network_tests_deploy_source_docs_Git_index_mutations": True,
    "ROOT_owns_docs_and_sharedmemory_followup": True,
}
OUT.mkdir(parents=True, exist_ok=True)
destination = OUT / "receipt.json"
assert not destination.exists()
destination.write_text(json.dumps(receipt, indent=2, sort_keys=True) + "\n", encoding="utf-8")
print(json.dumps({"receipt": str(destination), "sha256": sha(destination.read_bytes()), "files": len(paths), "runtime_locks": receipt["runtime_lock_count"], "wheel_records": len(wheels), "Windows_wheels": 0, "status": receipt["status"]}))
