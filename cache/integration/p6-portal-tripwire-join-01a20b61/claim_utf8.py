"""Claim the explicitly extended single source literal before changing it."""

from pathlib import Path
import subprocess

CANON = Path("C:/Users/NSDAA/CRYPTO")
REPO = CANON / ".claude/worktrees/p6-portal-01a20b61"
ROOT = CANON / ".cache/integration/p6-portal-tripwire-join-01a20b61"
if subprocess.run(["git", "-C", str(REPO), "status", "--porcelain", "--", ".", ":(exclude,glob)**/bootstrap*.toml"], capture_output=True, check=True).stdout:
    raise RuntimeError("Preserve current tracked changes before the new bounded source claim")
source = (REPO / "src/trader_dash/server.py").read_bytes()
saved = ROOT / "utf8-source-before.py"
if saved.exists():
    raise RuntimeError("Preserve previous source baseline")
saved.write_bytes(source)
handoff = REPO / "docs/HANDOFF.md"
before = handoff.read_bytes()
lines = before.splitlines(keepends=True)
positions = [index for index, line in enumerate(lines) if line.startswith(b"- **P6-PORTAL-TRIPWIRE-JOIN01a20b61-20261124:")]
if len(positions) != 1:
    raise RuntimeError("Expected one current owned task row")
newline = b"\r\n" if b"\r\n" in before else b"\n"
row = b"- **P6-PORTAL-UTF8-LITERAL-CLAIM01a20b61-20261124:** Root explicitly extends this helper's lease after actual officialB0963 first failure ENC-3 at trader_dash/server.py207: change ONLY read_text(encoding='ascii') to read_text(encoding='utf-8') for the original kernel ephemeral-port range text. p6_trade_server_controls / Codex01a20b61 / win-naji owns that one literal plus the measured three Portal architecture-context repairs, direct tests/HANDOFF/ledger; no parser bounds, OS/peer/FD/TLS/default semantics or other Dash/P5 source edit. Claim commit and normal sync precede the source literal. Original B53findings preserved in archive1ef3bcf5 with clean unchanged identity/owned frozen removed; four root-cause groups, not53 separate causes. A not launched on known RED. New source receives integrated independent review and full tool-selected affected B/A, maximum1 Portal Docker/native0; all Phase6/default/full Hub exits remain OPEN."
lines.insert(positions[0] + 2, row + newline + newline)
handoff.write_bytes(b"".join(lines))
print("Bounded actual UTF8 source-literal claim prepared; source unchanged")
