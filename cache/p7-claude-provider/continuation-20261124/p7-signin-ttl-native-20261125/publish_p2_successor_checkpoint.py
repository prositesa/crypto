"""Record measured P2 corrections and exact successor; no effect acceptance."""
from pathlib import Path

C = Path('C:/Users/NSDAA/CRYPTO')
L = Path('C:/Users/NSDAA/.codex/worktrees/d4ff/CRYPTO/.cache/p7-continuation-20261124')
entry = b'- **P7 P2 SUCCESSOR MEASURED / SAME FINAL EFFECT REVIEW PENDING, 2026-11-25:** Source92835f36/host8ccc unchanged, exact manifestba05c7ad/program5393d2fa/P2ZIP6e540280/27 byteverified by Root8ae4ddb8. Only OPEN132cd two findings repaired: fresh fast check immediately before timer rearm and primary/cause preservation when refusal output fails. Actual original Linux DIAG causal2/3bba1641 GREEN2 in0.003s with eight original archive members, clean737 receipt and owned freshfreeze cleanup. Same real timerfd before clears expiry/rearms2s and reaches ownleaf deletion; after DISPOSITION_DEADLINE retains leaf/readable expiry/remaining0. Actual closed-reader pipe before raises BrokenPipe instead of exit; after keeps initiating refusal/priorcause plus BrokenPipe secondary and exit3. Original9+unknown3 retained by exact AST reuse; old7583/4be9/433ae/OPEN132cd remain immutable. Static7 GREEN; native full post-entry kernel_guard2s still UNMEASURED and refusal unchanged. SAME successor review requested, no effect/new target read/native retry. test2/737 incident still HELD; nextTTL e919 readinessd608 remains unexecuted. Whole phase/prior5+6/currentfullQA/vendor/composed/PAPER/recovery/train/release/deploy OPEN.\n\n'
for repo in (C, L):
    path = repo / 'docs/HANDOFF.md'
    old = path.read_bytes()
    assert b'P7 P2 SUCCESSOR MEASURED / SAME FINAL EFFECT REVIEW PENDING' not in old
    path.write_bytes(entry + old)
for name in ('report.md', 'closure-plan.md'):
    with (L / 'docs/evidence/phase-7' / name).open('ab') as out:
        out.write(b'\n\n' + entry)
with (C / 'docs/spec/mistakes-ledger.md').open('ab') as out:
    out.write(b'\n- P7 disposition deadline/output, 2026-11-25: call the existing active/deadline check immediately before rearming a phase timer; otherwise final capture/return/comparison can let a new timer erase the expired original horizon. Keep a refusal as primary when evidence output itself fails, attaching output error as secondary. Actual Linux before/after2 with SAME timerfd and a closed-reader pipe distinguishes both failures (3bba1641, source92835f36); no native/phase credit.\n')
print('Recorded measured two-finding successor and retained exact review/effect boundary.')
