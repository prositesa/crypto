import asyncio
import sys
from pathlib import Path
sys.path.insert(0, str(Path.cwd()))
from tests.unit.ctl.risk_support import ScenarioRiskWiring, scenario_intent
from trader.admin.ctl.risk import CheckArguments, _check_request
from trader.admin.ctl.risk_wiring import R12CheckWiring

def trace(frame, event, argument):
    filename = frame.f_code.co_filename.replace('\\', '/')
    if '/trader_domain/risk_' not in filename:
        return None
    if event == 'exception':
        kind, error, _ = argument
        if kind not in (StopIteration, GeneratorExit):
            print('DOMAIN_EXCEPTION', filename.rsplit('/', 1)[-1], frame.f_lineno,
                  frame.f_code.co_name, kind.__name__, str(error), flush=True)
    return trace

class Traced(R12CheckWiring):
    async def _preview(self, *args, **kwargs):
        sys.settrace(trace)
        try:
            return await super()._preview(*args, **kwargs)
        finally:
            sys.settrace(None)

path = Path('.cache/continuation-20261024/r12-check/intent-math-trace.json')
path.write_text(scenario_intent().model_dump_json(), encoding='utf-8')
wiring = ScenarioRiskWiring()
result = asyncio.run(Traced(wiring.resources, wiring.inputs).check(
    _check_request(CheckArguments(intent_file=str(path), wait_s=10))))
print('VERDICT', result.verdict.model_dump_json())
