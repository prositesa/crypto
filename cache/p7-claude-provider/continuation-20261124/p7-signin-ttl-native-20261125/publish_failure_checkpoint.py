from pathlib import Path

root = Path('C:/Users/NSDAA/CRYPTO')
lane = Path('C:/Users/NSDAA/.codex/worktrees/d4ff/CRYPTO/.cache/p7-continuation-20261124')
entry = b'- **P7 ORIGINAL TTL ACTUAL INFRA / TEST2 HELD, 2026-11-25:** Official DIAG-P7-SIGNIN-TTL-7376895-TEST2-20261125 on exact737 ended INFRA/UNQUALIFIED, receipt TERMINAL exit3/source PROVEN_CLEAN_AND_UNCHANGED (outer shell1). Actual native fixture3829 read did not equal required L after accepted R+guarded_ns; runner/real900s never started. Actual byte/internal child cause unrecorded, not inferred EOF/backend. Original q archive9e6b1bfa/resultd02689b0 in canonical p7-signin-ttl-native-20261125 preserve canonical Root-role logs/courier/source guard/receipt. ROOT_ROLE_CLEANUP_UNCONFIRMED holds test2/run28065dcd445a89c8064e3ddf842a396e/dev27ino36966953 and owned frozen/staging; no extraSSH/census/load/signal/manualcleanup/retry/nextcomposed. P6 explicit db90c77d SOURCE3 lease goes to sole P7 writer p7_r4_status_admission after own isolated claim+terminalSync; no _b6_worker-body/Gate/Kernel/Source17/financial lease. Bounded child diagnostics and NEW causal test only, actual guard/FD/reap/Clock/secret limits held. Separate P7 helper prepares fixed public metadata workflow; SAME specific review precedes its first read, actual facts precede any guarded disposition. P6test/e694 is separate; no copied births/DATAbefore or success census. Wholephase/currentqual/HYG/vendor/PAPER/recovery/finaltrain/deploy OPEN.\n\n'
for repo in (root, lane):
    path = repo / 'docs/HANDOFF.md'
    raw = path.read_bytes()
    assert b'P7 ORIGINAL TTL ACTUAL INFRA / TEST2 HELD' not in raw
    path.write_bytes(entry + raw)
ledger = root / 'docs/spec/mistakes-ledger.md'
with ledger.open('ab') as file:
    file.write(b'\n- 2026-11-25 / P7 real-TTL native737: original attester R handshake passed but required L assertion failed before runner/TTL900. Generic AssertionError and fork os._exit path do not record actual byte/child cause; no EOF/backend diagnosis is justified. Actual9e6b archive/d026 result retained; cleanupUNCONFIRMED means test2/frozen remain held and no next case. P6 source3 lease db90 authorizes bounded diagnostics/causal proof, not weakened readiness or cleanup bypass.\n')
print('Recorded actual native failure and preserved all prior document bytes.')
