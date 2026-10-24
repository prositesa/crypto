"""Authorized cache-only OS/host doc reconciliation; never edit a tracked file."""
import difflib
import hashlib
import json
import re
from pathlib import Path

ROOT = Path("C:/Users/NSDAA/CRYPTO")
OUT = ROOT / ".cache/continuation-20261024/windows-runtime-doc-audit/reconciliation-proposal"
EXPECTED = {
    "docs/spec/master-prompt.md": "6b4109f8ebd9d0e4cf66d5af4a0144da4968d1328bb91760cb26c0e36e94e5b1",
    "docs/ARCHITECTURE.md": "7b7525653b0a9fd6f38238376212a778ecf98ef325668d93e6a5e8fee3dd322f",
}


def sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


originals = {p: (ROOT / p).read_bytes() for p in EXPECTED}
for path, raw in originals.items():
    if sha(raw) != EXPECTED[path]:
        raise ValueError(f"Stale proposal preimage: {path}")
    destination = OUT / "originals" / path
    destination.parent.mkdir(parents=True, exist_ok=True)
    if destination.exists() and destination.read_bytes() != raw:
        raise ValueError(f"Existing original differs: {destination}")
    destination.write_bytes(raw)
rows = {p: b.decode("utf-8").splitlines(keepends=True) for p, b in originals.items()}
changes = []


def set_line(path: str, number: int, text: str, why: str) -> None:
    old = rows[path][number - 1]
    ending = old[len(old.rstrip("\r\n")):]
    rows[path][number - 1] = text + ending
    changes.append({"path": path, "original_line": number, "before": old.rstrip("\r\n"),
                    "after": text, "reason": why})


def change(path: str, number: int, pairs: list[tuple[str, str]], why: str) -> None:
    value = rows[path][number - 1].rstrip("\r\n")
    for old, new in pairs:
        if old not in value:
            raise ValueError(f"Missing exact fragment {path}:{number}: {old}")
        value = value.replace(old, new)
    set_line(path, number, value, why)


M = "docs/spec/master-prompt.md"
A = "docs/ARCHITECTURE.md"
change(M, 1, [("TRADING DESKTOP", "TRADING PLATFORM")], "Current platform title follows Linux/router amendment.")
set_line(M, 3,
    "> Supplied by the user on 2026-10-08; the original wording is preserved in Git and the reconciliation recovery cache. This operative copy incorporates the user's Linux/router amendments of 2026-10-15 and explicit correction of 2026-10-25 for OS, runtime placement, portal and deployment. Section numbers (§1-§87) remain the traceability keys. Other product requirements are unchanged; docs/spec/RULES-PRECEDENCE.md and the user's later answers govern conflicts.",
    "Do not falsely call a deliberately corrected operative specification verbatim; preserve original recovery bytes instead.")
