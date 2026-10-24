"""Five causal reverse controls on a fresh cache-only native domain copy."""
from pathlib import Path
import ast
import difflib
import hashlib
import json
import os
import shutil
import subprocess
import sys

ROOT = Path('C:/Users/NSDAA/CRYPTO')
WT = ROOT / '.claude/worktrees/codex-p4-h3'
EV = ROOT / '.cache/continuation-20261024/h3-recovery'
BASE = EV / 'mutations/campaign-r2/baseline'
COPY = EV / 'mutations/campaign-r2/execution'
assert not BASE.exists() and not COPY.exists(), 'use a new campaign path rather than overwrite evidence'
shutil.copytree(WT / 'src/trader_domain', BASE / 'src/trader_domain', ignore=shutil.ignore_patterns('__pycache__', '*.pyc'))
shutil.copytree(BASE, COPY)
sha = lambda path: hashlib.sha256(path.read_bytes()).hexdigest()
manifest = {p.relative_to(BASE).as_posix(): sha(p) for p in BASE.rglob('*.py')}
production = {p.relative_to(WT).as_posix(): sha(p) for p in (WT / 'src').rglob('*.py')}
node = 'tests/unit/risk/test_hardening_gates.py::'
held = node + 'test_a_stale_or_future_spec_refuses[aged-held]'
proxy = node + 'test_an_unjudged_book_needs_its_own_fresh_measured_depth[proxy-held]'
session = node + 'test_a_scheduled_underlying_is_session_gated_whatever_its_family_says[EQUITY-True]'
brake = node + 'test_a_scheduled_underlying_keeps_the_session_risk_brake[after-transition-inside-EQUITY]'
env = os.environ.copy()
env['H3_DOMAIN_OVERLAY'] = str(COPY)

def run(job, selected, expect_fail=False):
    command = [sys.executable, '-I', str(EV / 'run_native.py'), job, *selected]
    completed = subprocess.run(command, cwd=ROOT, env=env, text=True, encoding='utf-8',
                                stdout=subprocess.PIPE, stderr=subprocess.STDOUT, timeout=220)
    receipt = json.loads((EV / job / 'receipt.json').read_text(encoding='utf-8'))
    (EV / job / 'driver.log').write_text(completed.stdout, encoding='utf-8')
    assert receipt['all_production_source_unchanged'] and receipt['all_owned_bytes_unchanged']
    if expect_fail:
        assert completed.returncode == 1 and receipt['counts'] == {'PASS': 0, 'FAIL': 1, 'ERROR': 0, 'SKIP': 0}
        failure = receipt['cases'][0]
        assert failure['nodeid'] == selected[0] and 'AssertionError' in failure['failure']
    else:
        assert completed.returncode == 0 and receipt['counts'] == {'PASS': len(selected), 'FAIL': 0, 'ERROR': 0, 'SKIP': 0}
    origins = json.loads((EV / job / 'module-origins.json').read_text(encoding='utf-8'))
    for name in ['trader_domain.risk_evaluate', 'trader_domain.risk_verify']:
        expected = COPY / 'src' / Path(*name.split('.')).with_suffix('.py')
        assert Path(origins[name]['path']) == expected and origins[name]['sha256'] == sha(expected)
    return receipt

