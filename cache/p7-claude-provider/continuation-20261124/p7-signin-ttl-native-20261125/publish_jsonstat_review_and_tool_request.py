"""Publish scoped review closure and concrete two-path ownership request."""
from pathlib import Path

C = Path('C:/Users/NSDAA/CRYPTO')
L = Path('C:/Users/NSDAA/.codex/worktrees/d4ff/CRYPTO/.cache/p7-continuation-20261124')
entry = b'- **P7 JSONSTAT SAME REVIEW CLOSED / TWO-PATH OFFICIAL TOOL REQUEST, 2026-11-25:** SAME reviewa26c4ae4 closes exact06e53/core2ec/host1b04/program9dba and actualLinux6/6aaf, no effect grant; Root read full artifact. No blind retry on fresh unresolved6414/6416. Concrete same-check witness proposal97dcbdca/ZIP09b747c8 preserves original command/default/validation/SSH/120s and adds only internaloptin closed2s self+recheckedancestry in the SAME remote call, no CLI/thirdSSH/CACHEproxy/argvrewrite/PIDwhitelist. Root requested actual P6 adoption or exclusive bounded release of linux_gate.py133d7f7d and test_linux_gate_router.pyd446f019 onCODE1c6; no tracked edits or retrospective association. Incident737 and future tested tool source W must have separate exact before/after identities. R6b current reader successor is independently being prepared with oldlegacy36/reviewchain retained, fixede919 current deltas and original fullqualification requirements; default stays NOT_READY until actualB+requiredA/HYG. Target remains HELD; all current native/phase/release/deploy obligations OPEN.\n\n'
for repo in (C, L):
    path = repo / 'docs/HANDOFF.md'
    old = path.read_bytes()
    assert b'P7 JSONSTAT SAME REVIEW CLOSED / TWO-PATH OFFICIAL TOOL REQUEST' not in old
    path.write_bytes(entry + old)
for name in ('report.md', 'closure-plan.md'):
    with (L / 'docs/evidence/phase-7' / name).open('ab') as out:
        out.write(b'\n\n' + entry)
print('Recorded exact scoped review and two-path source ownership request without phase credit.')