change(M, 6, [
    ("Build a production-grade autonomous AI crypto trading desktop application for Windows.", "Build a production-grade autonomous AI crypto trading platform for Linux on the user's MikroTik CCR2116 router."),
    ("Runs directly on the user's Windows PC. HARD REQUIREMENT: NO VPS. If the computer is off or offline, autonomous trading cannot continue;", "All product runtime (core, risk, execution, storage, portal and brain coordination) runs on the router's Linux containers. Preserve the separate trader-vps, trader-brain, trader-sbox and trader-workshop containers and their existing boundaries; do not combine them into one container. The laptop is for development, builds, tests, synchronization and browser access only; product services must not depend on Windows or on the laptop remaining on. HARD REQUIREMENT: no external VPS for product runtime; the approved router containers provide the private-VPS role. If the router or required runtime containers are down or offline, autonomous trading cannot continue;"),
    ("safe recovery after Windows restart", "safe recovery after Linux router or container restart"),
], "Replace the actual operative OS/host clause, retaining continuity duties and no external runtime host.")
change(M, 172, [
    ("use Windows Credential Manager, DPAPI, encrypted local vault", "use the approved encrypted local Linux vault arrangement on the router (Q-SI3-1: temporary CORE vault/KeyManager and a separate safe-box vault until SI9 migrates the data and removes the CORE vault; no TMP-SB-L6 shim or boundary/invariant exception)"),
], "Linux vault replacement respects existing Q-SI3-1, not a new keyless-CORE or duplicate-vault ban.")
change(M, 184, [("httpx, PySide6, Cryptography", "httpx, a router-served web portal, Cryptography")], "Portal replaces the native GUI; other portable tool choices and version text remain exact.")
change(M, 190, [("Professional Windows dashboard.", "Professional web portal served by the Linux runtime on the router and reached securely from the user's own browser; the browser device hosts no trading service.")], "Change frontend placement, not any dashboard content.")
change(M, 241, [("Windows installer.", "Linux router deployment and service/update package, preserving the separate vps, brain, sbox and workshop containers.")], "Keep the same ten first-run wizard steps.")
change(M, 250, [("Optional desktop notifications", "Optional portal/browser notifications")], "A browser client notification does not require a Windows product service.")
change(M, 256, [("20 Windows installer", "20 Linux router deployment")], "Update the repeated Phase20 label without changing methodology, gates or phase numbering.")

