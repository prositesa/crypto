import pathlib

p = pathlib.Path("src/trader/adapters/binance/settings.py")
s = p.read_text(encoding="utf-8")

old = '''The composition root builds this object from the configuration (``exchange.rest_base`` and the
keys named above); no value is read from the environment here and no host name is written in the
code. Defaults exist only where a document gives the number (each is named with its source) or
where it is an engineering bound that says so.
"""'''
new = '''The composition root builds this object from the configuration (``exchange.rest_base`` and the
keys named above); no value is read from the environment here and no host name is written in the
code. Defaults exist only where a document gives the number (each is named with its source) or
where it is an engineering bound that says so.

Single definition (GL 4.1, review finding F9): the three numbers that are configuration keys
(``exec.recv_window_ms``, ``rate.ip_weight_fraction`` and the ``time.*`` thresholds of
``ClockOffsetPolicy``) have their default in the registry (``trader.config.keys``, the clock module
for ``time.*``). The field defaults below READ those definitions; they are not second copies, and
the composition root (``trader.admin.ctl.real_wiring``) passes the configured values explicitly.
"""'''
assert old in s
s = s.replace(old, new)

old = '''from trader.adapters.binance.budget import DEFAULT_IP_WEIGHT_LIMIT_PER_MINUTE
from trader_domain.clock import ClockOffsetPolicy
'''
new = '''from trader.adapters.binance.budget import DEFAULT_IP_WEIGHT_LIMIT_PER_MINUTE
from trader.config.keys import (
    RATE_IP_WEIGHT_FRACTION_DEFAULT,
    RECV_WINDOW_DEFAULT_MS,
    RECV_WINDOW_MAX_MS,
)
from trader_domain.clock import ClockOffsetPolicy
'''
assert old in s
s = s.replace(old, new)

old = '''MAX_RECV_WINDOW_MS: Final = 60_000
"""BX-TIME-01: the account endpoints list 60000 ms as the largest ``recvWindow``."""
DEFAULT_RECV_WINDOW_MS: Final = 5_000
"""``exec.recv_window_ms`` (BX-CFG-02; BX-TIME-01: Binance recommends 5000 or less)."""
DEFAULT_IP_WEIGHT_FRACTION: Final = 0.5
"""``rate.ip_weight_fraction`` (BX-CFG-14): the share of the pool the non-PROTECT lanes may use."""
'''
assert old in s
s = s.replace(old, '')

old = '''    recv_window_ms: int = Field(default=DEFAULT_RECV_WINDOW_MS, gt=0, le=MAX_RECV_WINDOW_MS)
    ip_weight_fraction: float = Field(
        default=DEFAULT_IP_WEIGHT_FRACTION, gt=0, le=1, allow_inf_nan=False
    )
'''
new = '''    recv_window_ms: int = Field(default=RECV_WINDOW_DEFAULT_MS, gt=0, le=RECV_WINDOW_MAX_MS)
    """``exec.recv_window_ms`` (BX-CFG-02; BX-TIME-01: Binance recommends 5000 or less)."""
    ip_weight_fraction: float = Field(
        default=RATE_IP_WEIGHT_FRACTION_DEFAULT, gt=0, le=1, allow_inf_nan=False
    )
    """``rate.ip_weight_fraction`` (BX-CFG-14): the share of the pool the non-PROTECT lanes use."""
'''
assert old in s
s = s.replace(old, new)
p.write_text(s, encoding="utf-8", newline="\n")
