from pathlib import Path
p = Path("tests/unit/execution/e11_support.py")
s = p.read_text()
def rep(a, b):
    global s
    assert s.count(a) == 1, a[:60]
    s = s.replace(a, b, 1)
rep('''@cache
def sim_entry(leg: int) -> tuple[TradeIntent, ApprovedOrderIntent, GateAnswer]:
    """A SIMULATION-book MANUAL entry (one per leg), its sealed approval and its GateAnswer."""
    original = make_intent(book=RiskBook.SIMULATION.value, leg=leg)''', '''_APPROVALS: dict[str, ApprovedOrderIntent] = {}


@cache
def sim_entry(serial: int) -> tuple[TradeIntent, ApprovedOrderIntent, GateAnswer]:
    """A SIMULATION-book MANUAL entry (one per serial, a distinct trigger reference, so a
    distinct ti_ id), its sealed approval and its GateAnswer."""
    original = make_intent(book=RiskBook.SIMULATION.value, trigger_ref=f"sim-entry-{serial}")''')
rep('''    assert approved.provenance.origin is intent.origin
    return intent, approved, GateAnswer(verdict=verdict, approval=approved)''', '''    assert approved.provenance.origin is intent.origin
    _APPROVALS[intent.intent_id] = approved
    return intent, approved, GateAnswer(verdict=verdict, approval=approved)''')
rep('''        approved = self.override.get(intent.intent_id, sim_entry(intent.leg)[1])''',
    '''        approved = self.override.get(intent.intent_id, _APPROVALS[intent.intent_id])''')
p.write_text(s)
