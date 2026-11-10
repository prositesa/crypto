from pathlib import Path
import ast
import datetime
import hashlib
import json
import os
import subprocess
import sys

R = Path('C:/Users/NSDAA/CRYPTO')
B = R / '.cache/p6-full-closure/claude-si9-operating-inventory-20261109/route-b'
Q = B / 'current-coherent-6a24'
F = R / '.claude/worktrees/run-p6-coherent-6a24-pg'
HEAD = '6a24ad4ec53d908c5345bc4bbd90e0e052621267'
LABEL = 'PRE-P6-COHERENT-6A24-X86-A'
W = R / '_wf/claude-85437152/run_with_receipt.py'
WSHA = '845695485b40e79b69cfa258260bb698f6058bab58610603cee364f03132d3db'
sha = lambda raw: hashlib.sha256(raw).hexdigest()
env = dict(os.environ, GIT_OPTIONAL_LOCKS='0')
pg_raw = (Q / 'RESULT.json').read_bytes()
assert sha(pg_raw) == '1ff4040da0f8d7a3689b8f138db6f3cb1957792523dbcc42c26f8e155c6b1727'
pg = json.loads(pg_raw)
assert pg['exit'] == 0 and pg['source_all2512_RAW_before_after_exact'] and pg['head'] == HEAD
scope = pg['actual_affected_paths']
assert len(scope) == 63 and scope[0] == 'tests/architecture'
assert 'tests/hardening' in scope and 'tests/safebox/frozen' in scope
assert sha(W.read_bytes()) == WSHA
P = R / '.cache/p6-full-closure/native-execution-prerequisites-20261107/native-paper-entry-preflight-v1/machine-journal-v1/economic-operation-v1/system-leverage-producer-v1/primary-observed-v1/coherent-union-v1/first-primary-market-union-v1/cost-only-off-v1/owned-cleanup-v1/page-receipt-v1/native-one3de/ROOT_PAGE3DE_NATIVE_ACTUAL_RESULT.json'
assert P.is_relative_to(R)
P = Path('\\\\?\\' + str(P))
native_raw = P.read_bytes()
assert sha(native_raw) == 'fc37d9779b94617a17368ed0b38bc59e3cbdee8913e79c3bfe32d700a415dd46'
native = json.loads(native_raw)
assert native['outcomes'] == {'error': 1, 'failed': 1}
assert native['complete'] and native['namespace_removed'] and native['source_identity'] == 'PROVEN_CLEAN_AND_UNCHANGED'
# Use the exact previously qualified capture implementation, without importing or replaying its workflow.
source = (R / '_wf/codex-01a187fc/run_p6_coherent_6a24_pregate.py').read_text(encoding='utf-8')
tree = ast.parse(source)
functions = [node for node in tree.body if isinstance(node, ast.FunctionDef) and node.name in {'git', 'capture'}]
assert len(functions) == 2
namespace = dict(globals())
import stat
namespace['stat'] = stat
namespace['TREE'] = pg['tree']
namespace['T'] = R / '_wf/claude-85437152/pregate.py'
namespace['TSHA'] = pg['tool_sha256']
exec(compile(ast.Module(body=functions, type_ignores=[]), '<exact-original-readonly-physical-capture>', 'exec'), namespace)
before = namespace['capture']()
assert before == json.loads((Q / 'AFTER.json').read_bytes())
test_files = set()
for selector in scope:
    path = F / selector
    assert path.exists() and path.resolve().is_relative_to(F.resolve()), selector
    test_files.update(path.rglob('*.py') if path.is_dir() else [path])
for path in test_files:
    node = ast.parse(path.read_text(encoding='utf-8'))
    for call in ast.walk(node):
        if not isinstance(call, ast.Call) or not isinstance(call.func, ast.Attribute) or call.func.attr != 'parametrize' or not call.args:
            continue
        try:
            names = ast.literal_eval(call.args[0])
        except (ValueError, TypeError):
            continue
        names = names.split(',') if isinstance(names, str) else names
        assert 'request' not in [name.strip() for name in names], str(path)
