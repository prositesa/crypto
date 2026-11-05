"""H4-D8: the exit reason of one closed trade changes from pass to pass.

Plan: H4 "idempotent"; O06 (RC-FT19 e1) classification of a closure by its reducing fills.

Product: src/trader/recon/recon.py ``Recon._closures`` (~lines 1476-1512) classifies every open
own trade found flat again on every pass, from the fills of the CURRENT history window. The
window starts at the cursor (now - max(60 s, recon.max_resolve_s)); once it has passed the
closing fill, the same trade is reported as EXTERNAL_CLOSE. ``LocalStateSource.adopt`` receives
only the verdicts and the read, so Recon has no way to hand the first classification to the OMS
and nothing in Recon stops the re-classification (the E17 composition that might consume
``ReconPass.closures`` is not built).
"""

from _rig import boot, verdict

boot()

from tests.hardening.h4.drift import h4_rig  # noqa: E402

h4 = h4_rig()
h4.settle()
h4.rig.mark("81000.00")  # our stop fills: STOP_LOSS_HIT
reasons = []
for _ in range(4):
    h4.advance_s(61)
    result = h4.must_full()
    reasons.append(tuple(reason for _, reason in result.closures))
distinct = {r for rs in reasons for r in rs}
verdict(
    "H4-D8",
    len(distinct) > 1,
    f"closure reasons over 4 FULL runs 61 s apart: {reasons}",
    "one trade, one exit reason (STOP_LOSS_HIT) in every report, or reported once",
)
