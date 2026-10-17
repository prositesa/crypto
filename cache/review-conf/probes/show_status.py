import sys
from tests.unit.ctl.world import world
with world() as w:
    s = w.run("exchange", "status", "--symbols", "BTCUSDT,ETHUSDT")
    print("EXIT", s.code)
    print(s.stdout)
    print("STDERR", s.stderr)
