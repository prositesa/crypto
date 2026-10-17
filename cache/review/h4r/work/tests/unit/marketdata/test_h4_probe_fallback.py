"""H4 probe (review copy only): what the mark price fallback gives the verdicts while the arrays are dead."""

from tests.unit.marketdata.hubrig import make_hub, run_hub
from trader_domain.market_quality import InputKind

SYMBOL = "TSLAUSDT"


def test_fallback_marks_never_open_a_gate() -> None:
    rig = make_hub()
    log: list[tuple[str, str, str, bool]] = []

    async def main() -> None:
        await rig.hold(15)
        for _ in range(60):
            await rig.hold(1, market=False)  # the two market links fall silent
            verdict = rig.hub.view.verdict(SYMBOL)
            kinds = {item.kind: item for item in verdict.inputs}
            log.append(
                (
                    kinds[InputKind.MARK].state.value,
                    ",".join(r.name for r in kinds[InputKind.MARK].reasons),
                    kinds[InputKind.CONNECTION].state.value,
                    verdict.gate_open,
                )
            )
        print("\nfallback polls", rig.hub.diagnostics().fallback.polls)

    run_hub(rig, main)
    marks = [m for m, _, _, _ in log]
    print("MARK states per second:", marks)
    print("CONNECTION states:", sorted({c for _, _, c, _ in log}), "gate ever open:", any(g for *_, g in log))
    print("MARK reasons seen:", sorted({r for _, r, _, _ in log}))
