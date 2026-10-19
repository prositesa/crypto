import sys
sys.path.insert(0, r"C:/Users/NSDAA/CRYPTO-brain/src")
from trader_domain.brain_ids import *
from trader_domain.brain_catalog import ProviderId, Role
from trader_domain import brain_wire as w
c = cycle_id_of(1792000800000)
r = request_id_of(c, Role.FORECASTER, ProviderId.CLAUDE_CLI, 0)
f = w.encode_frame(w.LinkFrame(w.LinkVerb.CALL_CANCEL, w.CallCancel(request_id=r)))
print(f)
print(len(f) - 4, hex(len(f)-4))