change(A, 7, [("An autonomous trading, research, execution and learning desktop on one Windows 11 laptop, no VPS (UD-04).", "An autonomous trading, research, execution and learning platform running as Linux services on the user's MikroTik CCR2116 router (the Linux/router amendment supersedes UD-04's old Windows/no-VPS placement). The laptop is only a development/build/test/sync/browser client; server continuity does not depend on its uptime.")], "Correct architecture's current headline; leave objectives and trading authority exact.")
change(A, 17, [("Z0 outside the PC", "Z0 external exchanges and provider backends")], "No PC-hosted runtime implication in diagram.")
change(A, 22, [("Z1 trusted, Windows user A", "Z1 trusted Linux product services on CCR2116")], "Logical service zone, not a Windows account or container merge.")
change(A, 25, [("Credential Manager", "Approved Linux vaults (Q-SI3-1)")], "Reflect current Linux custody transition; CORE is not falsely keyless before SI9.")
change(A, 30, [("Z2 harness: L1, L2 user B or L3 WSL2", "Z2 isolated Linux brain/harness in trader-brain")], "Preserve the approved separate brain container instead of Windows user/WSL2 topology.")
change(A, 54, [("keys only in `core` memory (`Vault`)", "keys only inside the approved Linux CORE/KeyManager and safe-box custody boundaries (Q-SI3-1 temporary CORE vault until SI9)")], "Apply existing Q-SI3-1 authority only; never introduce a new raw-key or cross-import permission.")
change(A, 57, [
    ("user A only", "the operator's authorized ADMIN identity only"),
    ("at L1 the harness runs as user A, so this separation is policy, not an OS boundary", "under the historical same-identity L1 layout this separation is policy, not an OS boundary; current Linux custody/container requirements remain binding"),
], "Retain the historical security warning without prescribing a Windows or shared-identity current deployment.")
change(A, 64, [
    ("Continuity without a VPS", "Continuity on the Linux router"),
    ("survives PC off, crash, sleep and network loss", "survives router/container outage, crash and network loss"),
    ("`Guard`, `Recon` and Task Scheduler restarts", "`Guard`, `Recon` and Linux service-supervision restarts"),
    ("while the PC runs but `core` is dead", "while the router runtime runs but `core` is dead"),
    ("a crash, sleep, lid close, logoff, network loss or exchange outage", "a crash, container stop, router restart, network loss or exchange outage"),
    ("while `core`, the PC and the network run", "while `core`, the router and the network run"),
    ("while the PC is off, asleep or logged off", "while the router is down or the required runtime containers are stopped"),
    ("(PC, internet, AI session, exchange)", "(runtime host, internet, AI session, exchange)"),
], "Translate host failure modes only; all stop/protection/entry-window/trading policy statements remain.")
change(A, 243, [
    ("| This PC reports", "| Historical laptop measurement (2026-10-09, not the Linux product runtime): this PC reports"),
    ("routes to PASS:", "historical laptop-only routes to PASS (not current Linux deployment routes):"),
], "Keep every dated SQLite measurement/version/adoption outcome intact and scoped to its measured host.")
change(A, 245, [("PKG-04..06 VERIFIED; uvloop on Windows unverified", "PKG-04..06 VERIFIED; historical Windows comparison only: uvloop on Windows unverified")], "Preserve evidence without a Windows runtime dependency.")
change(A, 247, [
    ("| Windows APIs | `pywin32` |", "| Windows APIs (historical, withdrawn 2026-10-15) | no Linux runtime dependency; historical `pywin32` choice |"),
    ("| `ctypes` |", "| historical Windows-only `ctypes` fallback; not a product runtime path |"),
], "The old API row is explicitly history, consistent with AR-T08 withdrawal.")
change(A, 250, [
    ("| Local model, tray | Ollama (external); PySide6 optional from Phase 17 |", "| Local model, portal | Ollama (router-side service); web portal, no native tray shell |"),
    ("OL-06 VERIFIED; PySide6 classifier and abi3 wheel (D-03 extract), install RV", "OL-06 VERIFIED; historical withdrawn UI evidence: PySide6 classifier and abi3 wheel (D-03 extract), install RV"),
], "Remove the obsolete future tray requirement while preserving dated toolkit evidence.")
change(A, 256, [("PySide6 as primary UI (D-03 deviates from M§60, GL Q-01; the user confirmed this departure 2026-10-09, RD-Q-40, DEP-03: local web UI on 127.0.0.1, English now, Arabic right-to-left later, PySide6 only an optional shell from Phase 17)", "PySide6 as a product UI. Historical choice (D-03, M§60, GL Q-01; RD-Q-40/DEP-03, 2026-10-09): local web UI on 127.0.0.1, English then Arabic right-to-left, with a proposed optional shell from Phase 17. The 2026-10-15 amendment withdrew that shell; the current UI is the router-served web portal")], "Do not leave a current optional tray option after the explicit withdrawal.")
change(A, 262, [("This PC runs 3.50.4 (AR-T-04). A refusal to start on every affected release would leave RUN disabled on this laptop with no remedy, so the check is graded.", "Historical rationale from 2026-10-09: the laptop ran 3.50.4 (AR-T-04), and an unconditional refusal would leave RUN disabled there with no remedy, so the check was graded. This laptop measurement is not the Linux runtime's measured SQLite version.")], "Keep storage grading/invariants; scope the old host-specific rationale.")
change(A, 372, [("Windows-event view (reboot, sleep, internet loss, login expiry)", "Linux router/container-event view (power interruption, restart, network loss, login expiry)")], "Current failure matrix follows runtime host.")
change(A, 388, [
    ("sleep, lid close, battery, clock skew; Windows Time was stopped", "router power interruption, container suspension/restart, battery/UPS condition where observed, clock skew; Linux time synchronization was lost"),
    ("hold-awake cannot stop lid-close sleep (PWR-01)", "the old laptop hold-awake/lid-close probe (PWR-01) is historical, not a Linux runtime mechanism"),
], "Retain codes/threshold and recovery semantics, replace only OS/host triggers.")
change(A, 389, [("Task Scheduler", "Linux service supervision")], "No Windows restart service in product runtime.")
change(A, 391, [
    ("`core`, PC", "`core`, Linux router"),
    ("crash, kill, sleep, lid close, logoff, network loss", "crash, kill, container stop, router restart, network loss"),
    ("while the PC is down", "while the router runtime is down"),
    ("while the PC runs", "while the router runtime runs"),
    ("nothing on a stopped PC", "nothing while the router runtime is stopped"),
    ("while the PC is off, asleep or logged off", "while the router is down or the required runtime containers are stopped"),
], "Same entry-to-stop financial risk, with correct runtime host failures.")
change(A, 393, [("a Windows notification plus a local file", "a portal/browser notification plus a router-local file")], "Notification is served by router; client browser does not become a product service.")
change(A, 440, [
    ("| AR-UR-01 | RD-Q-17", "| AR-UR-01 (historical Windows-era disclosure; platform superseded 2026-10-15) | RD-Q-17"),
    ("| Code running as the user's Windows account", "| In the historical Windows L1 design, code running as the user's Windows account"),
    ("The package prints:", "The historical Windows package wording was (not a current Linux runtime requirement):"),
], "Preserve original user-departure warning/quote as history, without an operative Windows deployment/output requirement or new security waiver.")
change(A, 443, [
    ("while the PC may be offline", "while the router runtime may be offline"),
    ("while the PC is off, asleep, logged off or offline", "while the router is down, the required containers are stopped or the network is offline"),
], "Preserve resting-entry/stop financial policy and risk; correct host dependence.")
change(A, 487, [("| AR-RV-01 | Pydantic", "| AR-RV-01 | Historical laptop install/import record (2026-10-09; current Linux evidence is separate): Pydantic")], "No historical Windows install result donated to current Linux acceptance.")
change(A, 489, [("Suspend/resume notification and Modern Standby on this laptop (G-RV-09); Task Scheduler and Credential Manager under `InteractiveToken` (G-RV-08)", "Linux router/container restart, clock-gap and recovery behavior; old laptop Modern Standby (G-RV-09), Task Scheduler and Credential Manager under `InteractiveToken` (G-RV-08) are superseded historical targets, not Windows runtime requirements")], "No new future Windows probe; actual Linux recovery acceptance remains required.")
change(A, 493, [("| AR-RV-07 | AR-VP-01:", "| AR-RV-07 | Historical 2026-10-09 host experiments (not current Linux deployment routes): AR-VP-01:")], "Preserve all old DLL/layout measurement facts and NOT-RUN outcomes explicitly as history.")

