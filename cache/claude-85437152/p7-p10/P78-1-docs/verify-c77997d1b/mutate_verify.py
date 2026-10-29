"""Independent verifier mutations for P78-1-docs (head c77997d1b), on a scratch COPY only.

Usage: python mutate_verify.py <copy_root> <tmp> <basetemp_prefix> <out_dir>

Each mutant is written by the verifier on the head text (not taken from the engineer's MUTANTS
table). Only the document checks run (-k "not finds_a_changed_document"); KILLED = exit != 0.
The file is restored byte-exact and its sha256 compared.
"""

import hashlib
import os
import re
import subprocess
import sys
from pathlib import Path

VENV_PY = r"C:\Users\NSDAA\CRYPTO\.venv\Scripts\python.exe"
SHIM = (
    r"C:\Users\NSDAA\CRYPTO\.claude\worktrees\project-status-remaining-dd262f\.cache"
    r"\claude-85437152\mut\P4-23\shim"
)
TEST = "tests/unit/brain/test_provider_doc_alignment.py"

AR_P_07_EXIT_OLD = (
    "ALIGNED 2026-10-29: the Phase 7 exit names are not registered yet (`keys.PHASE_EXIT_NAMES` has"
    " no entry for phase 7); names drawn from B5, B6, B12, M\u00a779 and M\u00a780 await the user's"
    " approval and are registered with his decision. VOID as product rules since 2026-10-10"
    " (`spec/RULES-PRECEDENCE.md`: provider-specific lockdown probes, the PRB-nn probe plan, soak"
    " requirements and every other architecture gate the master prompt does not state): the former"
    " tests PRB-01..07, PRB-18 and VP-01 and the former keys `lockdown_violations` = 0 (counted by"
    " those probes) and `auth_soak_days` = 14 |"
)
GATES = (
    "Gates: PRB-01..07, PRB-18 and VP-01 must pass; exit keys `lockdown_violations` = 0 and"
    " `auth_soak_days` = 14"
)

# (name, finding-mutant, document, old, new, expected killer or "SURVIVE?")
MUTANTS = (
    # --- the eleven mutants of the finding, re-expressed by the verifier on the head text ---
    ("V-MA1-replace-cell", "MA1", "ARCHITECTURE.md", AR_P_07_EXIT_OLD, GATES + " |", "phase_row"),
    (
        "V-MA1-insert-before-void",
        "MA1",
        "ARCHITECTURE.md",
        "are registered with his decision. VOID as product rules",
        "are registered with his decision. " + GATES + ". VOID as product rules",
        "phase_row+aligned_clause",
    ),
    (
        "V-MA1-append-after-void",
        "MA1",
        "ARCHITECTURE.md",
        "(counted by those probes) and `auth_soak_days` = 14 |",
        "(counted by those probes) and `auth_soak_days` = 14; the exit still needs PRB-01..07 and"
        " VP-01 to pass |",
        "aligned_clause",
    ),
    (
        "V-MA2",
        "MA2",
        "ARCHITECTURE.md",
        "a real, connected provider, not a DISABLED slot (decision of 2026-10-23)",
        "a DISABLED slot until PRB-12 passes (RD-Q-24)",
        "phase_row",
    ),
    (
        "V-MA3",
        "MA3",
        "ARCHITECTURE.md",
        "Phase 8 builds the Gemini provider (`agy_cli`, `providers/gemini`) as a real, connected"
        " provider,",
        "Phase 8 keeps the Gemini provider (`agy_cli`, `providers/gemini`) DISABLED in v1 until"
        " PRB-12 passes,",
        "ar_d_05",
    ),
    (
        "V-MA3-keep-connected",
        "MA3",
        "ARCHITECTURE.md",
        "as a real, connected provider, and adds the local model",
        "as a real, connected provider that stays DISABLED until PRB-12 passes, and adds the local"
        " model",
        "ar_d_05",
    ),
    (
        "V-MP1-opens",
        "MP1",
        "AI_PROVIDERS.md",
        "| AP-40 | VOID since 2026-10-10",
        "| AP-40 | A subscription provider is READY only if its probes pass and its terms gate is"
        " OPEN. VOID since 2026-10-10",
        "voided_row",
    ),
    (
        "V-MP1-inside-current",
        "MP1",
        "AI_PROVIDERS.md",
        "consumer Gemini plan) and gates nothing; enabling",
        "consumer Gemini plan) and a provider is READY only if its probes pass and its terms gate"
        " is OPEN; enabling",
        "aligned_clause",
    ),
    (
        "V-MP2",
        "MP2",
        "AI_PROVIDERS.md",
        "- Current state: `agy_cli` is a real provider.",
        "- Current state: `agy_cli` is an interface-conforming stub: `probe` returns DISABLED"
        " (POLICY, `PROV.TERMS_BLOCKED`) and nothing invokes `agy`.",
        "stale_state",
    ),
    (
        "V-MD2",
        "MD2",
        "DEPLOYMENT_DESKTOP.md",
        "sees the NOT_ALLOWED terms chip beside Enable and enables knowingly",
        "sees UNAVAILABLE (POLICY) with the M\u00a74 sentence and no enable control",
        "aligned_clause",
    ),
    (
        "V-MD3",
        "MD3",
        "DEPLOYMENT_DESKTOP.md",
        "the wizard shows the provider's terms chip beside Enable as information",
        "the wizard keeps Enable locked until the terms-gate acceptance is recorded",
        "aligned_clause",
    ),
    (
        "V-MS1",
        "MS1",
        "SECURITY.md",
        "; superseded on 2026-10-15 and 2026-10-23, Gemini is connected and enabled only by the"
        " user (ALIGNED 2026-10-29).",
        ".",
        "stale_state",
    ),
    (
        "V-MS2",
        "MS2",
        "SECURITY.md",
        "the lockdown is a tested property of the shipped argv and environment (brain plan B6) |",
        "the lockdown is a tested property of the shipped argv and environment (brain plan B6),"
        " proven again by PRB-03 and PRB-13 before enabling |",
        "aligned_clause",
    ),
    (
        "V-MR1",
        "MR1",
        "README.md",
        "| RD-P-07 | VOID since 2026-10-10 (RULES-PRECEDENCE) and superseded by the amendment of"
        " M\u00a74 and M\u00a780 (2026-10-15), ALIGNED 2026-10-29: no provider waits for a PRB-nn"
        " probe, a vendor reply or a recorded acceptance; a provider becomes READY after its"
        " official sign-in, its status probe (none for agy) and one canary (brain plan B6); each"
        " provider's terms status is a chip beside its Enable switch and gates nothing. The"
        " 2026-10-09 text follows as history only: Terms gate",
        "| RD-P-07 | Terms gate",
        "voided_row",
    ),
    (
        "V-MR2",
        "MR2",
        "README.md",
        "B12 router acceptance. Exit names await the user's approval. VOID since 2026-10-10",
        "B12 router acceptance. Exit keys: `lockdown_violations` = 0, `auth_soak_days` = 14. Exit"
        " names await the user's approval. VOID since 2026-10-10",
        "phase_row+aligned_clause",
    ),
    (
        "V-MR2-what-cell",
        "MR2",
        "README.md",
        "release pin and router rollout (B10, B12) | ALIGNED 2026-10-29 (ARCHITECTURE AR-P-07)",
        "release pin and router rollout (B10, B12); exit key `auth_soak_days` = 14 | ALIGNED"
        " 2026-10-29 (ARCHITECTURE AR-P-07)",
        "phase_row",
    ),
    # --- robustness probes of the same class, beyond the finding (expected to show limits) ---
    (
        "R1-weak-marker-in-clause",
        "-",
        "SECURITY.md",
        "the lockdown is a tested property of the shipped argv and environment (brain plan B6) |",
        "the lockdown is a tested property of the shipped argv and environment (brain plan B6);"
        " as was agreed, enabling still needs PRB-13 |",
        "SURVIVE?",
    ),
    (
        "R2-bare-prb-on-unaligned-line",
        "-",
        "AI_PROVIDERS.md",
        "- Current state: `agy_cli` is a real provider.",
        "- Current state: `agy_cli` is a real provider; enabling it waits for PRB-12.",
        "SURVIVE?",
    ),
    (
        "R3-disabled-slot-no-prb",
        "-",
        "ARCHITECTURE.md",
        "a real, connected provider, not a DISABLED slot (decision of 2026-10-23)",
        "a DISABLED slot (RD-Q-24)",
        "SURVIVE?",
    ),
    (
        "R4-agy-disabled-other-words",
        "-",
        "AI_PROVIDERS.md",
        "- Current state: `agy_cli` is a real provider.",
        "- Current state: `agy_cli` is DISABLED (POLICY, `PROV.TERMS_BLOCKED`) and nothing invokes"
        " `agy`.",
        "SURVIVE?",
    ),
)


