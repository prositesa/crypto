from pathlib import Path
import hashlib
import json
import os
import subprocess
import sys

R = Path('C:/Users/NSDAA/CRYPTO')
F = R / '.claude/worktrees/p5-quality-copy-baseline'
Q = R / '.cache/p6-full-closure/native-execution-prerequisites-20261107/native-contract-price-v1/handler-invalidation-remedy-v1/quality-copy-v1'
P = Q / 'call-only-cost-probe-v1'
N = P / 'r3'
assert not N.exists()
N.mkdir()
env = dict(os.environ, GIT_OPTIONAL_LOCKS='0')
def git(*args):
    return subprocess.check_output(['git', '-c', 'core.fsmonitor=false', *args], cwd=F, env=env)
assert git('rev-parse', 'HEAD').decode().strip().startswith('02746d04d')
relative = 'tests/unit/service/test_native_paper_market_refresh.py'
path = F / relative
(P / 'r2/R2_TEST_SOURCE.py').write_bytes(path.read_bytes())
old = git('show', '67681bb8380c209ffbd70c0179a0f241ab149d23:' + relative).decode('utf-8')
flag = '\n_CALL_ONLY_COST_PROBE = False\n'
anchor = '__all__ = ["initial_inputs"]\n'
assert old.count(anchor) == 1
old_call = 'initial_inputs, monkeypatch, observe_cost=False, observe_pages=True'
new_call = 'initial_inputs, monkeypatch, observe_cost=_CALL_ONLY_COST_PROBE, observe_pages=True'
assert old.count(old_call) == 1
probe = '''def test_actual_positive_rtt_market_call_cost_diagnostic(
    initial_inputs: InitialInputs, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The original scenario with explicit inclusive call timing, never acceptance."""
    try:
        with monkeypatch.context() as mode:
            mode.setitem(globals(), "_CALL_ONLY_COST_PROBE", value=True)
            test_actual_positive_rtt_market_full_fills_once_and_retains_original_oms_debt(
                initial_inputs, monkeypatch
            )
    finally:
        assert _CALL_ONLY_COST_PROBE is False
'''
text = old.replace(anchor, anchor + flag, 1).replace(old_call, new_call, 1).rstrip() + '\n\n\n' + probe
inverse = text.removesuffix('\n\n' + probe).replace(flag, '', 1).replace(new_call, old_call, 1)
assert inverse == old
path.write_text(text, encoding='utf-8', newline='\n')
observer_path = 'tests/unit/service/test_native_paper_order_records.py'
assert (F / observer_path).read_bytes() == git('show', '67681bb8380c209ffbd70c0179a0f241ab149d23:' + observer_path)
commands = [[str(R / '.venv/Scripts/ruff.exe'), 'check', relative], [str(R / '.venv/Scripts/ruff.exe'), 'format', '--check', relative], [str(R / '.venv/Scripts/python.exe'), '-I', '-B', '-X', 'utf8', '-m', 'mypy', relative]]
for index, command in enumerate(commands, 1):
    run = subprocess.run(command, cwd=F, env=env, capture_output=True)
    (N / f'STATIC{index}.stdout.log').write_bytes(run.stdout)
    (N / f'STATIC{index}.stderr.log').write_bytes(run.stderr)
    assert run.returncode == 0, (index, run.stdout[-1200:], run.stderr[-1200:])
