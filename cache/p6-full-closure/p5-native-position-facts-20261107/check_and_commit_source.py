from pathlib import Path
import ast
import hashlib
import json
import subprocess

ROOT = Path('C:/Users/NSDAA/CRYPTO')
WORK = ROOT/'.claude/worktrees/p5-native-position-facts'
Q = Path(__file__).resolve().parent
BASE = '8f8c14fcbd5e58a0844cb994b52a359176548235'
FILES = ['src/trader/adapters/binance/recon_reads.py', 'src/trader_domain/recon_model.py',
         'tests/unit/adapters/binance/test_recon_reads.py', 'tests/unit/recon/test_account_reader.py']

def git(*args):
    return subprocess.check_output(['git', *args], cwd=WORK, encoding='utf-8').rstrip('\r\n')

def nodes(tree):
    result = {}
    def walk(body, prefix=''):
        for node in body:
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
                key = prefix+node.name
                result[key] = ast.dump(node, include_attributes=False)
                if isinstance(node, ast.ClassDef):
                    walk(node.body, key+'.')
    walk(tree.body)
    return result

assert git('rev-parse', 'HEAD') == '0dd59786c0a20a9cedd6e0d6c22e0dbaaf89bc84'
changed = {line[3:] for line in git('status', '--porcelain').splitlines()}
assert changed == set(FILES), changed
proof = {'status':'SOURCE_PREFLIGHT_PASS_NATIVE_UNRUN', 'base':BASE, 'files':{}, 'old_tests_exact':{},
         'new_tests':{}, 'h5_anchors':[], 'phase_accepted':False}
allowed = {
    FILES[0]: {'BinanceReconReads', 'BinanceReconReads.__init__', 'BinanceReconReads._positions', 'BinanceReconReads.positions'},
    FILES[1]: {'_project_position'},
}
for name in FILES:
    old = ast.parse(git('show', BASE+':'+name), filename=name)
    data = (WORK/name).read_bytes()
    new = ast.parse(data.decode('utf-8'), filename=name)
    before, after = nodes(old), nodes(new)
    modified = [key for key, value in before.items() if after.get(key) != value]
    assert set(modified) <= allowed.get(name, set()), (name, modified)
    for call in ast.walk(new):
        if isinstance(call, ast.Call) and isinstance(call.func, ast.Attribute) and call.func.attr == 'parametrize':
            value = call.args[0] if call.args else next(k.value for k in call.keywords if k.arg == 'argnames')
            if isinstance(value, ast.Constant) and isinstance(value.value, str):
                assert 'request' not in [n.strip() for n in value.value.split(',')]
            elif isinstance(value, (ast.List, ast.Tuple)):
                assert all(not isinstance(n, ast.Constant) or n.value != 'request' for n in value.elts)
    proof['files'][name] = {'sha256':hashlib.sha256(data).hexdigest(), 'modified_old_named_nodes':modified,
                            'added_named_nodes':sorted(set(after)-set(before))}
    if name.startswith('tests/'):
        proof['old_tests_exact'][name] = len(before)
        proof['new_tests'][name] = sorted(key for key in set(after)-set(before) if key.startswith('test_'))

selectors = [FILES[2], FILES[3], 'tests/unit/recon/test_decisions.py']
rows = json.loads((WORK/'tests/hardening/h5/rows/recon.json').read_text(encoding='utf-8'))
assert isinstance(rows, list)
for row in rows:
    if row.get('module') != 'trader.adapters.binance.recon_reads':
        continue
    anchor = row['anchor']
    assert (WORK/FILES[0]).read_text(encoding='utf-8').count(anchor) == 1, row.get('id')
    proof['h5_anchors'].append({'id':row['id'], 'anchor_sha256':hashlib.sha256(anchor.encode()).hexdigest()})
    for killer in row['killing']:
        if killer not in selectors and killer.split('::')[0] not in selectors:
            selectors.append(killer)
