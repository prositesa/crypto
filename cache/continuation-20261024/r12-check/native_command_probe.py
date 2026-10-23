import faulthandler
import sys
from pathlib import Path

sys.path.insert(0, str(Path.cwd()))
faulthandler.dump_traceback_later(20)
from tests.unit.ctl.risk_support import ScenarioRiskWiring, run_risk_check, scenario_intent

path = Path('.cache/continuation-20261024/r12-check/intent-native-probe.json')
path.write_text(scenario_intent().model_dump_json(), encoding='utf-8')
wiring = ScenarioRiskWiring()
code, stdout, stderr = run_risk_check(wiring, ['check', '--intent', str(path), '--wait-s', '1', '--equity', '10000'])
print(stdout)
print(stderr)
print('EXIT', code, 'RESULTS', len(wiring.results))
if wiring.results:
    print(wiring.results[0].verdict.model_dump_json())
if not wiring.results:
    import asyncio
    from trader.admin.ctl.risk import _check_request, CheckArguments
    asyncio.run(wiring.check(_check_request(CheckArguments(intent_file=str(path), wait_s=1))))
faulthandler.cancel_dump_traceback_later()
assert code == 0
