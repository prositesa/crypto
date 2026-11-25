"""Record actual public read and the concrete same-check transport gap."""
from pathlib import Path

C = Path('C:/Users/NSDAA/CRYPTO')
L = Path('C:/Users/NSDAA/.codex/worktrees/d4ff/CRYPTO/.cache/p7-continuation-20261124')
entry = b'- **P7 ACTUAL6404 READ / SAME-CHECK TRANSPORT ASSOCIATION GAP, 2026-11-25:** SAME readonly29fd/RootONE4f8b produced actual09:31:49.776-50.781 exit0/source737held, archive4594366a/7bytes and Rootparenta1c5890f. PID6404 absent; parent69/birth1083 owns stableSSHDbinary27:35786384 andTCP/TCP6LISTEN22. NEW outside-observerRoot6414/birth33310753 and6416/birth33310762 remain UNRESOLVED; observer6423 chain6422/6420/69/1. Publicrecords/DATAstat equal old snapshot; currentlegacy2hash unmeasured. No inference from timing/name/parent, signal/flock/delete/retry/native. Offline source confirms originalcheck_target validates hostname/UID/paths and returnsNone, no same-call remote ancestry; repeated newPID reads cannot repair association. Helper prepares minimal opt-in official owner-leased same-check numeric witness proposal, no CACHEproxy/commandrewrite/thirdSSH/defaultchange. JSONSTAT06e53/79b2 successor review remains pending; no effect before actual association/freshguards. R6b currente919 audite51d is UNREADY:source36=32held/4changed, oldreaderfc65 pinsA730/current13mismatch and realcurrentqualifyingB+requiredA/HYG missing. New bounded current-reader preparation only; no inventedSource0 or vendorinstall. test2/737 held and all actual900/composed/vendor/phase/train/release/deploy obligations OPEN.\n\n'
for repo in (C, L):
    path = repo / 'docs/HANDOFF.md'
    old = path.read_bytes()
    assert b'P7 ACTUAL6404 READ / SAME-CHECK TRANSPORT ASSOCIATION GAP' not in old
    path.write_bytes(entry + old)
for name in ('report.md', 'closure-plan.md'):
    with (L / 'docs/evidence/phase-7' / name).open('ab') as out:
        out.write(b'\n\n' + entry)
print('Recorded actual read, unresolved new process pair and exact offline transport contract.')
