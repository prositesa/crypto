"""Post-gate edits: read-only routing chains; a deterministic veto-order test (kills M44c)."""
from pathlib import Path
def edit(path, old, new):
    p = Path(path); t = p.read_text(encoding="utf-8")
    assert t.count(old) == 1, old[:70]
    p.write_text(t.replace(old, new), encoding="utf-8", newline="\n")
E = r"C:/Users/NSDAA/CRYPTO-brain/src/trader_domain/brain_ensemble.py"
edit(E, '''            _check_chain(role, chain)
        if self.forecasters is not None:
            _check_chain(Role.FORECASTER, tuple(sorted(self.forecasters, key=str)))''',
'''            _check_chain(role, chain)
        if self.forecasters is not None:
            _check_chain(Role.FORECASTER, tuple(sorted(self.forecasters, key=str)))
        # A copy the caller cannot change afterwards (the routing of a cycle is fixed).
        object.__setattr__(self, "chains", MappingProxyType(dict(self.chains)))''')
T = r"C:/Users/NSDAA/CRYPTO-brain/tests/unit/brain/test_ensemble.py"
edit(T, '''def test_the_outcome_ignores_the_order_of_the_answers() -> None:''',
'''def test_the_veto_ignores_the_order_of_the_risk_answers() -> None:
    # M44: the blocking answers and the relieving one are chosen by provider, never by order.
    blocked = full_quorum("ENTER_LONG", "BLOCKING")
    second = role_answer(Role.RISK, P.AGY_CLI, advice("RISK", "HOLD", "BLOCKING"))
    assert outcome([*blocked, second]).sha256() == outcome([second, *reversed(blocked)]).sha256()
    reliefs = [
        role_answer(Role.RISK, P.GROK_CLI, advice("RISK", "HOLD", "MINOR")),
        role_answer(Role.RISK, P.AGY_CLI, advice("RISK", "HOLD", "NONE")),
    ]
    first = outcome([*blocked, *reliefs])
    assert first.sha256() == outcome([*reversed(reliefs), *blocked]).sha256()
    assert first.veto.relieved_by == reliefs[1].request_id


def test_routing_keeps_its_own_copy_of_the_chains() -> None:
    chains = {Role.FINAL: (P.CLAUDE_CLI,)}
    routing = RoleRouting(chains=chains)
    chains[Role.FINAL] = (P.CODEX_CLI,)
    assert routing.chain(Role.FINAL, EVERYONE) == (P.CLAUDE_CLI,)


def test_the_outcome_ignores_the_order_of_the_answers() -> None:''')
print("ok")
