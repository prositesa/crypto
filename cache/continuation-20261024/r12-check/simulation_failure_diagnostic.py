"""Read-only diagnostics for the one failed SIMULATION native command case."""
import asyncio
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path.cwd()))
from tests.unit.ctl.risk_support import ScenarioRiskWiring, scenario_intent
from trader.admin.ctl.risk import CheckArguments, _check_request
from trader.admin.ctl.risk_wiring import R12CheckWiring
from trader_domain.risk_intent import RiskBook


def profile(frame, event, argument):
    filename = frame.f_code.co_filename.replace("\\", "/")
    name = frame.f_code.co_name
    if event == "return" and filename.endswith("/trader/risk/market_source.py") and name == "_publish":
        delta = frame.f_locals.get("delta")
        if delta is not None and delta.completion.invocation.family.name == "RISK_LISTING":
            own = frame.f_locals["self"]
            expected = frame.f_locals["expected_root"]
            print("RISK_PUBLICATION", argument, "expected_current", own._repository._capture_root() is expected, flush=True)
    if event == "return" and filename.endswith("/trader/risk/inputs.py") and name == "instrument":
        print("OWNED_INSTRUMENT", frame.f_locals.get("key"), "NONE" if argument is None else argument.as_of_utc_ns, flush=True)
    if event == "return" and filename.endswith("/trader_domain/risk_evaluate.py") and name == "__init__":
        own = frame.f_locals.get("self")
        if type(own).__name__ == "_GateRun":
            raw = own.inputs
            print("RAW", "now", raw.now_utc_ns, "spec", own.spec, "market", own.market, flush=True)
            print("MAPPINGS", raw.coin_mappings, flush=True)


class Traced(R12CheckWiring):
    async def _preview(self, request, settings, runtime, pool, source, inputs):
        capture = runtime.clock_bundle.repository.market_source().capture()
        print("BEFORE_PREVIEW", request.intent.book, "capture", capture is not None, flush=True)
        print("RETAINED_RISK_LISTING", runtime.clock_bundle.repository.market_source().capture_risk_listing(request.intent.venue), flush=True)
        return await super()._preview(request, settings, runtime, pool, source, inputs)


path = Path(".cache/continuation-20261024/r12-check/diagnostic-simulation.json")
path.write_text(scenario_intent().model_dump_json(), encoding="utf-8")
wiring = ScenarioRiskWiring()
sys.setprofile(profile)
try:
    result = asyncio.run(Traced(wiring.resources, wiring.inputs).check(_check_request(CheckArguments(intent_file=str(path), mode=RiskBook.SIMULATION, wait_s=10))))
finally:
    sys.setprofile(None)
print("RESULT", result.verdict.model_dump_json(), flush=True)
print("HTTP", [(request.path, request.query) for request in wiring.http.requests], flush=True)
