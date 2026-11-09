from pathlib import Path
import ast
import hashlib
import json
import subprocess

R = Path('C:/Users/NSDAA/CRYPTO')
W = R / '.claude/worktrees/p5-native-paper-system-settings'
Q = Path(__file__).parent
INCOMING = '5028307e50ce311369be1f36ea503cdeafcb0fba'
RISK = 'src/trader/risk/native_paper.py'
FILES = [RISK, 'src/trader/store/repos/paper.py',
         'src/trader/sys/service/paper_financial_source.py',
         'src/trader/sys/service/paper_runtime.py',
         'tests/unit/service/test_native_paper_system_journal.py']


def git(*args):
    return subprocess.run(['git', *args], cwd=W, check=True, capture_output=True).stdout


def sha(data):
    return hashlib.sha256(data).hexdigest()


before = json.loads((Q / 'BEFORE.json').read_text(encoding='utf-8'))
assert git('rev-parse', 'MERGE_HEAD').decode().strip() == INCOMING
assert not git('diff', '--name-only', '--diff-filter=U')
incoming_blobs = {}
for rel in FILES[1:]:
    actual = (W / rel).read_bytes()
    expected = git('show', f'{INCOMING}:{rel}')
    assert actual.replace(b'\r\n', b'\n') == expected.replace(b'\r\n', b'\n'), rel
    incoming_blobs[rel] = {'actual_sha256': sha(actual), 'incoming_git_blob': git('rev-parse', f'{INCOMING}:{rel}').decode().strip()}

# Existing diagnostic module must be byte-exact the independent f733 snapshot.
diag = W / 'tests/unit/service/test_native_paper_order_records.py'
assert sha(diag.read_bytes()) == before['own_diag_sha256']
assert not git('diff', 'f7333f521d677403d9d71cf8836deca6ad87c27d', '--',
               'tests/unit/service/test_native_paper_order_records.py',
               'tests/unit/service/test_native_paper_system_settings.py')
risk_before = git('show', before['ours'] + ':' + RISK).decode('utf-8')
risk_after = (W / RISK).read_text(encoding='utf-8')
line = '        ("_check_native_restored_history", True),\n'
assert risk_after.count(line) == 1
assert risk_after.replace(line, '', 1) == risk_before
assert ast.dump(ast.parse(risk_after.replace(line, '', 1)), include_attributes=False) == ast.dump(ast.parse(risk_before), include_attributes=False)
store = ast.parse((W / FILES[1]).read_text(encoding='utf-8'))
kind = next(n for n in store.body if isinstance(n, ast.ClassDef) and n.name == 'PaperRepository')
method = next(n for n in kind.body if isinstance(n, ast.FunctionDef) and n.name == '_check_native_restored_history')
assert not method.decorator_list
assert [a.arg for a in method.args.args] == ['self', 'writer', 'history', 'repository']
scope = {}
for rel in ('tests/unit/service/test_native_paper_system_settings.py', FILES[4]):
    total = 0
    for n in ast.parse((W / rel).read_text(encoding='utf-8')).body:
        if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef)) and n.name.startswith('test_'):
            count = 1
            for deco in n.decorator_list:
                if isinstance(deco, ast.Call) and isinstance(deco.func, ast.Attribute) and deco.func.attr == 'parametrize':
                    assert 'request' not in ast.literal_eval(deco.args[0]).replace(' ', '').split(',')
                    assert isinstance(deco.args[1], (ast.List, ast.Tuple))
                    count *= len(deco.args[1].elts)
            total += count
    scope[rel] = total
assert list(scope.values()) == [48, 26], scope

proof = {
    'grade': 'COHERENT_DEVELOPMENT_SUPPLIER_ONLY_NOT_READY_OR_NATIVE_ACCEPTANCE',
    'parents': [before['ours'], INCOMING],
    'ordinary_merge': True,
    'metadata_conflict': {'paths': ['docs/HANDOFF.md'], 'stages': 'ALL_1_2_3_SAVED_IN_THIS_Q',
                          'resolution': 'retain current E11 summary/claim and incoming UID current Now, replace superseded UID summary; no product conflict'},
    'source': [{'path': rel, 'sha256': sha((W / rel).read_bytes())} for rel in FILES],
    'incoming_exact': incoming_blobs,
    'own_exact_role_delta': 'WHOLE native_paper original LF text AND AST exact after removing ONE new (_check_native_restored_history,True) existing issuer.economic tuple entry; old canonical/closure/Function/Code/globals checks unchanged',
    'new_role': {'kind': 'original instance FunctionType, not static descriptor', 'signature': '(self,writer,history,repository)->None', 'original_body': 'exact UID502 supplier; no E11 body change'},
    'f733_diagnostic': 'physical author bytes match archived BEFORE; both own diagnostic and original worker test gitdiff zero vs frozenf733',
    'package_inputs': {'new_deps_config_schema_data_manifest': False, 'actual_incoming_paths': before['incoming_delta_from_b92'], 'qualification': 'only Source/Store/Runtime and whole ledger test/HF; current joint pregate still required, no old pass transfer'},
    'scope_literal': scope,
    'checks': {label: {'exit': 0, 'path': str(Q / f'CURRENT_{label}.log'), 'sha256': sha((Q / f'CURRENT_{label}.log').read_bytes())} for label in ('ruff', 'format', 'mypy')},
    'path_status': 'no PAPER order/result/restart path proven on current union. B92 x86 boot passed to preP4 quality refusal; Root isolatedf733 measurement pending. Older router N1 reached P4 then refused no order, not this union acceptance.',
    'native': 'ALL new restore controls UNRUN; actual SYSTEM first positive and current global quality blocker remain OPEN',
    'next': ['DETACHED clean receipt copy current defaultPG', 'Root samebatch integrated source/test union review', 'Root failedglobal diagnostic measurement and exact cause repair', 'genuine SYSTEM/one order/durable result/restart/recovery native path'],
}
(Q / 'PRE_COMMIT_SOURCE_PROOF.json').write_text(json.dumps(proof, indent=2) + '\n', encoding='utf-8')

