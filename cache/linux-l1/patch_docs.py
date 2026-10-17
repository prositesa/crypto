"""Throwaway patch helper for the L1 document lines (not part of the tree)."""

from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


def patch(relative: str, pairs: list[tuple[str, str]]) -> None:
    path = ROOT / relative
    text = path.read_text(encoding="utf-8")
    for old, new in pairs:
        assert text.count(old) == 1, (relative, old[:70], text.count(old))
        text = text.replace(old, new)
    path.write_text(text, encoding="utf-8", newline="\n")
    print("patched", relative)


patch(
    "docs/DEPLOYMENT_DESKTOP.md",
    [
        (
            "| Network, tools | `websockets` 17.2; `httpx2` 2.13.1 replaces `httpx` (no 3.14 classifier; "
            "`mcp` 2.x depends on it, PKG-08, PKG-09); `mcp` 2.3.0 exact |",
            "| Network, tools | `websockets` 17.2; `httpx2` 2.13.1 replaces `httpx` (no 3.14 classifier; "
            "`mcp` 2.x depends on it, PKG-08, PKG-09); `mcp` 2.3.0 exact. LINUX RE-LOCK 2026-10-15 "
            "(task L1 of the Linux port): every pin of this table is unchanged and locked as Linux "
            "wheels, manylinux x86_64 and aarch64, for CPython 3.14.8 with glibc 2.41 (pip 26.2.1; "
            "`deps/lock-manifest.json`, `targets`) |",
        ),
        (
            "| Windows, crypto | `pywin32` 312 (PKG-12 VERIFIED), `cryptography` 50.0.2 (install on 3.14 "
            "REQUIRES_VERIFICATION) |",
            "| Crypto | `cryptography` 50.0.2 (install on 3.14 REQUIRES_VERIFICATION). `pywin32` REMOVED "
            '2026-10-15: the product is Linux only (readme-answers "Windows dropped"); it left '
            "`pyproject.toml` and every lock |",
        ),
        (
            "| Optional / excluded | PySide6 6.11.2 [PIN MOVED 2026-10-09 per D2; was 6.12.0] shell, Ollama, "
            "PostgreSQL profile / Redis, `keyring`, pandas, PyYAML |",
            "| Optional / excluded | Ollama, PostgreSQL profile / Redis, `keyring`, pandas, PyYAML. PySide6 "
            "REMOVED 2026-10-15 with the `ui-shell` group: the GUI toolkit follows the dashboard "
            "decision, a web portal (RULES-PRECEDENCE.md, amendment of M§61) |",
        ),
    ],
)

AMENDMENTS = (
    "AR-T-08 amendment (2026-10-15): withdrawn. The user dropped Windows entirely "
    '(readme-answers "Windows dropped"; RULES-PRECEDENCE.md amendments of M§1 and M§56); '
    "`pywin32` left `pyproject.toml` and the locks in task L1 of the Linux port, and the "
    "Windows-only code it served is replaced by Linux code in tasks L2 to L7.\n"
    "\n"
    "AR-T-11 amendment (2026-10-15): the PySide6 tray shell is dropped; the GUI toolkit follows "
    "the dashboard decision (RULES-PRECEDENCE.md, amendment of M§61), now a web portal served "
    'from the router container (readme-answers "Early portal page"); the `ui-shell` group '
    "and its lock left in task L1 of the Linux port. Ollama is unchanged.\n"
    "\n"
)

patch(
    "docs/ARCHITECTURE.md",
    [
        (
            "  scripts/                lock.py (generate and verify the locks), vp08_import_check.py: "
            "project tooling (AR-R-02)",
            "  scripts/                lock.py (resolve, merge and verify the locks), vp08_import_check.py, "
            "linux_gate.py with linux-runner.Dockerfile and linux_ledger.json (the Linux gate): "
            "project tooling (AR-R-02)",
        ),
        (
            "`deps/` (the per-process locks of the groups `core`, `dash`, `shim`, `harness`, `ctl`, "
            "`lab` and the optional `ui-shell`, `lock-manifest.json`, `release-ages.json`)",
            "`deps/` (the per-process locks of the groups `core`, `dash`, `shim`, `harness`, `ctl` "
            "and `lab`, `lock-manifest.json`, `release-ages.json`; the optional `ui-shell` lock left "
            "on 2026-10-15 with the `ui-shell` group)",
        ),
        ("\nNot used: `keyring` (CRED-04)", "\n" + AMENDMENTS + "Not used: `keyring` (CRED-04)"),
    ],
)