banner = (
    "> **Current runtime placement (user 2026-10-15, reaffirmed 2026-10-25):** all product runtime - core, risk, execution, storage, portal and brain coordination - belongs on the CCR2116's Linux containers. Preserve the existing separate trader-vps, trader-brain, trader-sbox and trader-workshop boundaries. The laptop is only for development, builds, tests, synchronization and browser access; the server must not depend on Windows or laptop uptime. The diagram is logical, not an instruction to merge containers. Q-SI3-1 permits the temporary CORE vault/KeyManager plus the separate safe-box vault until SI9; no shim, invariant or cross-import exception is implied. Dated Windows measurements/disclosures below are historical evidence only. This placement requirement does not claim deployment or acceptance is already complete.\n\n"
)
candidate = {p: "".join(value).encode("utf-8") for p, value in rows.items()}
arch_text = candidate[A].decode("utf-8")
anchor = "## 1. System in one page"
if arch_text.count(anchor) != 1:
    raise ValueError("Architecture insertion anchor not unique")
arch_text = arch_text.replace(anchor, banner + anchor, 1)
candidate[A] = arch_text.encode("utf-8")
for path, raw in candidate.items():
    destination = OUT / "candidate" / path
    destination.parent.mkdir(parents=True, exist_ok=True)
    destination.write_bytes(raw)
