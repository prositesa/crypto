"""DIAGNOSTIC ONLY (never merged): which exception the cold `ctl risk check` raises inside the
paper_clock_binding / store.runtime bridge code. Fresh child, bounded; trace observes only
'exception' events in those two files, no values beyond type/message, no product change."""

import os
import sys

import pytest

from tests.conftest import PROJECT_ROOT
from tests.support.journal_wait import FUNCTIONAL_JOURNAL_WAIT_MS
from tests.unit.scaffold.test_hypothesis import run_bounded

_CHILD = r"""
import json, sys, threading
from pathlib import Path
sys.path[:0] = [sys.argv[1], str(Path(sys.argv[1]) / 'src')]
from tempfile import TemporaryDirectory
from tests.unit.ctl.risk_support import ScenarioRiskWiring, run_risk_check, scenario_intent
from trader.admin.ctl import paper_clock_binding
from trader.store import runtime as store_runtime
watch = {paper_clock_binding._complete_paper_service_bridge.__code__.co_filename,
         store_runtime._make_paper_service_provider_completions.__code__.co_filename}
events = []
def local(frame, event, arg):
    if event == 'exception' and len(events) < 24:
        chain, f = [], frame
        while f is not None and len(chain) < 10:
            chain.append(f.f_code.co_qualname)
            f = f.f_back
        events.append({'type': arg[0].__name__, 'message': str(arg[1])[:160], 'chain': chain})
    return local
def tracer(frame, event, arg):
    return local if event == 'call' and frame.f_code.co_filename in watch else None
report = {'service_loaded_before': 'trader.sys.service.paper_service' in sys.modules,
          'bridge_capsule_before': '_PAPER_SERVICE_BRIDGE_ORIGINALS' in vars(paper_clock_binding)}
with TemporaryDirectory() as directory:
    path = Path(directory) / 'intent.json'
    path.write_text(scenario_intent().model_dump_json(), encoding='utf-8')
    wiring = ScenarioRiskWiring()
    threading.settrace_all_threads(tracer)
    try:
        code, out, err = run_risk_check(wiring, ['check', '--intent', str(path), '--wait-s', '10',
                                                 '--equity', '10000'])
    finally:
        threading.settrace_all_threads(None)
report.update({'code': code, 'out_head': out.splitlines()[:5], 'events': events,
               'service_loaded_after': 'trader.sys.service.paper_service' in sys.modules})
print('DIAG-CTLB=' + json.dumps(report))
"""


def test_diag_ctl_bridge_cause() -> None:
    result = run_bounded(
        [sys.executable, "-I", "-X", "utf8", "-c", _CHILD, str(PROJECT_ROOT)],
        cwd=PROJECT_ROOT,
        env=dict(os.environ),
        timeout_s=FUNCTIONAL_JOURNAL_WAIT_MS / 1000,
    )
    lines = [line for line in result.stdout.splitlines() if line.startswith("DIAG-CTLB=")]
    pytest.fail(f"DIAG rc={result.returncode}\n" + "\n".join(lines) + "\nSTDERR-TAIL\n"
                + "\n".join(result.stderr.splitlines()[-30:]))
