import sys

sys.path[:0] = ["src", "."]
from tests.unit.control import support as s
from trader.sys.control.authority import AuthorityRefusedError, AuthorityState, VoidReason

clk = s.clock()
a = AuthorityState(audit=s.RecordingAudit(), fallback=s.RecordingFallback(), clock=clk)
p = s.package()
c = s.consent(p)
r1 = a.go_live(consent=c, package=p, actor="HUMAN")
a.void(VoidReason.STOP_LIVE, actor="HUMAN")
clk.advance_ns(1)
try:
    r2 = a.go_live(consent=c, package=p, actor="HUMAN")
    print("1 REPLAY of the voided consent 1 ns later re-authorized:", a.live_authorized, r1.consent_id == r2.consent_id)
except AuthorityRefusedError as e:
    print("1 refused", e.reason)
