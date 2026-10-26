import json, sys
sys.dont_write_bytecode = True
sys.path[:0] = ['/work/src', '/work']
result_code = 0
from pathlib import Path
from tempfile import TemporaryDirectory
from tests.unit.ctl.risk_support import ScenarioRiskWiring,run_risk_check,scenario_intent
from runpy import run_path as _diag_run_path
_diag_hook = _diag_run_path('/cold-risk-probe/observer.py')
_diag_plan = json.loads(open('/cold-risk-probe/plan.json',encoding='utf-8').read())
_diag_restore = _diag_hook['install']('/cold-risk-output', _diag_plan)
try:
    with TemporaryDirectory() as directory:
        path=Path(directory)/'intent.json'
        path.write_text(scenario_intent().model_dump_json(),encoding='utf-8')
        wiring=ScenarioRiskWiring()
        result_code,out,err=run_risk_check(wiring,['check','--intent',str(path),'--wait-s','10','--equity','10000'])
        assert result_code==0,(result_code,out,err,wiring.results)
        assert wiring.runtime is not None and wiring.hub is not None
        assert wiring.hub.live_tasks==0 and not wiring.hub.running
        assert len(wiring.results)==1 and wiring.results[0].verdict.dry_run
finally:
    _diag_restore()
print('CTL_RISK_CLOSURE=' + json.dumps([result_code, sorted(sys.modules)]))