patch = "".join("".join(difflib.unified_diff(originals[p].decode().splitlines(keepends=True), candidate[p].decode().splitlines(keepends=True), fromfile="a/" + p, tofile="b/" + p)) for p in EXPECTED)
(OUT / "runtime-placement.patch").write_text(patch, encoding="utf-8")
selected = {(row["path"], row["original_line"]) for row in changes}
checks = {p: all(old == rows[p][i - 1] for i, old in enumerate(originals[p].decode().splitlines(keepends=True), 1) if (p, i) not in selected) for p in EXPECTED}
remaining = {p: [{"line": i, "text": line} for i, line in enumerate(raw.decode().splitlines(), 1) if re.search(r"Windows|DPAPI|WSL2|Task Scheduler|Credential Manager|Modern Standby|InteractiveToken|PySide6", line)] for p, raw in candidate.items()}
authority = ROOT / "docs/spec/readme-answers.md"
receipt = {
    "status": "CACHE_ONLY_EXACT_TWO_DOC_OS_HOST_PATCH_PROPOSAL_TRACKED_APPLICATION_NOT_RELEASED",
    "owner": "/root/mv14c_review", "root_target_worktree": "C:/Users/NSDAA/.codex/worktrees/linux-runtime-reconciliation/CRYPTO",
    "authority": "Latest explicit user instruction authorizes repairing operative master OS clauses, superseding the earlier preservation-only recommendation; Linux/router amendment and Q-SI3-1 remain binding.",
    "source_pins": {p: {"before_sha256": sha(originals[p]), "after_sha256": sha(candidate[p]), "before_bytes": len(originals[p]), "after_bytes": len(candidate[p])} for p in EXPECTED},
    "original_recovery": {p: {"path": str(OUT / "originals" / p), "sha256": sha((OUT / "originals" / p).read_bytes()), "byte_exact": (OUT / "originals" / p).read_bytes() == originals[p]} for p in EXPECTED},
    "candidate_root": str(OUT / "candidate"),
    "patch": {"path": str(OUT / "runtime-placement.patch"), "sha256": sha((OUT / "runtime-placement.patch").read_bytes())},
    "exact_replacements": changes,
    "architecture_current_banner": banner,
    "all_non_targeted_original_lines_byte_exact_before_banner_insertion": checks,
    "master_section_headings_except_title_exact": re.findall(r"^## .+$", originals[M].decode(), re.M) == re.findall(r"^## .+$", candidate[M].decode(), re.M),
    "preserved_semantics": [
        "Only OS/host/frontend/deployment placement plus clear historical labeling/current Q-SI3-1 authority; no new risk number, trading rule, LIVE authorization, stop/protection policy, phase gate or provider authentication permission.",
        "Portable Python/dependency names and numerical version text retained except the obsolete PySide6 UI option; no package/pin/code change or test/run performed.",
        "All existing section IDs/phase numbering and all unrelated source lines byte exact; original two complete files preserved before candidate creation.",
        "Existing separate RouterOS container roles retained; no all-in-one-container rewrite, invented rollout or accepted Windows runtime path.",
        "Temporary CORE vault/KeyManager remains authorized until SI9, separate safe-box vault remains; no TMP-SB-L6 or cross-import/invariant exception. Brain is not granted a vault key.",
        "Dated old SQLite/DLL/wheel/install facts, NOT-adopted/NOT-RUN outcomes and Windows-era risk disclosure preserved as history, never relabeled current Linux proof.",
    ],
    "remaining_Windows_toolkit_refs_are_explicit_history_or_prohibition": remaining,
    "readme_authority_sha256": sha(authority.read_bytes()),
    "actions": {"tracked_docs_source_edits": 0, "Git": 0, "tests_or_statics_or_native": 0, "provider_calls_or_credentials": 0, "deployment": 0},
    "NEXT": "ROOT inspect exact patch/candidate and Q-SI3-1 wording, complete claimed reconciliation worktree sync, then apply only these two approved preimage-bound candidates under its Git/docs ownership. Preserve originals/evidence and update current HANDOFF/state in same commit; no functional gate rerun for this docs-only change.",
}
target = OUT / "proposal.json"
target.write_text(json.dumps(receipt, indent=2, ensure_ascii=True) + "\n", encoding="utf-8")
print(json.dumps({"receipt": str(target), "sha256": sha(target.read_bytes()), "patch_sha256": receipt["patch"]["sha256"], "source_pins": receipt["source_pins"], "exact_replacements": len(changes), "non_targeted_equal": checks, "master_headings_exact": receipt["master_section_headings_except_title_exact"], "canonical_docs_unchanged": all((ROOT / p).read_bytes() == raw for p, raw in originals.items())}))