N = Q / 'affected-A'
assert not N.exists()
N.mkdir()
(N / 'BEFORE.json').write_text(json.dumps(before, indent=2) + '\n', encoding='utf-8')
stamp = datetime.datetime.now(datetime.UTC).strftime('%Y-%m-%d %H:%M UTC')
hf = R / 'docs/HANDOFF.md'
raw = hf.read_bytes()
text = raw.decode('utf-8').replace('\r\n', '\n')
anchor = '## Now (current entries only)\n'
assert text.count(anchor) == 1
entry = f'ANSWER {stamp} TO ROOT: PAGE3de actualONE diagnostic TERMINAL1FAIL+1teardownERROR/0PASS/105s/CLEAN/complete+removed fc37d977, all9raw/sidecars/receipt/sourceafterbyteexactarchiveee262a12/raw2344d1e0. Actual1m+3m eachHTTP200→JSON499→KlinePage499→HistoryMergeadded499→PUBLISHED/store499; boot_pages0 !=zeroaccepted. Slots3–10TIMEOUTbeforereceipt,11–14partialUNKNOWN/notinferredfailures; third1hhandlerNOTclientreceipt. PAGEgradeUNKNOWN/nooverflow/noambiguous/nativeall14masksqualified/global0/COST0, costsUNMEASURED. Source2564Gitmetadata/2563physicalRAWheld315fbbe0; pack2563/skipped0/soleprotectedNAME01f7234b, contentUNREAD/UNQUALIFIED/notarSHA/nativeperfiledigestclaim. CurrentP4/PRIMARY/MARKETunreached; furthestolder8d7P4APPROVEDfirstorderREFUSED/noacceptedorder/result/restart remains. No unchangedretry; UIDexistingqualitymiddledoublecopyremedy sourceclaimedab01. P6COHERENT6a24 DEFAULT3da9 actualEXIT0/CLEAN/all2512RAWhelde899/RESULT1ff4040d,54changedpy/63actualaffectedpaths. Root NOWSTART normalofficial845 {LABEL} OWNDETACHEDrun-p6-coherent-6a24-pg ALL63toolscopedpaths includingarchitectureFIRST/H1H5/frozen, no diagnostics/baseoverride/handpick/oldwholepromotion. Thisiscurrentcomposedinputsqualificationbeforecostlyimage; legB/currentbuild/R8/KIT/nativeRootroles/fullfinaltrain/review/verifiedmerges/deploy/full5/6stillOPEN. SOLOexternalinboxpollsuspended; lastnormalsync16349LOCK_HELD/sourcepushed/latestignoredmirrorUNCONFIRMED/nooverride.\n'
text = text.replace(anchor, anchor + '\n' + entry, 1)
lines = text.splitlines(keepends=True)
states = {
    'P5 current PAPER consumer integration': 'PAGE3de actual1FAIL+1teardownERROR/0P/CLEAN/complete+removed fc37d977/fullarchiveee262a12/raw2344. Actual2pages499→PUBLISHED; bootcounter0notzeroaccepted. RestTIMEOUT/partialUNKNOWN/noP4/PRIMARY/MARKET; masksqualified/COST0/all2563includedRAWheld. Root/UIDmeasuredmiddlecopyremedy sourceleaseab01; nounchangedretry/solecause/phaseclaim.',
    'P6 SI9 authenticated initialization and recovery': 'Currentcoherent6a24/defaultPG0/CLEAN/all2512RAWheld1ff4040d, fulltoolaffected63paths/54py. Root normalofficialPRE-P6-COHERENT-6A24-X86-A START ALL63 inclarchitecturefirst/H1H5/frozen; B/currentaffectedacceptance/newimage/R8/KIT/nativeRootroles/lifecycle/release/full6OPEN. Existingcomponentpassesretained/no wholeupgrade.'
}
for title, state in states.items():
    prefix = '| ' + title + ' |'
    hits = [i for i, line in enumerate(lines) if line.startswith(prefix)]
    assert len(hits) == 1, title
    lines[hits[0]] = f'| {title} | Root01a187fc / win-naji | {state} |\n'
