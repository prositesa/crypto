import faulthandler
import sys
from pathlib import Path

sys.path.insert(0, str(Path.cwd()))
faulthandler.dump_traceback_later(20)
from tests.unit.ctl.risk_support import ScenarioRiskWiring, run_risk_check, scenario_intent
from trader.risk.inputs import _current
target = _current.__code__
def observe(frame, event, result):
    if event == 'return' and frame.f_code is target:
        values = frame.f_locals
        print('GUARD_CURRENT', result, 'age', values['now_utc_ns']-values['facts'].as_of_ns,
              'max', values['max_age_ns'])
sys.setprofile(observe)

path = Path('.cache/continuation-20261024/r12-check/intent-native-probe.json')
path.write_text(scenario_intent().model_dump_json(), encoding='utf-8')
wiring = ScenarioRiskWiring()
code, stdout, stderr = run_risk_check(wiring, ['check', '--intent', str(path), '--wait-s', '1', '--equity', '10000'])
sys.setprofile(None)
print(stdout)
print(stderr)
print('EXIT', code, 'RESULTS', len(wiring.results))
if wiring.results:
    print(wiring.results[0].verdict.model_dump_json())
if wiring.hub:
    print('DIAGNOSTICS', wiring.hub.diagnostics())
    print('SNAPSHOT', wiring.hub.view.symbol('BTCUSDT'))
if wiring.streams:
    print('SESSIONS', [(item.peer.endpoint.target.url, item.peer.subscriptions, item.frames_received) for item in wiring.streams.sessions])
if wiring.http:
    print('REQUESTS', [item.path for item in wiring.http.requests])
if not wiring.results:
    import asyncio
    from trader.admin.ctl.risk import _check_request, CheckArguments
    asyncio.run(wiring.check(_check_request(CheckArguments(intent_file=str(path), wait_s=1))))
faulthandler.cancel_dump_traceback_later()
assert code == 0
