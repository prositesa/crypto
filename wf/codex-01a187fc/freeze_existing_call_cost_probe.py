from pathlib import Path
import ast
import hashlib
import json
import os
import subprocess
import sys

R = Path('C:/Users/NSDAA/CRYPTO')
F = R / '.claude/worktrees/p5-quality-copy-baseline'
Q = R / '.cache/p6-full-closure/native-execution-prerequisites-20261107/native-contract-price-v1/handler-invalidation-remedy-v1/quality-copy-v1'
N = Q / 'call-only-cost-probe-v1'
assert not N.exists()
N.mkdir()
env = dict(os.environ, GIT_OPTIONAL_LOCKS='0')
def git(*args):
    return subprocess.check_output(['git', '-c', 'core.fsmonitor=false', *args], cwd=F, env=env)
assert git('rev-parse', 'HEAD').decode().strip().startswith('02746d04d')
relative = 'tests/unit/service/test_native_paper_market_refresh.py'
path = F / relative
text = path.read_text(encoding='utf-8')
probe = '''def test_actual_positive_rtt_market_call_cost_diagnostic(
    initial_inputs: InitialInputs, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The same original scenario with existing inclusive call timing, never acceptance."""
    test_actual_positive_rtt_market_full_fills_once_and_retains_original_oms_debt(
        initial_inputs, monkeypatch, _observe_call_cost=True
    )
'''
assert text.count(probe) == 1
text = text.replace('\n\n' + probe, '', 1)
text = text.rstrip() + '\n\n\n' + probe
path.write_text(text, encoding='utf-8', newline='\n')
old = git('show', '67681bb8380c209ffbd70c0179a0f241ab149d23:' + relative).decode('utf-8')
new_signature = '    initial_inputs: InitialInputs,\n    monkeypatch: pytest.MonkeyPatch,\n    *,\n    _observe_call_cost: bool = False,\n'
old_signature = '    initial_inputs: InitialInputs, monkeypatch: pytest.MonkeyPatch\n'
new_call = 'initial_inputs, monkeypatch, observe_cost=_observe_call_cost, observe_pages=True'
old_call = 'initial_inputs, monkeypatch, observe_cost=False, observe_pages=True'
inverse = text.removesuffix('\n\n' + probe).replace(new_signature, old_signature, 1).replace(new_call, old_call, 1)
assert inverse == old
observer_path = 'tests/unit/service/test_native_paper_order_records.py'
assert (F / observer_path).read_bytes() == git('show', '67681bb8380c209ffbd70c0179a0f241ab149d23:' + observer_path)
commands = [[str(R / '.venv/Scripts/ruff.exe'), 'check', relative], [str(R / '.venv/Scripts/ruff.exe'), 'format', '--check', relative], [str(R / '.venv/Scripts/python.exe'), '-I', '-B', '-X', 'utf8', '-m', 'mypy', relative]]
for index, command in enumerate(commands, 1):
    run = subprocess.run(command, cwd=F, env=env, capture_output=True)
    (N / f'STATIC{index}.stdout.log').write_bytes(run.stdout)
    (N / f'STATIC{index}.stderr.log').write_bytes(run.stderr)
    assert run.returncode == 0, (index, run.stdout[-1200:], run.stderr[-1200:])
