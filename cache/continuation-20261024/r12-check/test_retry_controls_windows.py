"""Windows actual-native probes; canonical command-module acceptance remains on Linux."""
import sys
from pathlib import Path
sys.path.insert(0, str(Path.cwd()))
import pytest
from tests.unit.ctl.risk_support import ScenarioRiskWiring, scenario_intent, run_risk_check
from trader_domain.risk_intent import RiskBook
from trader_domain.risk_codes import RiskCode


@pytest.mark.parametrize(("conflicts", "missing", "approved"), [(1, False, True), (3, False, False), (0, True, False)])
def test_native_retry_control(tmp_path, conflicts, missing, approved):
    path = tmp_path / "intent.json"
    path.write_text(scenario_intent().model_dump_json(), encoding="utf-8")
    wiring = ScenarioRiskWiring(catalog_conflicts=conflicts, missing_risk_symbol=missing)
    code, out, err = run_risk_check(wiring, ["check", "--intent", str(path), "--wait-s", "10"])
    assert not err, err
    reads = wiring.http.catalog_reads - 2
    if approved:
        assert code == 0, (code, out, err, wiring.results)
        assert reads == 2, reads
        assert wiring.catalog_interleavings == [True]
    else:
        assert code == 1, (code, out, err)
        if missing:
            assert reads == 1, reads
            assert wiring.catalog_interleavings == []
        else:
            assert 1 <= reads <= 3, reads
            assert wiring.catalog_interleavings == [True] * reads
        assert RiskCode.INSTRUMENT_UNMAPPED in wiring.results[0].verdict.reason_codes
    verdict = wiring.results[0].verdict
    assert verdict.dry_run and verdict.reservation_id is None
    repo = wiring.runtime.clock_bundle.repository
    assert repo.read(RiskBook.PAPER).ledger.items == ()
    assert repo._capture_root().records == ()
    print("NATIVE_RETRY_CONTROL", conflicts, missing, "reads", reads, "result", verdict.decision)


def test_previously_failed_simulation_native(tmp_path):
    path = tmp_path / "intent.json"
    path.write_text(scenario_intent().model_dump_json(), encoding="utf-8")
    wiring = ScenarioRiskWiring()
    code, out, err = run_risk_check(wiring, ["check", "--intent", str(path), "--mode", "SIMULATION", "--wait-s", "10", "--equity", "10000"])
    assert code == 0 and not err, (code, out, err)
    assert wiring.results[0].verdict.book is RiskBook.SIMULATION
    assert wiring.http.closed and wiring.streams.closed