assert len(proof['h5_anchors']) == 3
for selector in selectors:
    name, *parts = selector.split('::')
    tree = ast.parse((WORK/name).read_text(encoding='utf-8'), filename=name)
    body = tree.body
    for part in parts:
        matches = [node for node in body if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)) and node.name == part]
        assert len(matches) == 1, selector
        body = matches[0].body
proof['selectors'] = selectors
(Q/'SOURCE_PREFLIGHT.json').write_text(json.dumps(proof, indent=2)+'\n', encoding='utf-8')
(Q/'SELECTORS.txt').write_text('\n'.join(selectors)+'\n', encoding='utf-8')

status = ('SOURCE IMPLEMENTED, STATIC GREEN, NATIVE UNRUN. Root01a187fc / win-naji four-file source on codex/p5-native-position-facts retains original parsed Position facts under exact own positions VenueResult identity, consume-once before its original caller deadline; no extra read/TTL/account cache. Public pure same_read_position_config(ReadSet, VenuePosition) qualifies only UNKNOWN Binance USD_M from exactly one accepted complete same-read position and keyed SYMBOL_CONFIG with known margin/leverage. Both native consumer and original _project_position use this one algorithm; known fields and all other venues retain original strict behavior. '
          'Ruff/format/strict mypy4 GREEN; original adapter41 and account-reader4 named nodes remain AST exact. New causal DATA tests include overlap/foreign/equal/result rebinding/original deadline/bad clock/failure/filter/hedged rows and complete build_account_state config agreement/missing/conflict/foreign read. Three affected H5 literal anchors and actual killers preflight held. Evidence: .cache/p6-full-closure/p5-native-position-facts-20261107/SOURCE_PREFLIGHT.json; original pre-native static/style failures retained and corrected without changing old test bodies. Next: frozen original Linux B whole two changed tests plus original decision projection and affected H5 killers, P6 whole-component integrated review, ordinary same PR134 handback. No runtime or phase acceptance.')
p = WORK/'docs/HANDOFF.md'
old = p.read_text(encoding='utf-8')
lines = old.splitlines()
for prefix, text in [('- **P5 native Binance position facts CURRENT:', '- **P5 native Binance position facts CURRENT:** '+status),
                     ('| P5 native Binance position facts |', '| P5 native Binance position facts | Root01a187fc author / P6 reviewer / win-naji | '+status+' |')]:
    ids = [i for i, line in enumerate(lines) if line.startswith(prefix)]
    assert len(ids) == 1
    lines[ids[0]] = text
i = lines.index('## Summary for the user')
end = next(j for j in range(i+1, len(lines)) if lines[j].startswith('## '))
lines[i+1:end] = [line for line in lines[i+1:end] if not line.startswith('- ROOT ')]
lines.insert(i+2, '- ROOT إصلاح تفاصيل المراكز وربط إعداد الرمز من القراءة نفسها جاهز للفحص: الأنواع والتنسيق سليمة والاختبارات القديمة محفوظة؛ اختبار لينكس والمراجعة المستقلة هما الخطوة التالية.')
assert p.read_text(encoding='utf-8') == old
p.write_bytes(('\n'.join(lines)+'\n').encode('utf-8'))
for args in [['git','diff','--check'], ['git','add',*FILES,'docs/HANDOFF.md'],
             ['git','commit','-m','fix: retain exact Binance position facts and qualify same-read configuration'],
             ['git','push','origin','codex/p5-native-position-facts']]:
    subprocess.run(args, cwd=WORK, check=True)
head = git('rev-parse','HEAD')
assert git('ls-remote','origin','refs/heads/codex/p5-native-position-facts').split()[0] == head
assert not git('status','--porcelain')
(Q/'SOURCE_COMMIT.json').write_text(json.dumps({'head':head,'status':'PUSH_VERIFIED_NATIVE_UNRUN','source_proof_sha256':hashlib.sha256((Q/'SOURCE_PREFLIGHT.json').read_bytes()).hexdigest()},indent=2)+'\n',encoding='utf-8')
print(json.dumps({'head':head,'old_tests_exact':proof['old_tests_exact'],'new_tests':proof['new_tests'],'selectors':selectors}),flush=True)