assert path.read_text(encoding='utf-8') == text
tree = ast.parse(text)
target = next(node for node in tree.body if isinstance(node, ast.FunctionDef) and node.name == 'test_actual_positive_rtt_market_full_fills_once_and_retains_original_oms_debt')
assert [arg.arg for arg in target.args.args] == ['initial_inputs', 'monkeypatch']
assert [arg.arg for arg in target.args.kwonlyargs] == ['_observe_call_cost']
assert ast.literal_eval(target.args.kw_defaults[0]) is False
guard = subprocess.run([sys.executable, '-I', '-B', '-X', 'utf8', str(R / '_wf/codex-01a187fc/page_source_pin_preflight.py'), str(F)], cwd=R, env=env, capture_output=True)
(N / 'PAGE7.stdout.log').write_bytes(guard.stdout)
(N / 'PAGE7.stderr.log').write_bytes(guard.stderr)
assert guard.returncode == 0
proof = {'status': 'SOURCE_ONLY_NEW_FAILURE_SPECIFIC_DIAGNOSTIC_UNRUN', 'base': '67681bb8380c209ffbd70c0179a0f241ab149d23', 'source_test': relative, 'whole_test_inverse_after_only_new_wrapper_and2observation_nodes': True, 'original_default_functional_observer_false': True, 'required_fixture_args_unchanged': ['initial_inputs', 'monkeypatch'], 'existing_observer_module_raw_exact676': True, 'existing_cost_protocol': '3fixed Code objects PY_START|PY_RETURN=5, global0, noLINE; existing record_cost uses timestamp/Code only', 'cost_mode': 'INCLUSIVE_PREFIX_OVERHEAD_UNQUALIFIED; never sum nested totals or claim exclusive/causal/runtime acceptance', 'all_product_and_financial_assertions_clocks_61peers_frames_thresholds_unchanged': True, 'frozen_PAGE7preflight': 'PASS', 'static3': 'GREEN', 'new_selector': 'tests/unit/service/test_native_paper_market_refresh.py::test_actual_positive_rtt_market_call_cost_diagnostic', 'tests_unrun': True}
(N / 'SOURCE_PROOF.json').write_text(json.dumps(proof, indent=2) + '\n', encoding='utf-8')
hf = F / 'docs/HANDOFF.md'
raw = hf.read_bytes()
lines = raw.decode('utf-8').replace('\r\n', '\n').splitlines(keepends=True)
hits = [i for i, line in enumerate(lines) if line.startswith('ANSWER ') and 'Source-read measured existing _OriginalHttpObservation alreadyprovides3Codecall-only' in line]
assert len(hits) == 1
lines[hits[0]] = 'ANSWER 2026-11-10 14:55 UTC TO ROOT: Existingcall-onlyCOSTprobe SOURCEFROZEN/STATIC3GREEN/PAGE7PASS, newselector test_native_paper_market_refresh.py::test_actual_positive_rtt_market_call_cost_diagnostic ALLUNRUN. EXACToldtestfile inverse afternewwrapper+2observationnodes; defaultFalse/originalfinancialscenario+assertions/clock/deadlines/61peers/frame/dataheld, existingobservermodule byteexact676, no newcounter/framework. Reuses actual3Code flags5/global0/noLINE/timestamp+Codecostbranch, reports INCLUSIVE_PREFIX_OVERHEAD_UNQUALIFIED/all14masks/COSTenabledTrue; never addnestedtotals or inferexclusivecause/performanceacceptance. Sourceproof call-only-cost-probe-v1/SOURCE_PROOF.json. RootcurrentdefaultPG→ONLYnewfailure-specificnativeprobe next; original676PAPER1F1E/e477 retained, quality22nativePASS/product4unchanged. UIDrealHTTPcleanup baseline3cases frozen separately/UNRUN; E11S9exclusive/ReconKITreviewseparate. Full5/6OPEN/noClaudepoll/useract.\n'
assert hf.read_bytes() == raw
hf.write_text(''.join(lines), encoding='utf-8', newline='\n')
for args in [['diff', '--check'], ['add', '--', relative, 'docs/HANDOFF.md'], ['commit', '-m', 'Measure existing paper path with explicit call-only cost diagnostics'], ['push', 'origin', 'codex/p5-quality-copy-baseline']]:
    subprocess.run(['git', '-c', 'core.fsmonitor=false', *args], cwd=F, env=env, check=True)
head = git('rev-parse', 'HEAD').decode().strip()
tree_id = git('rev-parse', 'HEAD^{tree}').decode().strip()
assert not git('status', '--porcelain', '--', '.', ':(exclude)deploy/router/bootstrap.toml')
(N / 'SOURCE_COMMITTED.json').write_text(json.dumps({'head': head, 'tree': tree_id, 'proof': proof, 'static3': 'GREEN'}, indent=2) + '\n', encoding='utf-8')
print('CALL_ONLY_PROBE_SOURCE_FROZEN', head, tree_id)
