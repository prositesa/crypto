"""Secondary platform-doc inventory/proposed ownership only; no tracked edits."""

import hashlib
import json
import re
import subprocess
from pathlib import Path

ROOT = Path("C:/Users/NSDAA/CRYPTO")
CACHE = ROOT / ".cache/continuation-20261024"
OUT = CACHE / "windows-runtime-audit/secondary-docs-proposal"
DOCS = ["docs/SECURITY.md", "docs/DEPLOYMENT_DESKTOP.md", "docs/GLOSSARY.md", "pyproject.toml"]
CLI = ["src/trader/admin/ctl/entry.py", "src/trader/admin/ctl/__main__.py", "src/trader/admin/ctl/app.py", "src/trader/admin/ctl/real_wiring.py"]
pattern = re.compile(r"Windows|Win32|DPAPI|Credential Manager|Job Object|named pipe|PySide6|Task Scheduler|pythonw\.exe|SetThreadExecutionState|W32Time|w32tm|WSL2|InteractiveToken|Hyper-V", re.IGNORECASE)


def sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


preimages = {relative: (ROOT / relative).read_bytes() for relative in DOCS + CLI}
inventory = {}
for relative in DOCS:
    heading = ""
    hits = []
    for number, line in enumerate(preimages[relative].decode("utf-8").splitlines(), 1):
        if line.startswith("#"):
            heading = line
        if pattern.search(line):
            hits.append({"line": number, "heading": heading, "text": line})
    inventory[relative] = hits
glossary = preimages["docs/GLOSSARY.md"].decode("utf-8").splitlines()
vault_rows = [{"line": number, "text": line} for number, line in enumerate(glossary, 1) if line.startswith("| `Vault`")]
assert vault_rows
supervisor_rows = [{"line": number, "text": line} for number, line in enumerate(glossary, 1) if line.startswith("| `ProcSupervisor`") or (line.startswith("|") and "Job Object" in line)]
groups = [
    {"id": "DOCS-PLATFORM", "proposed_exclusive_paths": DOCS[:3], "authority": "RULES-PRECEDENCE45, later Linux port and SAFE_BOX/brainAMEND6; ROOT owns rule/spec decisions, no financial/master clauses changed by this proposal", "work": ["SECURITY needs a visible current Linux/router target and section-level errata for Windows credential stores, named pipes/DACL, Job Objects, WSL/HyperV isolation, Windows startup/power/toasts; retain old IDs/evidence in clearly historical text, not active in-force requirements.", "DEPLOYMENT already has correct binding Linux header3–16. Align still-current-looking DP decisions/installation table/diagrams and mark retired Windows operations historical locally; preserve current Linux lock pins, wizard obligations and required e-mail amendment. Do not claim deployment complete.", "GLOSSARY update only platform mechanisms in Vault/ProcSupervisor/IPC and recovery definitions, plus exact conflicting decision rows where necessary; preserve append-only canonical names/IDs, financial numbers, H5 types and non-platform invariants. Concrete Linux secret custody/implemented status must be checked against recovered SI3/L7 first."]},
    {"id": "PYPROJECT-TEXT", "proposed_exclusive_paths": ["pyproject.toml"], "work": ["Align only stale import-contract display names/guidance/comments with target Linux and actual legacy deny fences. Do not remove win32cred/win32crypt or cryptography/keyring bans, change source_modules/forbidden_modules/types/allow_indirect_imports, or install pywin32.", "Distribution trader-desktop is explicitly a placeholder; rename only if ROOT judges packaging migration necessary. A cosmetic name is not a Windows dependency; no unsolicited package rename here.", "If display name changes require exact contract-name expectation updates, inventory/claim those tests explicitly before edits; no blanket scanner or contract suppression."], "Windows_words_as_prohibited_legacy_module_identifiers_are_allowed": True},
    {"id": "CLI-PUBLIC-LAZY-ROOT", "suggested_source_paths_for_ROOT_to_confirm": ["src/trader/admin/ctl/entry.py"], "inspect_or_extend_only_if_needed": ["src/trader/admin/ctl/__main__.py", "src/trader/admin/ctl/app.py", "tests/unit/ctl/test_entry.py", "tests/unit/ctl/test_market_entry.py", "tests/unit/ctl/test_key_model_wiring.py"], "work": ["Public route dispatch/usage must not import or construct a secret backend. entry36 eagerly imports WindowsVault before public market handling; entry72 constructs it for every non-market/non-risk route before usage, which is an actual defect on Linux.", "Prefer the existing public market/risk native composition and portable output types. __main__ already dispatches risk before entry; do not duplicate R12 extraction or change its exit/gate behavior. Keep source roles/actual signatures, not a fake argparse shortcut.", "Move credential-specific imports/construction behind exact credential-requiring command dispatch and the verified native Linux backend factory, once that real backend is recovered/adopted. Until then typed explicit unavailability for commands requiring it; no dummy LinuxVault, in-memory success substitute or Windows fallback.", "No catch of ModuleNotFoundError/ImportError or general parsing error that silently turns real command/backend failures into usage/success. Preserve original wrong-argument exit rules and error sanitization, real failure propagation and no-secret-output tests.", "Collect exact affected entry/market/key-model controls. Known old Linux collection failures are original evidence; ROOT must handle ledger disposition honestly after a real fix, never simply suppress/skip them."], "ownership": "ROOT assigns after KR4 existing SI3/LinuxVault recovery and active claims review; this audit claims no source file."},
    {"id": "SECRET-BACKEND-RECOVERY", "owner": "Existing KR4/LinuxSI3-L7 recovery task (do not duplicate)", "work": ["Reuse preserved Linux vault protocol/profile/storage evidence and actual L7 entry composition; do not reimplement former L6 from a stale entry docstring.", "Preserve no-secret handling, native ownership/identity checks and authenticated/verified storage. Public CLI portability is independently deliverable; it does not certify full secret migration, SAFE_BOX deployment or LIVE."], "paths": "Determined from KR4's retained artifact inventory, not invented by this docs proposal."},
]
hotspots = {
    "docs/SECURITY.md": {"current_looking_conflicts": [7, 15, 23, 28, 33, 43, 48, 49, 72, 76, 78, 86, 92, 99, 100, 101, 103, 105, 107, 109, 111, 233], "later_Linux_email_amendment": [545, 550], "note": "Do not delete/change governance/financial/liability clauses to repair platform text. Same-user Windows residuals are historical mechanisms, not current Linux boundary proofs."},
    "docs/DEPLOYMENT_DESKTOP.md": {"correct_current_binding_header": [3, 16], "current_looking_conflicts": [26, 27, 30, 31, 34, 35, 42, 47, 49, 50, 56, 59, 65, 69, 125, 130, 132, 150, 257, 263, 266, 273, 281, 292, 298, 299, 335, 345, 400, 409, 411, 460], "note": "Header already supersedes Windows paragraphs, but contradictory DECIDED rows/body remain easy to read as current; make local status unambiguous and preserve historical Windows evidence/source dates."},
    "docs/GLOSSARY.md": {"Vault_rows_exact": vault_rows, "supervisor_rows_exact": supervisor_rows, "other_required_platform_review_regions": ["D-02 dashboard/watch process placement", "D-27 Windows/L1-L3 risk sentence/isolation mechanism", "1.9 Windows crash/restart responsibilities405ff", "2.2 component/IPC platform definitions496ff"], "note": "Platform-only reconciliation; no new financial defaults or rewriting root master clauses."},
    "pyproject.toml": {"literal_contract_guidance_locations": [350, 377, 386, 459], "safety": "Retain literal prohibited Windows module identifiers in forbidden_modules until separately reviewed native Linux boundary replacement; no weakening of import contracts."},
}
exact_small_proposals = [
    {"path": "docs/DEPLOYMENT_DESKTOP.md", "before": "## 8. Running on a Windows laptop", "after": "## 8. Historical Windows laptop deployment (superseded; not product runtime)", "reason": "Local section status must match existing binding Linux header; existing prose preserved as historical evidence."},
    {"path": "docs/DEPLOYMENT_DESKTOP.md", "before": "Everything runs on the user's PC: no VPS, no cloud component. A powered-off, asleep, logged-off or offline PC runs no autonomous loop; only exchange-side protection continues (section 12).", "after": "All product services and persistent runtime state target Linux on the user's router, in the separately specified VPS, brain, SAFE_BOX and workshop roles. The laptop is development/test/sync tooling and a browser client; its sleep, logoff or shutdown does not define product availability. Deployment of every planned role is not yet complete; current router-service evidence must be stated separately.", "reason": "Remove the direct noVPS/PC runtime contradiction without claiming services already deployed or inventing secret custody."},
]
for proposal in exact_small_proposals:
    assert proposal["before"] in preimages[proposal["path"]].decode("utf-8")
