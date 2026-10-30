from pathlib import Path
p = Path("tests/unit/execution/test_rc_ft.py")
s = p.read_text()
a = '''        rig.venue.faults = type(rig.venue.faults)(
            (type(fault(FaultKind.QUERY_LAG).remaining[0])(FaultKind.QUERY_LAG, "order_by_client_id", 0, None),)
        )
'''
b = '''        rig.venue.faults = FaultScript((Fault(FaultKind.QUERY_LAG, "order_by_client_id", 0, None),))
'''
assert a in s
s = s.replace(a, b)
s = s.replace("from trader.adapters.sim.scripts import FaultKind\n", "from trader.adapters.sim.scripts import Fault, FaultKind, FaultScript\n")
p.write_text(s)
