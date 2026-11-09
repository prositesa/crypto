from pathlib import Path
import ast
import copy
import hashlib
import json
import subprocess

R = Path('C:/Users/NSDAA/CRYPTO')
W = R / '.claude/worktrees/p5-native-paper-system-settings'
Q = Path(__file__).parent
BASE = '72bdadaedab8a331df7da4aa600c62d01f8e995a'
REL = 'tests/unit/service/test_native_paper_order_records.py'
NEW = {'_declared_universe_payloads', '_expanded_universe_frames',
       '_declared_universe_rest_rows', '_declared_universe_bulk_route',
       '_check_declared_universe_wire'}
IMPORTS = {('decimal', 'Decimal'), ('tests.unit.binance_market.support', 'load_mark_arrays'),
           ('trader.adapters.binance.parse_stream', 'BinanceStreamDecoder'),
           ('trader_domain.market_ports', 'BookTopEvent'), ('trader_domain.market_ports', 'MarkPriceEvents')}


def git(*args):
    return subprocess.run(['git', *args], cwd=W, check=True, capture_output=True).stdout


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


def dump(node):
    return ast.dump(node, include_attributes=False)


assert git('rev-parse', 'HEAD').decode().strip() == BASE
assert git('diff', '--name-only').decode().splitlines() == [REL]
original = git('show', f'{BASE}:{REL}').decode('utf-8')
current = (W / REL).read_text(encoding='utf-8')
before, after = ast.parse(original), ast.parse(current)
old_helper = next(n for n in before.body if isinstance(n, ast.FunctionDef) and n.name == '_declared_native_streams')
new_helper = next(n for n in after.body if isinstance(n, ast.FunctionDef) and n.name == '_declared_native_streams')
for name in ('depth', 'frame'):
    old = next(n for n in old_helper.body if isinstance(n, ast.FunctionDef) and n.name == name)
    new = next(n for n in new_helper.body if isinstance(n, ast.FunctionDef) and n.name == name)
    assert dump(old) == dump(new), name
    assert ast.get_source_segment(original, old) == ast.get_source_segment(current, new), name
normalized = copy.deepcopy(after)
body = []
for node in normalized.body:
    if isinstance(node, ast.FunctionDef) and node.name in NEW:
        continue
    if isinstance(node, ast.FunctionDef) and node.name == '_declared_native_streams':
        body.append(copy.deepcopy(old_helper))
        continue
    if isinstance(node, ast.ImportFrom):
        node.names = [n for n in node.names if (node.module, n.name) not in IMPORTS]
        if not node.names:
            continue
    body.append(node)
normalized.body = body
assert dump(normalized) == dump(before), 'all old module outside declared helper/imports exact'
assert not git('diff', '7db7ddc338052da098a84265a53483b224a87e1f', '--', 'src')
assert not git('diff', BASE, '--', 'tests', f':(exclude){REL}')
host = json.loads((Q / 'HOST_PEER_DATA_PREFLIGHT.json').read_text(encoding='utf-8'))
assert host['test_source_sha256'] == sha((W / REL).read_bytes())
assert host['emitted_top_frames'] == host['emitted_mark_rows'] == 61
scope = {}
for rel in ('tests/unit/service/test_native_paper_system_settings.py',
            'tests/unit/service/test_native_paper_system_journal.py'):
    count = 0
    for node in ast.parse((W / rel).read_text(encoding='utf-8')).body:
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) and node.name.startswith('test_'):
            cases = 1
            for deco in node.decorator_list:
                if isinstance(deco, ast.Call) and isinstance(deco.func, ast.Attribute) and deco.func.attr == 'parametrize':
                    assert 'request' not in ast.literal_eval(deco.args[0]).replace(' ', '').split(',')
                    assert isinstance(deco.args[1], (ast.List, ast.Tuple))
                    cases *= len(deco.args[1].elts)
            count += cases
    scope[rel] = count