assert path.read_text(encoding='utf-8') == text
guard = subprocess.run([sys.executable, '-I', '-B', '-X', 'utf8', str(R / '_wf/codex-01a187fc/page_source_pin_preflight.py'), str(F)], cwd=R, env=env, capture_output=True)
(N / 'PAGE7.stdout.log').write_bytes(guard.stdout)
(N / 'PAGE7.stderr.log').write_bytes(guard.stderr)
assert guard.returncode == 0
proof = {'status': 'SOURCE_ONLY_NEW_FAILURE_SPECIFIC_DIAGNOSTIC_UNRUN', 'base': '67681bb8380c209ffbd70c0179a0f241ab149d23', 'source_test': relative, 'whole_test_inverse_after_new_wrapper_and_test_DATA_flag_and1observation_node': True, 'original_test_signature_literal_unchanged': True, 'original_default_observer_false_restored_even_on_failure': True, 'existing_observer_module_raw_exact676': True, 'existing_cost_protocol': '3fixed Code objects PY_START|PY_RETURN=5, global0, noLINE; original record_cost timestamp/Code only', 'cost_mode': 'INCLUSIVE_PREFIX_OVERHEAD_UNQUALIFIED; never sum nested totals or claim exclusive/causal/performance/runtime acceptance', 'all_product_financial_assertions_clocks_61peers_frames_thresholds_unchanged': True, 'frozen_PAGE7preflight': 'PASS', 'static3': 'GREEN', 'new_selector': 'tests/unit/service/test_native_paper_market_refresh.py::test_actual_positive_rtt_market_call_cost_diagnostic', 'tests_unrun': True, 'R1_preserved': 'Optional pytest measurement parameter rejected by configured PT015/PT028 before any gate/test; original source+STATIC1 failure under parent. R2 uses only scoped test DATA bool and original signature, no waiver.'}
(N / 'SOURCE_PROOF.json').write_text(json.dumps(proof, indent=2) + '\n', encoding='utf-8')
hf = F / 'docs/HANDOFF.md'
raw = hf.read_bytes()
lines = raw.decode('utf-8').replace('\r\n', '\n').splitlines(keepends=True)
hits = [i for i, line in enumerate(lines) if line.startswith('ANSWER ') and 'Source-read measured existing _OriginalHttpObservation alreadyprovides3Codecall-only' in line]
assert len(hits) == 1
suffix = lines[hits[0]][lines[hits[0]].index('IndependentUIDclaims'):]
lines[hits[0]] = 'ANSWER 2026-11-10 14:58 UTC TO ROOT: Existingcall-onlyCOSTprobe R2 SOURCEFROZEN/STATIC3GREEN/PAGE7PASS, newselector test_native_paper_market_refresh.py::test_actual_positive_rtt_market_call_cost_diagnostic UNRUN. EXACToldtestfile inverse afternewwrapper+testonlyDATAFalse flag+ONEobservationnode; originaltestsignature/defaultscenario/financialassertions/clock/deadlines/61peers/frames/dataheld, existingobservermodule byteexact676/no newcounter. ScopedDATAflag restored in finally evenonfailure; reusesactual3Codeflags5/global0/noLINE/timestamp+Codecostbranch, reports INCLUSIVE_PREFIX_OVERHEAD_UNQUALIFIED/all14masks/COSTenabledTrue, no exclusive/causal/performancegrant. R1optionalpytestparam rejected byconfiguredPT015/PT028 BEFOREgate/test; originalsource+STATIC1failure retained, R2preservesexactoriginalsignature/no lintwaiver; rule+ledger samecommit. Sourceproof call-only-cost-probe-v1/r2/SOURCE_PROOF.json. RootcurrentdefaultPG→ONLYnewdiagnosticnativecase next, original6761F1E/e477 andnative22pass retained/product4unchanged. ' + suffix
assert hf.read_bytes() == raw
hf.write_text(''.join(lines), encoding='utf-8', newline='\n')
for filename, addition in [('AGENTS.md', '\n- A diagnostic must not add default/underscore parameters to a pytest test function: configured PT015/PT028 reject them. Keep the original test signature, reuse existing observation controls through scoped test-only DATA restored in finally, and preserve actual masks/overhead classification. Never waive the lint to run it.\n'), ('docs/spec/mistakes-ledger.md', '\n### 2026-11-10 Root: optional pytest diagnostic parameter rejected before tests\n\nThe first call-cost probe added a default underscore keyword to an existing pytest function. Configured fixture/default-parameter rules PT015/PT028 refused it before any gate or test. Preserved R1 source and STATIC1 failure in call-only-cost-probe-v1. R2 restores the exact original signature and uses only a scoped test DATA observation flag restored in finally; the original observer, financial scenario, limits and Source are unchanged. Ruff remains the automated guard, no suppression or fake fixture.\n')]:
    target = F / filename
    addition = addition.replace('R2 restores', 'R2 positional boolean was also refused by FBT003 before any gate; R3 uses the actual MonkeyPatch.setitem value keyword and restores')
    previous = target.read_text(encoding='utf-8')
    assert addition not in previous
    target.write_text(previous.rstrip() + '\n' + addition, encoding='utf-8', newline='\n')
for args in [['diff', '--check'], ['add', '--', relative, 'docs/HANDOFF.md', 'AGENTS.md', 'docs/spec/mistakes-ledger.md'], ['commit', '-m', 'Measure original paper path with scoped existing call-cost observation'], ['push', 'origin', 'codex/p5-quality-copy-baseline']]:
    subprocess.run(['git', '-c', 'core.fsmonitor=false', *args], cwd=F, env=env, check=True)
head, tree = git('rev-parse', 'HEAD').decode().strip(), git('rev-parse', 'HEAD^{tree}').decode().strip()
assert not git('status', '--porcelain', '--', '.', ':(exclude)deploy/router/bootstrap.toml')
(N / 'SOURCE_COMMITTED.json').write_text(json.dumps({'head': head, 'tree': tree, 'proof': proof, 'static3': 'GREEN'}, indent=2) + '\n', encoding='utf-8')
print('CALL_ONLY_PROBE_R2_SOURCE_FROZEN', head, tree)
