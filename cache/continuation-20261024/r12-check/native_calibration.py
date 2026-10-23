import asyncio
import json
import sys
from dataclasses import replace
from pathlib import Path

sys.path.insert(0, str(Path.cwd()))
from tests.unit.ctl.risk_support import ScenarioRiskWiring, MeasuredScenarioInputs, scenario_intent
from trader.admin.ctl.risk import CheckArguments, _check_request
from trader.risk.inputs import RiskCollector
from trader.risk.engine import PreviewPacket
from trader_domain.risk_inputs import TopSample
from decimal import Decimal

class Inputs(MeasuredScenarioInputs):
    def quote(self, key):
        original = super().quote(key)
        if original is None:
            return None
        return replace(original, top=TopSample(best_bid=Decimal('99.99'), best_ask=Decimal('100.01'),
                                               as_of_utc_ns=self.now()))

class Wiring(ScenarioRiskWiring):
    def inputs(self, runtime, hub, clock):
        self.runtime, self.hub = runtime, hub
        return Inputs(runtime, hub, clock)

def observe(frame, event, result):
    if frame.f_code is RiskCollector._collect.__code__ and event == 'return' and isinstance(result, PreviewPacket):
        print('PACKET', result.inputs.model_dump_json())
        print('POLICY', result.policy)
        print('DERIVED', result.derived)
        print('STAGE', result.stage_a)
sys.setprofile(observe)
path = Path('.cache/continuation-20261024/r12-check/intent-calibration.json')
path.write_text(scenario_intent().model_dump_json(), encoding='utf-8')
wiring = Wiring()
result = asyncio.run(wiring.check(_check_request(CheckArguments(intent_file=str(path), wait_s=1))))
sys.setprofile(None)
print('VERDICT', result.verdict.model_dump_json())
