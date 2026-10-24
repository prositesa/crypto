"""Targeted docs-only origin audit: preserve exact lines/pins, no source/import/tests."""
import hashlib
import json
import re
from pathlib import Path

ROOT = Path("C:/Users/NSDAA/CRYPTO")
OUT = ROOT / ".cache/continuation-20261024/windows-runtime-doc-audit"
paths = (
    "docs/ARCHITECTURE.md", "docs/spec/master-prompt.md",
    "docs/spec/RULES-PRECEDENCE.md", "docs/spec/readme-answers.md", "AGENTS.md",
)
data = {p: (ROOT / p).read_bytes() for p in paths}
lines = {p: value.decode("utf-8").splitlines() for p, value in data.items()}


def context(path: str, first: int, last: int | None = None) -> dict:
    last = first if last is None else last
    return {"path": path, "first_line": first, "last_line": last,
            "lines": [{"line": number, "text": lines[path][number - 1]}
                      for number in range(first, last + 1)]}


findings = [
    {"id": "WD-01", "priority": "HIGH", "kind": "CURRENT_HEADLINE_RUNTIME_CONTRADICTION",
     "evidence": context("docs/ARCHITECTURE.md", 7),
     "problem": "AR-S-01 still defines the product as a Windows11 laptop desktop/noVPS. It is the first architecture summary and lacks an immediate Linux supersession label.",
     "minimal_remedy": "Make current summary explicitly all-product-runtime on CCR2116/Linux with laptop only development/tests/sync/browser. Preserve private router VPS meaning and current separate vps/brain/sbox/workshop container boundaries; don't imply deployment is already complete."},
    {"id": "WD-02", "priority": "HIGH", "kind": "CURRENT_DIAGRAM_OS_AND_CREDENTIAL_LOCATION",
     "evidence": context("docs/ARCHITECTURE.md", 17, 32),
     "problem": "Current process diagram says outside PC / trusted Windows user A / Credential Manager / userB or WSL2. This can send bots back to Windows-hosted engines, storage, credentials and brain coordination.",
     "minimal_remedy": "Relabel current runtime/trust placement from actual Linux/router container architecture; retain boundary IDs and separate roles. Do not collapse existing isolated containers or invent auth/deployment evidence."},
    {"id": "WD-03", "priority": "HIGH", "kind": "CURRENT_CONTINUITY_SUPERVISOR_AND_HOST",
     "evidence": context("docs/ARCHITECTURE.md", 64),
     "problem": "AR-C-01 requires Task Scheduler and PC sleep/lid/logoff runtime assumptions. Windows development availability is incorrectly coupled to product continuity.",
     "minimal_remedy": "Bind restart/continuity to the router Linux host and its actual/planned supervision; retain exchange-side protection and fail-closed restart obligations without claiming incomplete deployment complete."},
    {"id": "WD-04", "priority": "MEDIUM", "kind": "CURRENT_GUI_OPTION_CONTRADICTS_LOCAL_AMENDMENT",
     "evidence": context("docs/ARCHITECTURE.md", 250, 256),
     "problem": "Rows250/256 still present optional PySide6/tray as a future option; adjacent amendment254 explicitly drops it for the router-served portal. This is locally inconsistent, although not every PySide mention alone proves a Windows server dependency.",
     "minimal_remedy": "Mark old optional-tray choice as historical/superseded or update only operative choice sentence; preserve dated wheel/install evidence and keep current web-portal decision."},
    {"id": "WD-05", "priority": "HIGH", "kind": "CURRENT_FAILURE_MATRIX_WINDOWS_RUNTIME",
     "evidence": [context("docs/ARCHITECTURE.md", 372), context("docs/ARCHITECTURE.md", 388, 393)],
     "problem": "Matrix uses Windows-event view, Windows Time, Task Scheduler, PC-off/lid/logoff execution assumptions, and a Windows notification fallback for product Notify.",
     "minimal_remedy": "Describe Linux/router time, host/power/network and product notification/recovery paths. Keep development-laptop events separate. Preserve protection-risk semantics; don't alter risk limits or promise an unimplemented notification service."},
    {"id": "WD-06", "priority": "MEDIUM", "kind": "HISTORICAL_SECURITY_ROW_WITH_CURRENT_OUTPUT_INSTRUCTION",
     "evidence": context("docs/ARCHITECTURE.md", 440),
     "problem": "AR-UR-01 is a dated Windows-era user-departure record but also tells the current GO LIVE package to print Windows-account/CredentialManager risk text. That output directive can be mistaken for current credential/runtime placement.",
     "minimal_remedy": "Retain old departure/provenance as historical; explicitly distinguish current Linux/safebox authority and current disclosures. Do not use a platform cleanup to waive isolation/security duties or rewrite unrelated accepted risk policy."},
    {"id": "WD-07", "priority": "HIGH", "kind": "CURRENT_OPEN_PROBE_REQUIRES_WINDOWS_APIS",
     "evidence": context("docs/ARCHITECTURE.md", 489),
     "problem": "AR-RV-03 leaves future ModernStandby/TaskScheduler/CredentialManager/InteractiveToken probes as an unresolved product requirement. Linux-only runtime supersedes that Windows target.",
     "minimal_remedy": "Label Windows probe target superseded and cite its actual Linux-port successor/remaining native recovery evidence. Do not rerun obsolete Windows checks or label earlier RED as GREEN."},
]
master_map = [
    {"line": 6, "section": "M1", "override": "RULES-PRECEDENCE45"},
    {"line": 172, "section": "M56", "override": "RULES-PRECEDENCE46"},
    {"line": 184, "section": "M61", "override": "RULES-PRECEDENCE49"},
    {"line": 190, "section": "M62", "override": "RULES-PRECEDENCE47"},
    {"line": 241, "section": "M79", "override": "RULES-PRECEDENCE48"},
    {"line": 256, "section": "M84 repeated Phase20 Windows-installer label", "override": "M79 deployment amendment and current AR-P-20 Linux-router row368; no Windows-installer task should be created from the historical repeated label"},
]
result = {
    "status": "READ_ONLY_TARGETED_DOCS_ORIGIN_AUDIT_COMPLETE",
    "reviewer": "/root/mv14c_review", "canonical_root": str(ROOT),
    "source_pins": {p: {"sha256": hashlib.sha256(value).hexdigest(), "bytes": len(value)} for p, value in data.items()},
    "README_request_resolution": {
        "present": {p: (ROOT / p).is_file() for p in ("README.md", "docs/README.md", "docs/spec/README.md")},
        "finding": "None of these requested README paths is present in canonical checkout; do not invent a current README runtime statement. Existing README question provenance is retained in docs/spec/readme-answers.md, the actual answer authority inspected here.",
    },
    "controlling_authority": [context("docs/spec/RULES-PRECEDENCE.md", 41, 49),
                              context("docs/spec/readme-answers.md", 116, 117),
                              context("AGENTS.md", 192, 196)],
    "actual_present_obsolete_or_ambiguous_current_claims": findings,
    "master_prompt_original_source_not_current_Windows_authority": {
        "original_provenance": context("docs/spec/master-prompt.md", 1, 6),
        "entries": [{**row, "evidence": context("docs/spec/master-prompt.md", row["line"])} for row in master_map],
        "disposition": "Keep supplied original wording/provenance. If bots need an entrypoint guard, add a concise precedence pointer outside the original quotation rather than silently rewriting the user's historical specification. The Linux amendments control current implementation.",
    },
    "retained_history_or_correct_current_text_not_runtime_defects": [
        {"evidence": context("docs/ARCHITECTURE.md", 236), "why": "Dated2026-10-08/09 package/research evidence; historic Windows build measurement is not an active Windows runtime requirement."},
        {"evidence": context("docs/ARCHITECTURE.md", 243), "why": "Explicit private-runtime/PC SQLite measurement and NOT-adopted evidence; preserve it. The current Linux engine's acceptance must come from its own actual evidence."},
        {"evidence": context("docs/ARCHITECTURE.md", 245), "why": "Windows uvloop caveat is evidence scope, not by itself a Windows-hosted dashboard instruction."},
        {"evidence": context("docs/ARCHITECTURE.md", 247, 254), "why": "AR-T08/11 are already explicitly withdrawn/amended252/254. Avoid blanket deletion of their research rows; make current/historical interpretation unambiguous."},
        {"evidence": context("docs/ARCHITECTURE.md", 368), "why": "Correct current AR-P20 already says Linux router deployment/all runtime CCR2116/no Windows installer."},
    ],
    "minimal_reconciliation_order_for_root": [
        "Update current global entrypoint/Now/shared memory to point to existing Linux-only precedence, without creating a new architecture lane.",
        "Repair current AR headline/diagram/continuity/failure/probe wording under explicit doc ownership; preserve historical source/research rows and actual acceptance evidence.",
        "Keep original master text and link amendments immediately at its entrypoint if useful; resolve repeated Phase20 label explicitly through the same existing amendment.",
        "Do not infer one-container deployment, install Windows APIs, run Windows services, move credentials or claim full product deployment from a docs-only fix.",
    ],
    "raw_targeted_reference_inventory": {
        p: [{"line": i, "text": line} for i, line in enumerate(lines[p], 1)
            if re.search(r"windows|win32|credential manager|dpapi|task scheduler|pyside6|tray", line, re.I)]
        for p in ("docs/ARCHITECTURE.md", "docs/spec/master-prompt.md")
    },
    "actions": {"docs_source_edits": 0, "Git": 0, "tests_or_statics": 0, "native": 0,
                "provider_calls_or_credential_reads": 0, "deployment": 0},
    "unchanged_other_work": "UserEvent2 c46eb815/a574 and scope/events proposals remain frozen; native133 remains pending ROOT. This audit adds no implementation or gate credit.",
}
OUT.mkdir(parents=True, exist_ok=True)
path = OUT / "audit.json"
path.write_text(json.dumps(result, indent=2, ensure_ascii=True) + "\n", encoding="utf-8")
print(json.dumps({"receipt": str(path), "sha256": hashlib.sha256(path.read_bytes()).hexdigest(),
                  "findings": len(findings), "source_pins": result["source_pins"],
                  "source_unchanged_during_seal": all((ROOT / p).read_bytes() == value for p, value in data.items())}))
