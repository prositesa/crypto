"""Bind the platform-doc proposal to the already accepted Q-SI3-1/A3 authority."""

import hashlib
import json
from pathlib import Path

ROOT = Path("C:/Users/NSDAA/CRYPTO")
CACHE = ROOT / ".cache/continuation-20261024"
OUT = CACHE / "windows-runtime-audit/secondary-docs-proposal"
answers = ROOT / "docs/spec/readme-answers.md"
decisions = ROOT / ".cache/si-impl/SI3/decisions.md"


def sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


answer_lines = answers.read_text(encoding="utf-8").splitlines()
first = next(number for number, line in enumerate(answer_lines, 1) if line.startswith("## 2026-10-23 — Q-SI3-1:"))
last = next(number for number, line in enumerate(answer_lines[first:], first + 1) if line.startswith("## ")) - 1
authority = "\n".join(answer_lines[first - 1:last])
assert "The user chose 1" in authority
assert "no TMP-SB-L6 shim" in authority
assert "no risk limit or the 5-second vault budget changes" in authority
decision_lines = decisions.read_text(encoding="utf-8").splitlines()
assert "**A3. The program keeps its own vault until SI9" in decision_lines[178]
vault_before = next(line for line in (ROOT / "docs/GLOSSARY.md").read_text(encoding="utf-8").splitlines() if line.startswith("| `Vault`"))
assert "| core |" in vault_before
result = {
    "status": "QSI3_A3_AUTHORITY_ADDED_TO_UNAPPLIED_SECONDARY_DOCS_PROPOSAL",
    "base_proposal": {"path": str(OUT / "proposal.json"), "sha256": sha(OUT / "proposal.json")},
    "controlling_user_decision": {"path": str(answers), "sha256": sha(answers), "inclusive_lines": [first, last], "exact_excerpt": authority},
    "retained_A3_rationale": {"path": str(decisions), "sha256": sha(decisions), "inclusive_lines": [179, 199], "exact_excerpt": "\n".join(decision_lines[178:199]), "historical_status_qualification": "Old paper header said nothing adopted at authorship; the later recorded user choice Q-SI3-1 explicitly adopts A3 and controls this proposal."},
    "required_core_vs_safebox_semantics": [
        "Until SI9, native Linux program-side CORE vault is authorized, with current KeyManager/keypairs and interim core tvk1/raw-secret custody; do not falsely claim every exchange key is already SAFE_BOX-only.",
        "A separate SAFE_BOX SI3 vault implementation is also authorized. Both use the same L6 format and one shared known-answer DATA file; there is no code import across the boundary and no runtime use of the SAFE_BOX vault by the program before SI9.",
        "SI9 owns import-legacy/data migration and later removal of the program-side copy, exactly under the existing plan. Target multiple containers remain Linux on router, not Windows runtime.",
        "No TMP-SB-L6 shim, AR-SB-02 ignore_imports, cross-import, locked INVARIANT/test_boundary edit, risk-limit change or 5second flock-budget change.",
        "Recover and continue existing L6/L7/SI3 artifacts with KR4. 'Avoid duplicate work' means do not recreate saved code; it must not be misread as banning the explicitly authorized dual CORE+SAFE_BOX implementations.",
    ],
    "exact_Glossary_Vault_candidate_not_applied": {
        "path": "docs/GLOSSARY.md", "line_observed": 507, "before": vault_before,
        "after": "| `Vault` | core | Program-side secret-storage boundary targeting the native Linux L6 backend. Under Q-SI3-1/A3, the program retains its own vault and current KeyManager/raw-key custody until SI9; the separate SI3 SAFE_BOX copy shares the pinned format/KAT data without cross-imports. SI9 owns migration/removal. Windows Credential Manager/DPAPI is historical, not a production backend; implementation/readiness requires its actual native evidence | SECURITY; Q-SI3-1 |",
        "preserved": "Canonical component name and core owner, interim custody, approved dual-code/shared-data boundary; no claim backend is already deployed/accepted.",
    },
    "SECURITY_required_current_text": "Current product runtime is Linux on the router. Q-SI3-1/A3 intentionally retains the program-side Linux vault and current core KeyManager/raw-key custody until SI9; SAFE_BOX-only custody is a later migration, not current truth. The separately built SAFE_BOX vault shares format/KAT data, never a cross-process package import. Historical Windows credential stores, SID/DACL/named pipes, Job Objects and WSL mechanisms confer no current implementation permission. Preserve all non-platform financial/security requirements and the 5second vault budget.",
    "DEPLOYMENT_required_vault_note": "The planned Linux VPS/brain/sbox/workshop layout must coexist with the accepted interim A3 custody law. Do not require a Windows credential store or assert completed SI9 migration. Linux core vault and separate SI3 vault each need their own valid implementation/native evidence; public CLI portability does not prove secret-backend completion.",
    "pyproject_rule": "Textual guidance must describe this interim Linux core-vault boundary truthfully while retaining actual forbidden_modules/import fences. Do not replace a Windows hard import with a fake LinuxVault or a cross-import to trader_safebox.vault.",
    "E0_diagnostic_eb93_still_frozen_unapplied_native0": True,
    "tracked_edits_source_imports_tests_Git_or_deploy": 0,
}
destination = OUT / "qsi3-a3-addendum.json"
assert not destination.exists()
destination.write_text(json.dumps(result, indent=2, sort_keys=True) + "\n", encoding="utf-8")
print(json.dumps({"path": str(destination), "sha256": sha(destination), "authority_lines": [first, last], "status": result["status"]}))