p = W / 'docs/HANDOFF.md'
t = p.read_text(encoding='utf-8')
old = next(s for s in t.splitlines() if s.startswith('E11 NATIVE PAPER SYSTEM SOURCE WIP:'))
new = 'E11 NATIVE PAPER SYSTEM SOURCE WIP: /root/e11_takeover / Root01a187fc / win-naji. PATH: older8d7router N1 reachedstart/P4 thenrefused/noorder; currentB92 Linuxx86 initialG1/S9/ACTIVE helper returned butpreP4 globalquality refused; currentunion order/result/restart/recovery NOTPROVEN. Root isolated DETACHEDf733 diagnostic exactownhelper/PG171GREEN, source authorW released; RootONLYmeasurement pending. Ordinary FINALUID5028307 complete paired existing-history Source/Store/Runtime/26ledger supplier now integrated; onlyHFconflict/all3stages saved, incoming4 files exact, ownf733diagnostic+worker module heldexact. Added ONLYexisting issuer.economic (_check_native_restored_history,True) raworiginalinstanceFunction/Code/globals role; wholeRisk inverse exact removingthisline. Source4+ledger static5Ruff/format/mypyGREEN, old48+ledger26=74native controls (newrestore5 UNRUN), no nativepass upgrade. Existinghistory source requires SAME issued census/fingerprint/Saved/current cut/root/digest/complete machine finaljoin before Runtime exposure; original GENESIS/S9/pristine/algorithms retained bysupplier. NEXT DETACHEDclean currentdefaultPG andONEintegratedunionreview, measuredglobalquality fix→actualSYSTEM→onePAPERorder/durable result→restart/recovery. No source/native/READYfinaltrain claim. Q merge-post-genesis-v1/PRE_COMMIT_SOURCE_PROOF.json; priorB92RED/f733stable preserved. Normal sync81506pending/mirrorsUNCONFIRMED.'
t = t.replace(old, new, 1)
old = next(s for s in t.splitlines() if s.startswith('| P5 native PAPER SYSTEM setting producer |'))
t = t.replace(old, '| P5 native PAPER SYSTEM setting producer | E11 coherentUID502+finiteRole; UIDrestore supplier; Rootnative/path | f733isolatedfailurediagnosticpending. Ordinary502 exact+oneRiskrole/static5GREEN; no order/native74positive orcurrentunionrestart proof. DETACHEDPG/unionreview/globalquality→SYSTEM→order/result/restart/recovery next. |', 1)
old = next(s for s in t.splitlines() if s.startswith('- E11:'))
t = t.replace(old, '- E11: لم يثبت بعد مسار أمر PAPER كامل على الراوتر. الدليل الأقدم وصل قبول P4 ثم رفض الإرسال، والنسخة الحالية على x86 تقف عند جودة السوق قبل الأمر. تشخيص الرفض محفوظ، ودُمج مورد الاستعادة بفحوص مصدر ناجحة دون احتساب نجاح تشغيلي؛ التالي إزالة هذا العائق ثم إثبات الأمر والحفظ وإعادة التشغيل.', 1)
p.write_text(t, encoding='utf-8', newline='\n')
git('add', *FILES, 'docs/HANDOFF.md')
git('diff', '--cached', '--check')
git('commit', '-m', 'Merge actual paired-history restore with original defining Store role')
git('push', 'origin', 'codex/p5-native-paper-system-settings')
proof['head'] = git('rev-parse', 'HEAD').decode().strip()
proof['tree'] = git('rev-parse', 'HEAD^{tree}').decode().strip()
assert not git('status', '--porcelain')
body = (json.dumps(proof, indent=2) + '\n').encode('utf-8')
(Q / 'SOURCE_PROOF.json').write_bytes(body)
print(json.dumps({'head': proof['head'], 'sha256': sha(body), 'proof': str(Q / 'SOURCE_PROOF.json')}))
