"""Publish actual first disposition refusal and separate source contract defect."""
from pathlib import Path

C = Path('C:/Users/NSDAA/CRYPTO')
L = Path('C:/Users/NSDAA/.codex/worktrees/d4ff/CRYPTO/.cache/p7-continuation-20261124')
entry = b'- **P7 ACTUAL ONE DISPOSITION PRECHECK REFUSED / SOURCE STAT CONTRACT DEFECT, 2026-11-25:** Root read SAME successorC0 b6bdd2d7 on exactba05/core9283/host8ccc and recorded ONE decisioncf35fd38. Actual09:13:52.681-53.142 UTC remoteexit3/hostshell1/source737held, archive62a6204e/6CRC+byteverified by Root6dabe1c7. Prior6394/6396 explicitly ABSENT; freshRoot6404/PPID69/PGID=SID6404/birth33203044/UID0 caused ROOT_PROCESS_SINCE_CASE_UNRESOLVED at PRECHECK, before ALL_PREFLIGHT_COMPLETE or deletion. Namespace not removed; marker-retention UNCONFIRMED, exact secondary reason not emitted and not inferred. No extra target read/retry/signal/cleanup. Separately Root offline source read proves read_record.stat returns tuple while expected JSON stat is list: two direct equality consumers in public-record guard and retain_marker always reject identical records. This is a concrete additional source bug, not a claimed measured secondary cause or original737 backend fix. Same CACHE writer owns only bounded stat comparison/secondary-diagnostic successor and faithful real-record JSON Linux controls; disjoint fixed6404 public-read preparation reuses actual P6v5 generic mechanics without P6 facts. SAME specific reviews and new Root decision precede any future read/effect. test2/737 originalINFRA/frozen remain HELD; original900/composed/vendor/currentqualification/PAPER/recovery/wholephase/finaltrain/prior5+6/release/deploy OPEN.\n\n'
for repo in (C, L):
    path = repo / 'docs/HANDOFF.md'
    old = path.read_bytes()
    assert b'P7 ACTUAL ONE DISPOSITION PRECHECK REFUSED / SOURCE STAT CONTRACT DEFECT' not in old
    path.write_bytes(entry + old)
for name in ('report.md', 'closure-plan.md'):
    with (L / 'docs/evidence/phase-7' / name).open('ab') as out:
        out.write(b'\n\n' + entry)
print('Recorded one actual refusal, intact ownership, and separately proven stat contract defect.')
