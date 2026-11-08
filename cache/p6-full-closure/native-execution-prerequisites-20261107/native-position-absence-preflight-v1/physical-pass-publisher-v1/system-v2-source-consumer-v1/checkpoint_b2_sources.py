from __future__ import annotations

import ast
import hashlib
import json
from pathlib import Path

WT = Path('C:/Users/NSDAA/CRYPTO/.claude/worktrees/p5-native-reconciliation-runtime')
Q = Path(__file__).parent
files = ['src/trader/store/repos/execution.py', 'src/trader/store/repos/recon_runtime.py',
         'src/trader/sys/service/recon_runtime.py']
inverse = json.loads((Q / 'B2_WHOLE_INVERSE.json').read_text(encoding='utf-8'))
hashes = {path: hashlib.sha256((WT / path).read_bytes()).hexdigest() for path in files}
assert hashes == inverse['current_inputs']
checks = sorted((Q / 'b2-checks').glob('RESULT_*.json'))[-1]
results = json.loads(checks.read_text(encoding='utf-8'))
assert [row['name'] for row in results] == ['FORMAT', 'RUFF', 'MYPY']
assert all(row['exit'] == 0 for row in results)
imports = (Q / 'B2_IMPORT32.log').read_text(encoding='utf-8')
assert 'Contracts: 32 kept, 0 broken.' in imports and 'ACTUAL_TASK_SOURCE trader ' in imports
store = ast.parse((WT / files[1]).read_text(encoding='utf-8'))
for name, count in [('NativeTradeFillCloseData', 10), ('NativeTradeFillReference', 9)]:
    node = next(item for item in store.body if isinstance(item, ast.ClassDef) and item.name == name)
    assert len([item for item in node.body if isinstance(item, ast.AnnAssign)]) == count
report = {
    'grade': 'SOURCE_WIP_NATIVE_UNRUN_NOT_READY', 'claim': 'f1474c8de',
    'main_release': 'e735a3f97', 'api_actual_codecs': 'cea5acc9a6e132d6dc2ace37bd6f22fe4cd9ca6781d78b43b8b27022b9e530ce',
    'hashes': hashes, 'whole_inverse_sha256': hashlib.sha256((Q / 'B2_WHOLE_INVERSE.json').read_bytes()).hexdigest(),
    'statics': str(checks), 'actual_source_import_contracts': '32KEPT_0BROKEN_HOST_STATIC',
    'code': 'Source actual current SYSTEM fills/receptions/native beforeimage → original supplier fill/reconcile once → original financial FULL → derived actual Writer refs → separate B2 → physical COMMIT/final B install/one retirement.',
    'originals': 'Execution entire old bytes+AST prefix38functions; Store79 and Source105 wholemodule precise inverses; old B1/FULL5/financial/ALGO algorithms held.',
    'preparation_failures': 'Nonexistent ORDER proposal token corrected to actual EVIDENCE beforecode. Selected RUF100 comment loss and697RED/raw retained; all original suppressions restored with exact method anchors/current wholeAST held, local unnumbered AGENT lesson included. New-only static typing/style corrections retained. No native productcause claimed.',
    'pending': ['NEW Store whole typed/physical controls not authored yet', 'actual Source B2 healthy/cancel/CAS/rollback/replay controls',
                'new current defaultPG/affected/native/source batchreview', 'historical PRIOR_FULL immutable causal join',
                'actual closedB/default/RootREADY/LIVE/full Source/phase5+6 acceptance'],
    'resources': 'NO native launch; Claude owns resource window. Healthy Source one selector remains queued and unchanged.',
}
target = Q / 'B2_OWNED_SOURCE_CHECKPOINT.json'
target.write_text(json.dumps(report, indent=2) + '\n', encoding='utf-8')
sha = hashlib.sha256(target.read_bytes()).hexdigest()
path = WT / 'docs/HANDOFF.md'
lines = path.read_text(encoding='utf-8').splitlines()
now = 'SOURCE SYSTEM V2 CONSUMER CURRENT / recon_takeover / Root01a187fc / win-naji SAME156:'
row = '| P5 E13/E17 native reconciliation runtime | recon_takeover / Root01a187fc / win-naji SAME156 |'
summary = '- **P5 E13/E17 native reconciliation runtime CURRENT:**'
body = (
    ' SOURCE_WIP B2 actualsource3file wiring AUTHORED undermain e735a3f97/ownclaimf147/'
    'actualAPIcea5 (oldproposaldf51 retained; nonexistentORDER correctedtoactualEVIDENCE '
    'beforecode, AST11helpers+4actualanchors5a741). Current selected genuineSYSTEM fill/'
    'reception/beforeimage Source contexts, original supplier fills+reconcile ONCE '
    'onactualcompletionLoop (never Writer current_task); originalfinancial FULL then '
    'derivedactualquery/event/fill/prior/economic/reception refs, distinctB2, '
    'actualfirstFULL/COMMIT receipt/finalB install/one retire. Ledger0DATA only '
    'verifiedbyactualmoved.openqty0; no fakequantities/CLOSED. RootimmutableEOF '
    '11helper/function/code/globals+4codec adapter reusesonlyoriginalSYSTEMgrammar; '
    'no copiedreducer/grammar. WholeoldexecutionBYTE+ASTprefix38; Store79/Source105 '
    'precise wholemoduleinverse (9Source additive nodesites), oldB1/FULL5/ALGO/'
    'financial/Domain/Protection/OMS/schema unchanged. CurrentRuff/format/mypy3GREEN '
    '+actualtaskimport32KEPT0broken; checkpoint ' + sha[:16] + '/B2_OWNED_SOURCE_CHECKPOINT.json '
    'and inverse dbdc6b29d0fe. NEW Store test_native_system_trade_fill_close.py '
    'andactualSourceB2 controls NEXT/UNRUN; currentPG/affected/native/sourcebatchreview '
    'OPEN, priorc482PG159 static remains historicalonly. Fresh-sameFULL only; '
    'historicalpriorFULLSYS fills remain HOLD untilqualifiedoriginalcausaljoin, '
    'notomitted/defaultacceptance. ExistinghealthySource1/Store2/ownershipSQL1 '
    'UNRUN; Source1usesoriginalMakerclose_request, notsharedwrongTakerfixture. '
    'AllnativeHELDClaude/noauthorlaunch. Selectedlint I001+RUF100 preparation '
    'removedsuppressions; original697RED/rawfilesretained, onlyoriginalcomments '
    'restoredwithASTanchors/currentwholeASTheld (bedb5988); exactunnumberedlesson '
    'inownAGENTSection4/samecommit, sharedcanonicalAGENTnotedited. SourceWIP '
    'notready/noROOT/LIVE/fullSource/phase5+6closure. Old b0d22/28/20/5/8/6 '
    'results preserved/no oldGREENreplay. Normal sync5317 LOCK_HELD/nooverride; '
    'cachemirrorstillunconfirmed/trackedpushaftercheckpoint.'
)
for prefix in [now, row, summary]:
    positions = [i for i, line in enumerate(lines) if line.startswith(prefix)]
    assert len(positions) == 1
    i = positions[0]
    lines[i] = prefix + body + (' |' if prefix == row else '')
path.write_text('\n'.join(lines) + '\n', encoding='utf-8', newline='\n')
print('B2 source-only checkpoint', sha, 'currentNow/row/summary replaced; no readiness claim.')
