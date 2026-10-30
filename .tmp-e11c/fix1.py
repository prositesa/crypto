from pathlib import Path
p = Path("tests/unit/execution/e11_support.py")
s = p.read_text()
def rep(a, b):
    global s
    assert s.count(a) == 1, a[:60]
    s = s.replace(a, b, 1)
rep("from typing import cast\n", "from typing import Protocol, cast\n")
rep("from trader.execution.engine import ExecEngine, ExecTiming, Occupancy\n",
    "from trader.execution.engine import ExecEngine, ExecJournal, ExecTiming, ExecutionReport, Occupancy\n")
rep("from trader_domain.venue_ports import DispatchToken\n", "from trader_domain.venue_ports import DispatchToken, VenueWrites\n")
rep('class SinkLike:\n', 'class SinkLike(Protocol):\n')
rep('''            journal=cast("object", journal),  # type: ignore[arg-type]
            writes=cast("object", CrashWrites(self.venue, self.crash, self.events, self.clock, boot)),  # type: ignore[arg-type]
''', '''            journal=cast("ExecJournal", journal),
            writes=cast(
                "VenueWrites", CrashWrites(self.venue, self.crash, self.events, self.clock, boot)
            ),
''')
rep('''def submit(engine: ExecEngine, intent: TradeIntent, deadline_ns: int) -> object:''',
    '''def submit(engine: ExecEngine, intent: TradeIntent, deadline_ns: int) -> ExecutionReport:''')
rep('''        capital=(SimCapital(key=p.key, wallet=D(100000), isolated_collateral=D(10000), leverage=10),),''',
'''        capital=(
            SimCapital(key=p.key, wallet=D(100000), isolated_collateral=D(10000), leverage=10),
        ),''')
p.write_text(s)
print("ok")
