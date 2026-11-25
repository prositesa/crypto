from pathlib import Path

root = Path('C:/Users/NSDAA/CRYPTO')
lane = Path('C:/Users/NSDAA/.codex/worktrees/d4ff/CRYPTO/.cache/p7-continuation-20261124')
entry = b'- **P7 e919 TTL actual terminal / new773 custody HELD, 2026-11-25:** DIAG-P7-SIGNIN-TTL-E9193B3-TEST2-20261125 receipt is TERMINAL3/PROVEN_CLEAN_AND_UNCHANGED at12:50:08Z (outer1). Actual bounded child report records attestd PermissionError13 at CredentialAudit.__enter__:260 opening inherited cwd after UID drop; marker and public audit directory were already admitted. Real900s never started. Original canonical-log archive396faf621858fb29d1a8ca6f83b117ef68ed9659f09285aa626b1699d9bec4f3 has15 CRC/all-byte-verified members; next-e919-actual/TERMINAL_RESULT.json SHA7d4a940eee17a71dd63548da069f669a4b9b985c785eb454c73dc0e82039af3d. New role77371db3c3972199d4e9775df026f5a7/dev27ino36966953 remains ROOT_ROLE_CLEANUP_UNCONFIRMED; reused inode conveys no old280 facts/decision. No nextrole/frozen removal. P6 explicit RELEASE3 SHA65f14c37 authorizes SAME sole P7 writer p7_finish_disposition only worker cwd slash afterdrop, dependent fixture SHA literal, NEW worker-cwd regression after claim/push/terminalSync. Audit9a50/UID/caps/FD/CLIcwd/deadlines unchanged; old737 cause remains UNKNOWN. Separate CACHE worker prepares current-case metadata only; SAME review and fresh RootONE precede any target read/effect. Full phase acceptance/vendor/PAPER/recovery/qualification/finaltrain/deploy stay OPEN.\n\n'
for repo in (root, lane):
    path = repo / 'docs/HANDOFF.md'
    raw = path.read_bytes()
    assert b'P7 e919 TTL actual terminal / new773 custody HELD' not in raw
    path.write_bytes(entry + raw)
lesson = b'\n- 2026-11-25 / P7 e919 native TTL fixture: actual child diagnostic errno13 pinpoints opening inherited Root-private cwd after worker UID drop; environment sanitization does not change cwd. Marker/public audit checks already succeeded, so weakening directory permissions would address the wrong boundary. Preserve all three real negative audit forms; smallest authorized fix sets worker cwd to slash before guard/audit and updates its source pin, with real unprivileged inaccessible-cwd causal proof. Native TTL900 did not start; terminal3/archive396faf/new773 custody remains distinct from retired old737/280 even when inode is reused.\n'
for repo in (root, lane):
    with (repo / 'docs/spec/mistakes-ledger.md').open('ab') as file:
        file.write(lesson)
print('Published terminal evidence and measured lesson without replacing prior coordination.')