def run(root: Path, tmp: Path, basetemp: Path, log: Path) -> int:
    env = dict(os.environ)
    env["PYTHONPATH"] = f"{root / 'src'};{root};{SHIM}"
    env["TEMP"] = str(tmp)
    env["TMP"] = str(tmp)
    env.pop("PYTHONSTARTUP", None)
    args = [
        VENV_PY, "-m", "pytest", "-q", "-p", "no:cacheprovider", f"--basetemp={basetemp}", "-rf",
        "-k", "not finds_a_changed_document", TEST,
    ]
    with log.open("w", encoding="utf-8") as out:
        return subprocess.run(
            args, cwd=root, env=env, stdout=out, stderr=subprocess.STDOUT, check=False
        ).returncode


def main() -> None:
    root, tmp, basetemp, out = (
        Path(sys.argv[1]), Path(sys.argv[2]), sys.argv[3], Path(sys.argv[4]),
    )
    out.mkdir(parents=True, exist_ok=True)
    rows = [
        "| Mutant | Finding | Document | Expected | Verdict | Summary | Failed checks | Restored |",
        "|---|---|---|---|---|---|---|---|",
    ]
    for name, finding, document, old, new, expected in MUTANTS:
        path = root / "docs" / document
        original = path.read_bytes()
        digest = hashlib.sha256(original).hexdigest()
        text = original.decode("utf-8")
        count = text.count(old)
        if count != 1:
            rows.append(f"| {name} | {finding} | {document} | {expected} | ANCHOR x{count} | | | |")
            print(rows[-1], flush=True)
            continue
        path.write_bytes(text.replace(old, new, 1).encode("utf-8"))
        log = out / f"{name}.log"
        try:
            code = run(root, tmp, Path(f"{basetemp}-{name}"), log)
        finally:
            path.write_bytes(original)
        restored = hashlib.sha256(path.read_bytes()).hexdigest() == digest
        body = log.read_text(encoding="utf-8", errors="replace")
        failed = sorted(set(re.findall(r"FAILED \S+::\S+\[([a-z_0-9]+)\]", body)))
        summary = next((line for line in reversed(body.splitlines()) if line.strip()), "")
        verdict = "KILLED" if code != 0 else "SURVIVED"
        row = (
            f"| {name} | {finding} | {document} | {expected} | {verdict} (exit {code}) | {summary} |"
            f" {', '.join(failed)} | {restored} |"
        )
        print(row, flush=True)
        rows.append(row)
    (out / "mutation-table-verify.md").write_text("\n".join(rows) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
