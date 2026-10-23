"""Actual native catalog scheduling controls plus the three failed strict-parser cases."""
import sys
from pathlib import Path
from decimal import Decimal
sys.path.insert(0, str(Path.cwd()))
from tests.unit.ctl.risk_support import ScenarioRiskWiring, scenario_intent, run_risk_check, DATA
from trader_domain.risk_intent import RiskBook, parse_intent_json
from trader_domain.risk_codes import RiskCode

for name in ("intent_btc_long.json", "intent_tradfi_long.json", "intent_coinm_long.json"):
    intent = parse_intent_json((DATA/name).read_text(encoding="utf-8"))
    assert intent.book is RiskBook.PAPER and intent.entry_price == Decimal(1000)
print("STRICT_FIXTURES PASS 3", flush=True)

path = Path(".cache/continuation-20261024/r12-check/catalog-control-intent.json")
path.write_text(scenario_intent().model_dump_json(), encoding="utf-8")
wiring = ScenarioRiskWiring(interleave_risk_listing=True)
code, out, err = run_risk_check(wiring, ["check", "--intent", str(path), "--wait-s", "10"])
assert not err, err
assert wiring.catalog_interleavings == [True], wiring.catalog_interleavings
assert code == 1, (code, out, err)
verdict = wiring.results[0].verdict
assert RiskCode.INSTRUMENT_UNMAPPED in verdict.reason_codes, verdict
assert verdict.dry_run and verdict.reservation_id is None
repo = wiring.runtime.clock_bundle.repository
assert repo.read(RiskBook.PAPER).ledger.items == ()
assert repo._capture_root().records == ()
print("CATALOG_INTERLEAVING_NATIVE PASS", code, verdict.reason_codes, flush=True)