assert all((ROOT / relative).read_bytes() == payload for relative, payload in preimages.items())
OUT.mkdir(parents=True, exist_ok=True)
for relative in DOCS:
    target = OUT / "preimage" / relative
    target.parent.mkdir(parents=True, exist_ok=True)
    assert not target.exists()
    target.write_bytes(preimages[relative])
proposal = {
    "status": "READONLY_INVENTORY_AND_OWNERSHIP_PROPOSAL_READY_NO_CLAIM_OR_EDITS",
    "canonical_head_observed": subprocess.run(["git", "rev-parse", "HEAD"], cwd=ROOT, check=True, capture_output=True, text=True).stdout.strip(),
    "source_pins": {relative: sha(data) for relative, data in preimages.items()},
    "all_before_after_exact": True,
    "raw_platform_term_inventory": inventory,
    "exact_hotspots": hotspots,
    "ownership_groups": groups,
    "small_exact_before_after_proposals_not_applied": exact_small_proposals,
    "required_edit_discipline": "ROOT publishes task claim/commits/sync before any tracked edits; re-read latest shared files. Each actual repair/terminal/review/merge updates one Now+row+summary SAMEcommit under PR16 rule. Preserve old financial/evidence bytes and concurrent claims. Product runtime routerLinux; Windows development/test/sync/browser only.",
    "frozen_E0_diagnostic": {"path": str(CACHE / "phase5-continuation/E0/r12-diagnostic-proposal/v2/proposal.json"), "sha256": "eb93eddbde960f9f1b3e1d72f9468d7750f06a835a51874c4d12c695a765aca4", "applied": False, "native_runs": 0},
    "unknowns": ["Exact final Linux Vault process/backend API belongs to retained SI3/L7 authority and KR4 recovery; do not invent from Windows names.", "A mechanical Windows→Linux substitution would preserve wrong IPC/custody/startup semantics; individual mechanisms need current authority, not just new nouns.", "Current UI deployment/access routing and full four-role product deployment remain incomplete, not Windows-dependent by design."],
    "runtime_source_docs_tests_Git_index_network_or_credential_file_mutations": 0,
    "product_module_imports_or_tests_run": 0,
}
destination = OUT / "proposal.json"
assert not destination.exists()
destination.write_text(json.dumps(proposal, indent=2, sort_keys=True) + "\n", encoding="utf-8")
print(json.dumps({"path": str(destination), "sha256": sha(destination.read_bytes()), "docs": DOCS, "groups": [group["id"] for group in groups], "Vault_row_lines": [row["line"] for row in vault_rows], "status": proposal["status"]}))
