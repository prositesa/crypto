"""H4-D6: a read (or sbox's write.status) that raises leaves the last consistent verdict in
force: entries stay allowed while no pass completes (fail open).

Plan: H4 "fail closed on any failed read"; 7.3 UNKNOWN; M66.

Product: src/trader/recon/recon.py ``Recon._run`` (~lines 1227-1389) and ``_sent_bindings``
(~2028) await the ports with no handling; the exception leaves Recon unchanged: ``last`` is the
previous consistent pass, so ``entries_allowed()`` stays True and ``state()`` RUNNING for as
long as every pass raises. The VenueReads and GuardSentStatus protocols
(src/trader_domain/venue_ports.py, recon.py ``GuardSentStatus``) do not promise never to raise,
and the composition that would catch it (E17) is not built.
"""

from _rig import boot, verdict

boot()

from tests.hardening.h4.drift import Shown, gps_id, h4_rig  # noqa: E402
from trader_domain.exec_ids import Ownership  # noqa: E402

open_after = []
for label in ("positions read raises", "sbox write.status raises"):
    h4 = h4_rig()
    h4.settle()
    if label.startswith("positions"):
        h4.usd.raises["positions"] = ConnectionResetError("reset by peer")
    else:
        h4.usd.rename[h4.stop_cid()] = Shown(gps_id(), Ownership.OWN)
        h4.local.lost_rows.add(h4.stop_cid())
        h4.sbox.down = ConnectionRefusedError("sbox.sock")
    for _ in range(3):
        h4.advance_s(6)
        try:
            h4.full()
        except (ConnectionResetError, ConnectionRefusedError):
            pass
    if h4.recon.entries_allowed():
        open_after.append(f"{label}: entries_allowed()=True, state={h4.recon.state().value}")

verdict(
    "H4-D6",
    bool(open_after),
    "; ".join(open_after),
    "a pass that cannot read is UNKNOWN: entries refused (RECONCILIATION_PENDING) until a "
    "complete pass is judged",
)
