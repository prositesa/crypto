import sys
from pathlib import Path
sys.path.insert(0, str(Path.cwd()))
from tests.unit.ctl.risk_support import DATA, MeasuredScenarioInputs, ScenarioRiskWiring, run_risk_check, scenario_intent
from trader.admin.ctl.risk import read_book_file
from trader.admin.ctl.exit_codes import exit_code_for_verdict
from trader_domain.risk_intent import RiskBook
from trader_domain.venues import VenueId

folder = Path('.cache/continuation-20261024/r12-check')
def intent_path(name):
    path = folder / name
    path.write_text(scenario_intent().model_dump_json(), encoding='utf-8')
    return str(path)

simulation = ScenarioRiskWiring()
code, stdout, stderr = run_risk_check(simulation, ['check', '--intent', intent_path('simulation-check.json'), '--mode', 'SIMULATION', '--wait-s', '10', '--equity', '10000'])
assert code == 0, (stdout, stderr)
assert simulation.results[0].verdict.book is RiskBook.SIMULATION
assert simulation.runtime.clock_bundle.repository._capture_root().records == ()
assert simulation.runtime.clock_bundle.repository.read(RiskBook.SIMULATION).ledger.items == ()
assert simulation.http.closed and simulation.streams.closed
print('SIMULATION_NATIVE PASS', simulation.results[0].verdict.decision, simulation.results[0].used_request_weight, flush=True)

book = ScenarioRiskWiring()
code, stdout, stderr = run_risk_check(book, ['check', '--intent', intent_path('book-check.json'), '--book', str(DATA/'book_four_longs.json'), '--wait-s', '1'])
assert not stderr, stderr
assert book.results and code == exit_code_for_verdict(book.results[0].verdict)
expected = {row.held.key for row in read_book_file(str(DATA/'book_four_longs.json'))}
account = book.runtime.account.account(RiskBook.PAPER, VenueId.BINANCE)
assert account is not None and len(account.positions) == 4
assert {row.key for row in account.positions} == expected
assert isinstance(book.projections, MeasuredScenarioInputs)
assert expected <= set(book.projections.quoted_keys)
assert book.runtime.clock_bundle.repository._capture_root().records == ()
assert book.runtime.clock_bundle.repository.read(RiskBook.PAPER).ledger.items == ()
print('FOUR_POSITION_NATIVE PASS', code, book.results[0].verdict.reason_codes, flush=True)

unknown = ScenarioRiskWiring(measured=False)
code, stdout, stderr = run_risk_check(unknown, ['check', '--intent', intent_path('unknown-check.json'), '--wait-s', '1'])
assert not stderr and unknown.results, stderr
assert code != 0 and code == exit_code_for_verdict(unknown.results[0].verdict)
assert len(unknown.results[0].public_data_gaps) == 3
assert 'public input gap' in stdout
print('PRODUCTION_UNKNOWN_NATIVE PASS', code, unknown.results[0].public_data_gaps, flush=True)
