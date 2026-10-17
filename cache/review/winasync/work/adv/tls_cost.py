import time, sys
from adv.common import *
from trader.adapters.base.transport.tls import build_tls_context
for i in range(3):
    t0 = time.perf_counter()
    ctx = build_tls_context(None)
    print(f"build_tls_context(None) call {i+1}: {(time.perf_counter()-t0)*1000:.0f} ms; verify_mode={ctx.verify_mode} check_hostname={ctx.check_hostname} certs={len(ctx.get_ca_certs())}")
