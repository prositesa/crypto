from pathlib import Path
import ast
import hashlib
import json
import subprocess

R = Path('C:/Users/NSDAA/CRYPTO')
W = R / '.claude/worktrees/p5-native-paper-system-settings'
Q = Path(__file__).parent
BASE = 'b92c733b1a489ad0e2977c3459cc4e34ed94ad78'
CLAIM = '7dfd630fd9e1c59cd872b15185bd20e992059b40'
REL = 'tests/unit/service/test_native_paper_order_records.py'


def git(*args):
    return subprocess.run(['git', *args], cwd=W, check=True, capture_output=True).stdout


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


assert git('rev-parse', 'HEAD').decode().strip() == CLAIM
assert git('diff', '--name-only').decode().splitlines() == [REL]
before = git('show', f'{BASE}:{REL}').decode('utf-8')
after = (W / REL).read_text(encoding='utf-8')
start = after.index('                        quality_data: dict[str, object]')
end = after.index('                        diagnostics = market.hub.diagnostics()', start)
assert after.count('market.hub._store._published_quality_values()') == 1
inverse = after[:start] + after[end:]
literal = '                            f"paired_quality={json.dumps(quality_data)}; "\n'
assert inverse.count(literal) == 1
inverse = inverse.replace(literal, '', 1)
assert ast.dump(ast.parse(inverse), include_attributes=False) == ast.dump(ast.parse(before), include_attributes=False)
assert inverse == before, 'whole old LF text must be exact, not only normalized AST'

# The finite evidence key list covers the original producer's literal keys and
# its only evidence f-string expanded for the two original MeteredRest hosts.
model = ast.parse((W / 'src/trader_domain/market_quality.py').read_text(encoding='utf-8'))
keys = {
    node.elts[0].value for node in ast.walk(model)
    if isinstance(node, ast.Tuple) and len(node.elts) == 2
    and isinstance(node.elts[0], ast.Constant) and type(node.elts[0].value) is str
}
actual = next(node for node in ast.walk(ast.parse(after))
              if isinstance(node, ast.Assign) and isinstance(node.targets[0], ast.Name)
              and node.targets[0].id == 'evidence_keys')
declared = ast.literal_eval(actual.value)
assert declared == keys | {'rtt_fapi_ms', 'rtt_dapi_ms'}
assert len(declared) == 29
assert not git('diff', BASE, '--', 'src')
assert not git('diff', BASE, '--', 'tests', f':(exclude){REL}')

