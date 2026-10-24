"""Static artifact review only; never imports or executes candidate modules."""
from pathlib import Path
import ast
import datetime
import hashlib
import json
import sys
import tomllib

BASE = Path('C:/Users/NSDAA/CRYPTO')
WORK = BASE / '.claude/worktrees/codex-phase4-integration'
OLD = BASE / '.cache/si-impl/SI1/candidate/tree'
OUT = BASE / '.cache/continuation-20261024/phase4-guard-dependency/source-review'


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def save(name, data):
    path = OUT / name
    assert not path.exists(), name
    path.write_text(json.dumps(data, indent=2, sort_keys=True) + '\n', encoding='utf-8', newline='\n')
    return sha(path)


def declared(tree):
    result = set()
    for node in tree.body:
        if isinstance(node, (ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef)):
            result.add(node.name)
        elif isinstance(node, ast.ImportFrom):
            result.update(item.asname or item.name for item in node.names)
        elif isinstance(node, ast.Import):
            result.update(item.asname or item.name.split('.')[0] for item in node.names)
        elif isinstance(node, ast.AnnAssign) and isinstance(node.target, ast.Name):
            result.add(node.target.id)
        elif isinstance(node, ast.Assign):
            result.update(item.id for item in node.targets if isinstance(item, ast.Name))
    return result


files = sorted((WORK / 'src/trader_safebox/guard').glob('*.py'))
assert len(files) == 9
assert all(path.read_bytes() == (OLD / path.relative_to(WORK)).read_bytes() for path in files)
pins = {path.relative_to(WORK).as_posix(): sha(path) for path in files}
imports, missing, forbidden, constructors = [], [], [], []
external = set()
wire = ast.parse((WORK / 'src/trader_safebox/wire.py').read_bytes())
records = {node.name: {item.target.id for item in node.body if isinstance(item, ast.AnnAssign) and isinstance(item.target, ast.Name)} for node in wire.body if isinstance(node, ast.ClassDef)}
for path in files:
    for node in ast.walk(ast.parse(path.read_bytes())):
        if isinstance(node, ast.Import):
            external.update(item.name.split('.')[0] for item in node.names)
        elif isinstance(node, ast.ImportFrom):
            module = node.module or ''
            imports.append({'path': path.relative_to(WORK).as_posix(), 'line': node.lineno, 'module': module, 'names': [item.name for item in node.names]})
            if module.startswith('trader_safebox.'):
                source = WORK / 'src' / Path(*module.split('.'))
                source = source.with_suffix('.py') if source.with_suffix('.py').exists() else source / '__init__.py'
                names = declared(ast.parse(source.read_bytes()))
                missing.extend(module + '.' + item.name for item in node.names if item.name not in names)
            else:
                external.add(module.split('.')[0])
        elif isinstance(node, ast.Call):
            function = ast.unparse(node.func)
            if function in {'open', 'eval', 'exec', 'compile', '__import__', 'input', 'print'} or function.startswith(('time.', 'datetime.', 'subprocess.', 'socket.', 'os.')):
                forbidden.append((str(path), node.lineno, function))
            if isinstance(node.func, ast.Name) and node.func.id in records and node.keywords:
                unknown = {item.arg for item in node.keywords if item.arg is not None} - records[node.func.id]
                constructors.append({'class': node.func.id, 'path': path.relative_to(WORK).as_posix(), 'line': node.lineno, 'unknown': sorted(unknown)})
assert not missing and not forbidden
assert external <= sys.stdlib_module_names
assert all(not row['unknown'] for row in constructors)
frozen = 'tests/safebox/frozen/test_guard_properties.py'
assert sha(WORK / frozen) == '75f67054557647ea64bc02f8f0538d6db7838066b0072f8fdb958bf74ba50dd9'
ordinary = 'tests/safebox/test_guard_rules.py'
original_nodes = {node.name: ast.dump(node, include_attributes=False) for node in ast.parse((OLD / ordinary).read_bytes()).body if isinstance(node, (ast.FunctionDef, ast.ClassDef))}
current_nodes = {node.name: ast.dump(node, include_attributes=False) for node in ast.parse((WORK / ordinary).read_bytes()).body if isinstance(node, (ast.FunctionDef, ast.ClassDef))}
assert len(original_nodes) == 121 and all(current_nodes.get(name) == body for name, body in original_nodes.items())
new_nodes = sorted(set(current_nodes) - set(original_nodes))
assert 'test_the_shipped_kraken_fee_cap_fits_the_independent_guard_ceiling' in new_nodes
manifest = tomllib.loads((WORK / 'src/trader_safebox/data/MANIFEST.toml').read_text())
original_manifest = tomllib.loads((BASE / 'src/trader_safebox/data/MANIFEST.toml').read_text())
rows = {row['path']: row for row in manifest['file']}
assert all(rows[row['path']] == row for row in original_manifest['file'])
assert manifest['lock'] == original_manifest['lock']
mismatch = [row['path'] for row in manifest['file'] if (WORK / row['path']).is_file() and sha(WORK / row['path']) != row['sha256']]
proposals = {}
for label in ('amend', 'kraken-tier', 'precision', 'leverage-precision', 'pool-pnl-precision', 'trim-precision', 'protection-price-precision'):
    path = OUT / (label + '-proposal') / 'review.json'
    proposals[label] = {'path': path.relative_to(BASE).as_posix(), 'sha256': sha(path), 'cases': json.loads(path.read_bytes())['native_cases_proposed']}