prefix = '- Recon: انتهت الحالة الفاشلة'
hits = [i for i, line in enumerate(lines) if line.startswith(prefix)]
assert len(hits) == 1
lines[hits[0]] = '- فحص التداول الأخير فشل قبل الأمر، مع حفظ المصدر واكتمال تنظيف الفحص. ثبت وصول صفحتين، كل منهما٤٩٩ شمعة، إلى Store ونشرهما؛ الطلبات اللاحقة تعثرت بالمهلة أو بقيت غير مكتملة. إصلاح النسخ المتكرر المحدد جارٍ؛ قبول الأمر التجريبي وحفظ نتيجته والاستعادة ما زالت باقية.\n'
prefix = '- دخلت مصادر الخزنة'
hits = [i for i, line in enumerate(lines) if line.startswith(prefix)]
assert len(hits) == 1
lines[hits[0]] = '- تجميع مصدر الخزنة اجتاز الفحص الساكن مع تطابق الملفات الـ٢٥١٢. بدأ الفحص الكامل للنطاق المتأثر الذي حددته الأداة، ويشمل المعمارية والتقوية؛ صورة التشغيل الجديدة والتشغيل الفعلي والنشر والقبول ما زالت باقية.\n'
assert hf.read_bytes() == raw
hf.write_text(''.join(lines), encoding='utf-8', newline='\n')
for args in [['diff', '--check'], ['add', '--', 'docs/HANDOFF.md'], ['commit', '-m', 'Record actual page publication frontier and check coherent SI9 affected scope'], ['push', 'origin', 'main']]:
    subprocess.run(['git', '-c', 'core.fsmonitor=false', *args], cwd=R, check=True, env=env)
command = ['pytest', '--leg', 'A', '--label', LABEL, '--', *scope]
start = {'head': HEAD, 'label': LABEL, 'worktree': str(F), 'time_utc': datetime.datetime.now(datetime.UTC).isoformat(), 'command': command, 'actual_affected_paths': scope, 'selected_python_files': len(test_files), 'literal_AST_no_reserved_request': True, 'pregate_result_sha256': sha(pg_raw), 'wrapper_sha256': WSHA, 'status': 'STARTING_NORMAL_FULL_AFFECTED_NOT_WHOLE_FINAL_GATE', 'no_Claude_poll': True}
(N / 'START.json').write_text(json.dumps(start, indent=2) + '\n', encoding='utf-8')
assert not (F / '.cache/linux-gate' / LABEL).exists()
with (N / 'OUTER.stdout.log').open('xb') as out, (N / 'OUTER.stderr.log').open('xb') as err:
    child = subprocess.Popen([sys.executable, '-I', '-B', '-X', 'utf8', str(W), str(F), LABEL, *command], cwd=R, env=env, stdout=out, stderr=err)
    (N / 'PROCESS.json').write_text(json.dumps({'workflow_pid': os.getpid(), 'wrapper_pid': child.pid, 'label': LABEL}, indent=2) + '\n', encoding='utf-8')
    print('P6_CURRENT_63_AFFECTED_A_RUNNING', child.pid, LABEL, flush=True)
    code = child.wait()
after = namespace['capture']()
(N / 'AFTER.json').write_text(json.dumps(after, indent=2) + '\n', encoding='utf-8')
exact = before == after and sha(W.read_bytes()) == WSHA
result = {'head': HEAD, 'label': LABEL, 'exit': code, 'all2512_RAW_before_after_exact': exact, 'status': 'TERMINAL_OUTER; inspect actual receipt and summary before interpretation', 'stdout_sha256': sha((N / 'OUTER.stdout.log').read_bytes()), 'stderr_sha256': sha((N / 'OUTER.stderr.log').read_bytes())}
(N / 'OUTER_RESULT.json').write_text(json.dumps(result, indent=2) + '\n', encoding='utf-8')
print('P6_CURRENT_63_AFFECTED_A_TERMINAL', json.dumps(result), flush=True)
assert exact
raise SystemExit(code)