proof = {
    'grade': 'TEST_ONLY_FAILURE_DISPOSITION_NATIVE_UNRUN_NOT_ACCEPTANCE',
    'source_base': BASE, 'claim_before_test_edit': CLAIM,
    'actual_before': {'label': 'ROOT-SYSTEM-FIRST-B92-X86-A', 'result': 'RED1_CLEAN_48.56S',
                     'artifact': str(Q / 'ACTUAL_RESULT.json'),
                     'sha256': sha((Q / 'ACTUAL_RESULT.json').read_bytes())},
    'scope': REL + '::_controlled_manual_chain original timeout branch only',
    'source_sha256': sha((W / REL).read_bytes()),
    'inverse': 'WHOLE_MODULE_ORIGINAL_LF_TEXT_AND_AST_EXACT after removing only added quality_data block and single paired_quality failure-message field',
    'all_product': 'BYTE_EXACT_B92',
    'all_other_tests': 'BYTE_EXACT_B92',
    'actual_subject_selectors': ['tests/unit/service/test_native_paper_system_journal.py::test_genuine_manual_p4_system_setting_publishes_full_and_original_outcome_once'],
    'contract': {
        'read_count': 1, 'api': 'original SAME MarketStateStore._published_quality_values',
        'before_original_diagnostics': True,
        'classification_requires': ['paired_symbols[intent.symbol] IS exact already failing verdict', 'paired GlobalVerdict.as_of equals that verdict pass', 'six global inputs and at most six symbol inputs', 'bounded16 reasons/evidence and original29 evidence keys', 'actual evidence key str and number int signed64'],
        'unsupported_mismatch_overflow_missing': 'UNKNOWN',
        'output': 'only original enum values and bounded original scalar evidence, no frame/Root/args/body/repr',
        'original_fail': 'unchanged predicate, original message prefix and all old fields retained; diagnostic-only addition, not a caught success',
        'no_new': ['Clock read', 'await', 'I/O', 'data refresh', 'timestamp', 'peer schedule', 'budget', 'production method', 'profiler'],
    },
    'fixed_evidence_keys': sorted(declared),
    'checks': [
        {'tool': 'ruff check', 'files': [REL], 'exit': 0, 'stdout': 'All checks passed!\n'},
        {'tool': 'ruff format --check', 'files': [REL], 'exit': 0, 'stdout': '1 file already formatted\n'},
        {'tool': 'mypy --follow-imports=silent', 'files': [REL], 'MYPYPATH': str(W / 'src'), 'exit': 0, 'stdout': 'Success: no issues found in 1 source file\n'},
    ],
    'native': 'UNRUN; Root failedONE only after currentPG and samebatch source review',
    'open': ['exact global failing predicate', 'genuine SYSTEM positive', 'remaining68', 'paired postLEVERAGE reopen', 'default and final5/6 acceptance'],
}
(Q / 'PRE_COMMIT_DIAGNOSTIC_PROOF.json').write_text(json.dumps(proof, indent=2) + '\n', encoding='utf-8')
p = W / 'docs/HANDOFF.md'
t = p.read_text(encoding='utf-8')
old = next(line for line in t.splitlines() if line.startswith('E11 NATIVE PAPER SYSTEM SOURCE WIP:'))
new = 'E11 NATIVE PAPER SYSTEM SOURCE WIP: /root/e11_takeover / Root01a187fc / win-naji. ActualB92 firstRED1/CLEAN48.56s preserved: initialG1/S9/ACTIVE helper returned, then controlled MANUAL history/quality gate BEFOREP4/SYSTEM fails with499complete/zeroGaps/BTCFRESH andNTCodeSTALE. KnownN1afterP4/top2s isNOTprovedsame. Rootreleased diagnosticd9a nowAUTHORED: ONLY original_controlled_manual_chain timeoutbranch calls SAME original paired-quality reader ONCE, beforeoriginaldiagnostics, classifiesonlyexactstoredSymbol identity+samepass; sixglobal+sixsymbol/16reason+evidencecaps/closed29scalar keys/signed64 elseUNKNOWN, exactoriginalpytest.fail retained. No newClock/await/I/O/production/schedule/age/budget changes. FocusedRuff/format/mypy1GREEN; WHOLEoldmodule LFtext+AST inverse EXACT, allproduct+other testsb92exact. NEXT currentdefaultPG/samebatch diagnosticreview thenRoot failedONEonly; no positive/default/fullSYSTEM/5/6 claim. UIDpairedhistorySourcebootstrap/Runtimefinaljoin onOWN W isdisjoint andunmerged, no competingedits. Q pre-p4-quality-v1/PRE_COMMIT_DIAGNOSTIC_PROOF.json. Normal sync10513pending/mirrorsUNCONFIRMED. NO READY FOR FINAL TRAIN.'
t = t.replace(old, new, 1)
old = next(line for line in t.splitlines() if line.startswith('| P5 native PAPER SYSTEM setting producer |'))
t = t.replace(old, '| P5 native PAPER SYSTEM setting producer | E11 paired-quality failure-only diagnostic; UID historyrestore supplier; Rootreview/native | ActualB92 preP4RED preserved; one timeoutbranch/one pairedread/6+6 boundeddata diagnostic static1GREEN/wholeoldmoduleinverse exact. CurrentPG/review/failedONE next; no product or budget changes, actualSYSTEM/default/finaltrain OPEN. |', 1)
old = next(line for line in t.splitlines() if line.startswith('- E11:'))
t = t.replace(old, '- E11: أُضيف تشخيص محدود عند فشل بوابة جودة السوق، يقرأ الحالة المحفوظة من نفس دورة النشر فقط. فحوص الملف ناجحة، والرفض والبيانات وحدود العمر والمهل باقية؛ إعادة الحالة الفاشلة ستحدد سبب الإغلاق العام قبل أمر SYSTEM.', 1)
p.write_text(t, encoding='utf-8', newline='\n')
p = W / 'AGENTS.md'
p.write_text(p.read_text(encoding='utf-8') + '\nA FRESH symbol can still have a closed gate from the global quality verdict.\nDiagnose the original paired published symbol/global inputs before calling that\na top-age failure; keep exact pass/identity association and bound scalar output.\nA missing, unsupported or oversized diagnostic remains UNKNOWN and keeps the\noriginal failure, schedule, freshness rules and functional budget.\n', encoding='utf-8', newline='\n')
git('add', REL, 'docs/HANDOFF.md', 'AGENTS.md')
git('diff', '--cached', '--check')
git('commit', '-m', 'Observe original paired quality inputs only on genuine setup failure')
git('push', 'origin', 'codex/p5-native-paper-system-settings')
proof['head'] = git('rev-parse', 'HEAD').decode().strip()
assert not git('status', '--porcelain')
body = (json.dumps(proof, indent=2) + '\n').encode('utf-8')
(Q / 'SOURCE_PROOF.json').write_bytes(body)
print(json.dumps({'head': proof['head'], 'sha256': sha(body), 'proof': str(Q / 'SOURCE_PROOF.json')}))