assert sum(row['cases'] for row in proposals.values()) == 32
log = BASE / '.cache/si-impl/SI1/candidate/evidence/runs/linux-broad-B-1072c980.log'
assert sha(log) == '799e087f5a7743b43b5e3f093f9ccf1ae17bb908f104f9e197ca4fe6328bd921'
lines = log.read_text(encoding='utf-8').splitlines()
native = json.loads(next(line.removeprefix('LINUX-GATE-RESULT ') for line in lines if line.startswith('LINUX-GATE-RESULT ')))
report = native['steps']['pytest-B']['report']
assert report['outcomes'] == {'failed': 1, 'passed': 1110}
assert len(report['failures']) == 1
failure = report['failures'][0]
assert failure['fingerprint'] == '035b2369db979e3797d6801c5aa5b580e364a3614a25e266a84d92d2eb1e8e47'
assert all(name in '\n'.join(failure['lines']) for name in ('pywintypes', 'win32cred', 'win32crypt'))
pin_sha = save('original-current-pins.json', {'nine_original_exact': pins, 'wire': sha(WORK / 'src/trader_safebox/wire.py'), 'codes': sha(WORK / 'src/trader_safebox/codes.py'), 'ordinary_test': sha(WORK / ordinary), 'frozen': sha(WORK / frozen), 'manifest': sha(WORK / 'src/trader_safebox/data/MANIFEST.toml'), 'kraken_data': sha(WORK / 'src/trader_safebox/data/allowlist/kraken.json'), 'imports': imports, 'external_roots': sorted(external), 'wire_keyword_constructors': constructors, 'original_test_class_AST_count': len(original_nodes), 'preserved_count': len(original_nodes), 'new_nodes': new_nodes, 'manifest_mismatch_at_read': mismatch})
result = {
    'schema': 'si1-independent-source-abi-oracle-review-v1',
    'status': 'BOUNDED_SOURCE_REVIEW_COMPLETE_REPAIRS_REQUIRED_NATIVE_PENDING',
    'utc': datetime.datetime.now(datetime.timezone.utc).isoformat(),
    'worktree': str(WORK), 'reviewer': 'mv14c_review', 'pins_sha256': pin_sha,
    'source_basis': 'All nine original SI1 modules byte-exact at read. All direct package imports resolve by AST in current ABI and inspected wire constructor keyword fields exist. No runtime/import claim.',
    'purity': 'Stdlib plus own guard/wire/codes closure; no direct time, filesystem, network, subprocess or eval call found in nine modules.',
    'review_scope': 'All9 modules: money/FX; accounting W/funding/tier/leverage/equity/A/K/headrooms/fast/gap/B3; cover/effect/X/B4; NAV/flows; corrected freshness/GV0; ladder reset floor/pace/deferred/scopes; latches; rules classification/current-cited snapshots/entry/settings/band/weight checks. Frozen Fraction oracles and direct fixtures reviewed. Bounded source review is not proof of all possible inputs.',
    'proposals': proposals,
    'findings': [
        {'id': 'AMEND_EFFECT_AND_ROUTE', 'priority': 1, 'source': 'rules._amend_effect/_g4_shape/check', 'fact': 'Conditional entry AMEND can take no-envelope reducing lane. Classifier-only repair still misroutes to protection loosening.'},
        {'id': 'KRAKEN_APPLICABLE_IM', 'priority': 1, 'source': 'rules._kraken_venue_max', 'fact': 'Always tier0 IM; entry tier2 can have venue_max20 while candidateL30 passes buffer bound37. Missing applicableIM must refuse; flatsetting tier0 remains.'},
        {'id': 'COIN_LOW', 'priority': 2, 'source': 'accounting.coin_pool_low', 'fact': 'up34 of accepted35/40digit stop may exceed index and zero a positive K reserve.'},
        {'id': 'SHORT_W', 'priority': 1, 'source': 'rules._w_position/_w_order', 'fact': 'down34 declared shortstop understates W across exact risk boundary .005*.64.'},
        {'id': 'LEVERAGE_TIER_PRECISION', 'priority': 1, 'source': 'rules._g7_line', 'fact': 'down34 qty/entry before tier probe can select lower maintenance tier; candidateL20 versus requiredLmax10.'},
        {'id': 'POOL_U_DIRECTION', 'priority': 2, 'source': 'rules._pool_terms', 'fact': 'down negativeU reduces A. Consistent one-position truefall .1026+1e-35 exceeds old .1026. No unsafe approval inferred solely from this.'},
        {'id': 'TRIM_RETURN_ACTION', 'priority': 1, 'source': 'accounting.b3_trim', 'fact': 'Returned down(chosen) can be off-step and leave actual funding+trimcost above budget although fitsTrue was computed at exact larger cut.'},
        {'id': 'B4_RETURN_PRICE', 'priority': 2, 'source': 'cover.b4_stop', 'fact': 'down selected exact tickprice can return off-tick and below required long buffer.'},
        {'id': 'SHORT_WHOLE_PRICE', 'priority': 2, 'source': 'cover.s_star/whole_cover_price', 'fact': 'down actual shorttrigger falsely loses wholecover. Conservative false rejection; no unsafe approval alleged for this symptom.'},
    ],
    'other_findings': 'No additional concrete bug found in reviewed NAV flow/E-basis, reset-floor/pace/scope, latch fresh-versus-estimated, GV0 no-snapshot R0, side-specific funding or explicit inverse X conservative both-fee golden. Monetary up/down precision34 policy itself remains required.',
    'oracle_review': 'Independent Fraction W/phi/X/liquidation/subset formulas do not call producer formulas. Existing GP1/3 budgets, GP4/9 pending checks, GP5 multiMMR, GP7 admitted entries/fills/reducing cover, GP8 subset+coin+Kraken, GP10 funding, GP11 resets/GV0/scope are meaningful but small inputs miss these new40digit/conditionalAMEND/applicableIM cases. Saved421 is historical focused evidence only, not current native acceptance.',
    'frozen_and_config': {'frozen_sha256': sha(WORK / frozen), 'byte_exact': True, 'original121_test_class_AST_preserved': True, 'config_control': 'Additive ordinary test reads actual shippedTOML as inert data and exactFraction, binds KR1cap10<=realSI2guardF_V*10000=10; no trader import/new frozen node edit.'},
    'manifest': {'old20_rows_4locks_preserved': True, 'current_mismatches': mismatch, 'qualification': 'Root is still appending ordinary regressions and refreshes row before native freeze; stale intermediate test row is not accepted.', 'real_SI2_Kraken': 'e5b588ce063db64ee41f7f237e53f7e22cfe799cd5100d3982eb597830eda511; never stub.'},
    'old_broad_RED': {'path': str(log), 'sha256': sha(log), 'outcomes': report['outcomes'], 'failure': failure, 'cause': 'Pre-existing Windows vault providers pywintypes/win32cred/win32crypt unavailable as installed distributions on Linux (IMP3). No additional SI1-specific finding in raw log. Preserve RED; no vault edits/waivers/whole-gate or ARM credit.'},
    'remaining': ['Root ONE original-source32-case native RED then independently reviewed combinedminimalrepair and affected GREEN; no old campaign replay.', 'Named FakeGuard/invariants AMD8 dependency is separately being prepared by kr4; no implicit mapping from properties alone.', 'Public3 real production facts/actual no-key commands and measured request weight remain open.', 'SI2 schemas/normalization, SI5 hash store/IO/rates/clock and human approvals, SI6 own views/freshness/backstops, SI7 storage remain explicit later tasks, not completed by this pure adoption. FV readiness/product-switch/broader-product seams explicitly later.', 'Original two independent SI1 reviewers stopped NO RESULT; author-only historical72/72 Windows exits are not current strict H4/native acceptance.'],
    'activity': {'project_imports': 0, 'tests': 0, 'mutants': 0, 'Docker': 0, 'tracked_source_docs_Git_mutations': 0, 'acceptance_credit': 0},
    'accepted': False,
}
result_sha = save('result.json', result)
print(json.dumps({'status': result['status'], 'result_sha256': result_sha, 'pins_sha256': pin_sha, 'original_nodes': len(original_nodes), 'proposed_native_cases': 32}))