run('mutations/campaign-r2/baseline-check', [held, proxy, session, brake])
mutations = [
    ('H3-held-spec-L0', 'risk_evaluate.py', '        self.held_instruments()\n', '', held),
    ('H3-held-spec-verifier', 'risk_verify.py',
     '            spec = _known(self.inputs.instrument(key))\n            _require(self._fresh(spec.as_of_utc_ns, self.gates.instrument_max_age_ns))\n', '', held),
    ('H3-held-depth-verifier', 'risk_verify.py',
     '                _require(\n                    market.liquidity.source.value != "LIQUIDITY_PROXY"\n                    or self.intent.book in {RiskBook.BACKTEST, RiskBook.SIMULATION}\n                )\n', '', proxy),
    ('H3-session-L0', 'risk_evaluate.py',
     '        if spec is None or not _scheduled(spec):\n',
     '        if spec is None or spec.family is not ContractFamily.TRADIFI_PERPETUAL:\n', session),
    ('H3-session-verifier', 'risk_verify.py',
     '        if spec.family is ContractFamily.TRADIFI_PERPETUAL or spec.underlying_type not in {\n            UnderlyingKind.COIN,\n            UnderlyingKind.INDEX,\n        }:\n',
     '        if spec.family is ContractFamily.TRADIFI_PERPETUAL:\n', session),
    ('H3-session-brake-L0', 'risk_evaluate.py',
     '                    family=(\n                        ContractFamily.TRADIFI_PERPETUAL\n                        if _scheduled(self.spec)\n                        else self.spec.family\n                    ),\n',
     '                    family=self.spec.family,\n', brake),
    ('H3-session-brake-verifier', 'risk_verify.py',
     '        scheduled = (\n            self.spec.family is ContractFamily.TRADIFI_PERPETUAL\n            or self.spec.underlying_type not in {UnderlyingKind.COIN, UnderlyingKind.INDEX}\n        )\n        if scheduled and market.sessions is not None:\n',
     '        if self.spec.family is ContractFamily.TRADIFI_PERPETUAL and market.sessions is not None:\n', brake),
]
results = []
for name, file, old, new, selected in mutations:
    path = COPY / 'src/trader_domain' / file
    original = path.read_bytes()
    text = original.decode('utf-8')
    assert text.count(old) == 1, name
    mutant = text.replace(old, new)
    ast.parse(mutant)
    dest = EV / 'mutations/campaign-r2' / name
    dest.mkdir()
    (dest / 'original.py').write_bytes(original)
    (dest / 'mutant.py').write_text(mutant, encoding='utf-8', newline='\n')
    (dest / 'mutant.patch').write_text(''.join(difflib.unified_diff(text.splitlines(keepends=True), mutant.splitlines(keepends=True), fromfile='original/' + file, tofile='mutant/' + file)), encoding='utf-8')
    try:
        path.write_text(mutant, encoding='utf-8', newline='\n')
        receipt = run('mutations/campaign-r2/' + name + '/run', [selected], expect_fail=True)
    finally:
        path.write_bytes(original)
        assert path.read_bytes() == original
    results.append({'name': name, 'file': file, 'nodeid': selected,
                    'original_sha256': hashlib.sha256(original).hexdigest(),
                    'mutant_sha256': sha(dest / 'mutant.py'), 'restored_sha256': sha(path),
                    'counts': receipt['counts'], 'failure_message': receipt['cases'][0]['message'],
                    'actual_failure': receipt['cases'][0]['failure'],
                    'source_restored_byte_exact': True})
run('mutations/campaign-r2/restored-check', [held, proxy, session, brake])
assert all(sha(COPY / rel) == digest for rel, digest in manifest.items())
assert production == {p.relative_to(WT).as_posix(): sha(p) for p in (WT / 'src').rglob('*.py')}
receipt = {'status': 'SEVEN_H3_NATIVE_CAUSAL_REVERSE_CONTROLS_KILLED_RESTORED',
           'scope': 'Saved H3 root-fix independence only, not H4 completion',
           'fresh_native_copy': str(COPY), 'immutable_baseline': str(BASE),
           'baseline_cases': 4, 'restored_cases': 4, 'mutants': results,
           'baseline_domain_sha256': manifest, 'execution_copy_fully_restored': True,
           'active_worktree_all_production_bytes_unchanged': True,
           'additional_distinct_test_credit': 0}
(EV / 'mutations/campaign-r2/result.json').write_text(json.dumps(receipt, indent=2) + '\n', encoding='utf-8')
print(json.dumps({'status': receipt['status'], 'mutants_killed': len(results),
                  'active_worktree_unchanged': True, 'restored': True}))