assert list(scope.values()) == [48, 26]
proof = {
    'grade': 'MEASURED_TEST_PEER_BREADTH_REMEDY_AND_COHERENT_HISTORY_SUPPLIER_SOURCE_ONLY',
    'claim': BASE,
    'measured_cause': {'path': str(Q / 'MEASURED_CAUSE_AND_PEER_REMEDY.json'),
                       'sha256': sha((Q / 'MEASURED_CAUSE_AND_PEER_REMEDY.json').read_bytes()),
                       'native': 'DIAG-SYSTEM-GLOBAL-F733-X86-A RED1/CLEAN45.16s exactsamepass BREADTH FAIL61scored/60bad; all6BTCinputsPASS'},
    'test_source': {'path': REL, 'sha256': sha((W / REL).read_bytes()),
                    'changed_old': ['_declared_native_streams'], 'added_helpers': sorted(NEW)},
    'inverse': 'WHOLE old module AST exact after replacing ONLY leased helper, removing5pureDATA helpers/5imported names. Original nested BTC depth and frame code+text EXACT. All product and all other tests exact coherent7db/UID502 supplier.',
    'test_data': {'catalog': 'same31USD-M +30COIN-M TRADING records, no contraction',
                  'captured_mark_templates': 'existing745+217 originalcaptured DATA arrays; everydeclared symbol/tag exists, no fallback',
                  'new_rows': '60 new synthetic consistentquote rows fromsame-symbol capturedmark/originalPRICE_FILTER tick; capturedLOTmin quote liquidity, original intent/order quantities unchanged',
                  'delivery': 'original serve_peer cadence andsocket→decoder→ingest→Source untouched; finite synthetic_frames expansion beforeactualexternalwire, not directStore/Root publication',
                  'time': 'new external wire E/T born atoriginalpeer now_ms, never rewrites acceptednativeReceipt. NonBTC capturedfuture horizon translatedonceatfixtureentry; deliveryT0 stays0, notfinancialforecastauthority. BTC original funding row leftexact.',
                  'rest': 'only4 existingfake bulkroute DATA handlers mirror same60scenario prices/quantities/ids/mark/rate/horizon; alloriginalBTCrows andnonactive originalrows preserved; all4routes andbothpeer callbacks restored',
                  'safety': 'originalDecoder fixture schema preflight authored, no nativeReceipt/approval/readiness; originalgenuine subject stillrequired'},
    'host_data': {'path': str(Q / 'HOST_PEER_DATA_PREFLIGHT.json'), 'sha256': sha((Q / 'HOST_PEER_DATA_PREFLIGHT.json').read_bytes()),
                  'scope': 'stdlib+exactselectedpurefixtureAST/no productor testmoduleimports/no fakeStore/Runtime/Source/Clock',
                  'result': '61tops+61marks/originalsymbols/st1+2/positiveontickbounds/wireRESTconsistency/BTCexact PASS; notnativeorperformance'},
    'checks': [{'tool': 'ruff check', 'scope': [REL], 'exit': 0, 'stdout': 'All checks passed!'},
               {'tool': 'ruff format', 'scope': [REL], 'exit': 0, 'stdout': '1 file reformatted'},
               {'tool': 'mypy --follow-imports=silent', 'scope': [REL], 'exit': 0, 'MYPYPATH': str(W / 'src'), 'stdout': 'Success: no issues found in 1 source file'}],
    'historical_preparation': 'I001/PT018/SIM300/C90120/PLR091579 initially refused; newpureDATA helpers extracted/manualsort/assert split. ActualFakeExchange dataclass unhashability caught readonly BEFORE execution and keys changedtofixedlabel strings. HOST loader draft readwrongframes layout once/Unicode print refused once; no native/prod error or guard waiver.',
    'coherent_supplier': {'head': '7db7ddc338052da098a84265a53483b224a87e1f', 'proof': 'merge-post-genesis-v1/SOURCE_PROOF.json',
                          'sha256': '837131ad3f1f348acb0ec5ef32008f97c5b8b04f882452c1db3599e8fab69d1c', 'static5': 'GREEN reusable unchangedsource'},
    'literal_system_scope': scope,
    'current_native': 'new61feed/historyunion UNRUN. Retained originalfirstpreP4 RED, remaining73 unrun. No source-ready/finaltrain acceptance.',
    'path_frontier': 'older8d7router start/P4 then refused/noorder; currentB92 Linuxx86 boottoquality only. Current coherent one PAPER order/durable result/restart/recovery remainsOPEN.',
    'next': ['DETACHEDclean receiptcopy CURRENTdefaultPG', 'Root ONE integrated newSupplier+feed source review', 'Root originalfailedgenuineONE; no authornative', 'iflaterthroughput fails, measureactualcallbackCPU before productoptimization'],
}
(Q / 'PRE_COMMIT_COMPLETE_PEER_PROOF.json').write_text(json.dumps(proof, indent=2) + '\n', encoding='utf-8')
p = W / 'docs/HANDOFF.md'
t = p.read_text(encoding='utf-8')
old = next(x for x in t.splitlines() if x.startswith('E11 NATIVE PAPER SYSTEM SOURCE WIP:'))
new = 'E11 NATIVE PAPER SYSTEM SOURCE WIP: /root/e11_takeover / Root01a187fc / win-naji. E2E PATH older8d7router reachedstart/P4 thenrefused/noorder; currentB92 Linuxx86 initialG1/S9/ACTIVE helper returned thenpreP4quality refused, currentunion order/result/restart/recovery OPEN. ActualisolatedF733 RED1/CLEAN45.16s proves samepass BREADTH FAIL61scored/60bad/allBTC6PASS. Measured TESTpeer remedy nowAUTHORED: same61catalog/499history/trueClock/0.2s originalservepeer cadence; originalsocket+decoder+ingest+Source unchanged. Fullcaptured962markDATA coversall61; generate60nonBTC consistentontickquotes withoriginalLOTmin quote liquidity (NO intent/orderquantity change), preserveBTC exactdepth/top/candle/fundingbody andoriginalRESTrows; newwiretimes born atpeeremit, no nativeReceipt restamp/nearP4refresh. Exact4existingfake REST bulkDATAhandlers matchsame60wire scenario; allcallbacks/routes restored. Olddepth/frame text+ASTexact, wholemoduleinverse exactoutsideonlyleasedhelper/5pureDATA helpers/5imports, allproduct+othertests7dbexact. FocusedRuff/format/mypy1GREEN; HOSTstdlibpurefixtureAST data61top+61mark/tags/bounds/RESTmatch/BTCexact PASS77d813, NOTnative/performance/authority. CoherentUID502+oneRiskrole7db static5GREEN held; new74scope firstpreP4RED retained/remaining73UNRUN, newfeed/historyunion neverrun. NEXT DETACHEDclean currentPG/ONEintegratedSupplier+feedreview thenRoot originalfailedgenuineONE; noauthornative/noREADYfinaltrain. Q pre-p4-quality-v1/PRE_COMMIT_COMPLETE_PEER_PROOF.json. Prior normal81506LOCK_HELD/mirrorsUNCONFIRMED.'
t = t.replace(old, new, 1)
old = next(x for x in t.splitlines() if x.startswith('| P5 native PAPER SYSTEM setting producer |'))
t = t.replace(old, '| P5 native PAPER SYSTEM setting producer | E11 full61peer+UID502supplier; Rootpath/review/native | ExactmeasuredBREADTH61/60 testDATA remedy authored/static1+HOSTDATA61PASS, allprod7dbunchanged/static5held. DETACHEDPG/integratedreview/originalgenuineONE thenorder/result/restart/recovery; no operational/finaltrain readiness. |', 1)
old = next(x for x in t.splitlines() if x.startswith('- E11:'))
t = t.replace(old, '- E11: مسار الأمر الكامل على الراوتر لم يثبت بعد. صُححت تغذية الاختبار للعقود٦١ نفسها، مع ردود REST متسقة وبقاء بيانات BTC والمهل والشروط الأصلية؛ تحقق تجهيز البيانات وفحوص المصدر ناجحان. التشغيل الحقيقي التالي سيختبر إزالة مانع الجودة قبل SYSTEM، ثم يبقى إثبات الأمر والحفظ وإعادة التشغيل.', 1)
p.write_text(t, encoding='utf-8', newline='\n')
p = W / 'AGENTS.md'
t = p.read_text(encoding='utf-8')
t += '\nA controlled positive market peer must deliver every active contract it declares,\nincluding the original venue tags. Fix missing synthetic external wire DATA and\nits existing REST consistency; never shrink the declared universe or waive a\nmeasured breadth refusal. Keep captured reference values distinct from newly\nemitted business events, native receipts, and financial permission.\n'
p.write_text(t, encoding='utf-8', newline='\n')
git('add', REL, 'docs/HANDOFF.md', 'AGENTS.md')
git('diff', '--cached', '--check')
git('commit', '-m', 'Complete declared peer feed after measured 61-contract breadth failure')
git('push', 'origin', 'codex/p5-native-paper-system-settings')
proof['head'] = git('rev-parse', 'HEAD').decode().strip()
proof['tree'] = git('rev-parse', 'HEAD^{tree}').decode().strip()
assert not git('status', '--porcelain')
raw = (json.dumps(proof, indent=2) + '\n').encode('utf-8')
(Q / 'COMPLETE_PEER_SOURCE_PROOF.json').write_bytes(raw)
print(json.dumps({'head': proof['head'], 'sha256': sha(raw), 'proof': str(Q / 'COMPLETE_PEER_SOURCE_PROOF.json')}))
