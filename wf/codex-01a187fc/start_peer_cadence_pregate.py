from pathlib import Path
import ast
import datetime
import hashlib
import json
import subprocess
import sys

R = Path('C:/Users/NSDAA/CRYPTO')
F = R / '.claude/worktrees/run-peer-cadence-eb460-x86'
HEAD = 'eb4605f3ddc86b61afabf722dcfcd20aa6fa632a'
BASE = '5b3389133dedcf3ad8aad7d08eedd6470a876520'
P = (R / '.cache/p6-full-closure/native-execution-prerequisites-20261107/native-contract-price-v1/handler-invalidation-remedy-v1/loop-profile-v1/peer-cadence-v1').resolve()
assert P.is_relative_to(R.resolve())
P = Path('\\\\?\\' + str(P))

def git(*args: str, cwd: Path = R) -> str:
    return subprocess.check_output(['git', '-c', 'core.fsmonitor=false', *args], cwd=cwd).decode('utf-8')

packet = (P / 'REVIEW_READY.json').read_bytes()
assert hashlib.sha256(packet).hexdigest() == '535ec2422967d25956194ec7d01a323171dd9de3562962f451f3a92a2fda0c12'
ready = json.loads(packet)
assert ready['head'] == HEAD and ready['base'] == BASE
assert git('status', '--porcelain') == ''
assert git('branch', '--show-current').strip() == 'main'
for directory in ('src', 'scripts', 'config'):
    assert not git('diff', '--name-only', BASE, HEAD, '--', directory)
oldpath = 'tests/unit/service/test_native_paper_order_records.py'
newpath = 'tests/unit/service/test_native_paper_peer_cadence.py'
old = ast.parse(git('show', BASE + ':' + oldpath))
new = ast.parse(git('show', HEAD + ':' + oldpath))
dump = lambda node: ast.dump(node, include_attributes=False)
assert [dump(n) for n in ast.walk(old) if isinstance(n, ast.Assert)] == [dump(n) for n in ast.walk(new) if isinstance(n, ast.Assert)]
nodes_old = {n.name: dump(n) for n in old.body if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef))}
nodes_new = {n.name: dump(n) for n in new.body if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef))}
assert set(nodes_old) == set(nodes_new)
assert {name for name in nodes_old if nodes_old[name] != nodes_new[name]} == {'_expanded_universe_frames', '_declared_native_streams'}
for path in (oldpath, newpath, 'tests/unit/service/test_native_paper_primary_observed.py'):
    source = git('show', HEAD + ':' + path)
    tree = ast.parse(source)
    for node in ast.walk(tree):
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute) and node.func.attr == 'parametrize':
            arg = node.args[0]
            if isinstance(arg, ast.Constant) and isinstance(arg.value, str):
                assert 'request' not in {v.strip() for v in arg.value.split(',')}
            elif isinstance(arg, (ast.Tuple, ast.List)):
                assert not any(isinstance(v, ast.Constant) and v.value == 'request' for v in arg.elts)
assert hashlib.sha256(git('show', HEAD + ':' + oldpath).encode()).hexdigest() == ready['source_sha256']
assert hashlib.sha256(git('show', HEAD + ':' + newpath).encode()).hexdigest() == ready['test_sha256']
tool = R / '_wf/claude-85437152/pregate.py'
tool_hash = '89cf17391b5eeea56fe4048ea70eb0e6573f6a5931ac1d6677b5d24cafa6da3b'
assert hashlib.sha256(tool.read_bytes()).hexdigest() == tool_hash
assert not F.exists()
subprocess.run(['git', '-c', 'core.fsmonitor=false', 'worktree', 'add', '--detach', str(F), HEAD], cwd=R, check=True, stdout=subprocess.DEVNULL)
assert git('status', '--porcelain', cwd=F) == ''
proof = {'head': HEAD, 'tree': git('rev-parse', HEAD + '^{tree}').strip(), 'packet_sha256': hashlib.sha256(packet).hexdigest(), 'status': 'ROOT_SOURCE_REVIEW_CLOSED0_TEST_FIXTURE_ONLY; DEFAULT_PG_START_ONLY', 'worktree': str(F), 'all_product_scripts_config_exact_5b': True, 'all_213_original_assertions_ordered_ast_exact': True, 'only_two_old_functions_changed': True, 'review': ['Each actual connection retains independent per-topic monotonic due state, immediate first payload; next due from actual now, no catch-up.', 'All61 actual contracts retained, original fresh payload generation/counter/depth/kline/control/metric recorder held; suppressed market topic has no replay or restamp.', 'Named aggregate top5s and selected mark1s match reviewed official protocol; scalar mark1s and unused default3s handled separately.', 'No product clocks, limits, freshness, quality, funding, H3, ROOT, order or FULL authority changed.'], 'all8_cases': 'UNRUN', 'primary_retry': 'UNRUN', 'H3': 'Known original5b funding architecture failure fixed independently5567/actual97; this source intentionally keeps5b product for single-variable cadence causality, not qualifying readiness.', 'tool_sha256': tool_hash, 'base': 'OFFICIAL_DEFAULT_MERGE_BASE_NO_OVERRIDE'}
(P / 'ROOT_SOURCE_REVIEW_AND_PG_START.json').write_text(json.dumps(proof, indent=2) + '\n', encoding='utf-8')
hf = R / 'docs/HANDOFF.md'
before = hf.read_bytes()
s = before.decode('utf-8')
stamp = datetime.datetime.now(datetime.UTC).strftime('%Y-%m-%d %H:%M UTC')
entry = f'ANSWER {stamp} TO CLAUDE/ROOT/UID/E11/RECON: ACTUAL ROOT-SI9-ADV12-8E96-ARM-A terminalGREEN/CLEAN, complete/source8e96/2506held and exact role namespace removed. RouteA installedADV12 SETUP component nowproved; originald856failure retained, RouteB actualmount/image/Rootinit/lifecycle/default/phase6 OPEN. Reconarchivesraw/result now; Claude continue existing RouteB next, do not repeat RouteA. ROOTreview peer-cadence eb460 CLOSED0_SOURCE_TEST_FIXTURE_ONLY: actual perconnection/topic top5s/mark1s, freshall61, all213oldassertions and allproductbytesexact5b, no relaxedguard/budget/clock. STARTONLY official89cf DEFAULT pregate from OWNdetachedclean run-peer-cadence-eb460-x86, new8+firstPRIMARY stillUNRUN. Single-variable actualfirst follows onlyafternewcontrols; original5bPREP4RED retained, H3separate5567actual97notcomposed/no fullqualification. E11actualservice+UIDMARKET current producers remainunqualified; no acceptedorder/durable/restart/recovery or full5/6.\n'
s = s.replace('## Now (current entries only)\n', '## Now (current entries only)\n\n' + entry, 1)
lines = s.splitlines()
for i, line in enumerate(lines):
    if line.startswith('| Phase 6 full closure (then 7, then 8) |'):
        lines[i] = '| Phase 6 full closure (then 7, then 8) | Root01a187fc / Claude85437152 SI9source+carrier / win-naji; PR166DRAFT | OPEN. Actual8e96 installedADV12 RouteA setup component GREEN/CLEAN/2506sourceheld/namespace removed; raw archive underway. Originald856 INFRA retained, governed8768 retirement DONE, .3 available max2 native jobs total. Actual RouteB image/mountedRootinit/custody/lifecycle/default/operating recovery, coherentpath/fullgates/batchreview/verifiedmerge/release+deploy remain OPEN. Claude owns existing RouteB next, no RouteA replay. |'
    if line.startswith('| P5 native PAPER SYSTEM setting producer |'):
        lines[i] = '| P5 native PAPER SYSTEM setting producer | E11 startup service / UID scalar+MARKET / Root actual queue + Recon fixture | 5b actual firstPRIMARY diagnostic RED/CLEAN beforeP4 history/book/latency, BREADTH61fresh; new scalar code unreached. Root reviewed eb460 TESTONLY faithful per-topic cadence/all61/all213oldoracles/productexact5b; official default PG running, new8+firstretry UNRUN. H3 separate5567 actual97PASS/CLEAN. MARKET17/static and realstartup source remain unqualified; first acceptedorder/durable/restart/recovery/default OPEN. |'
summary1 = '- آخر مسار أصلي وصل لموافقة P4 في المصدر8d7 ثم رفض أول أمر قبل قبوله. المصدر الحالي9a وصل على الراوتر للتهيئة وتفعيل PAPER، ثم تعثر اتصال REST قبل P4؛ لم يثبت أمر محفوظ ثم إعادة تشغيل واستعادة. تنظيف بقايا فحص SI9 اكتمل وتأكد على الراوتر، والحاويات الثلاث متاحة بحد فحصين متزامنين. معالجة الاتصال وربط النتيجة والاستعادة والقبول النهائي ما زالت مفتوحة.'
summary2 = '- ربط التهيئة الأولية انصلح في المصدر الحالي. نسخة تجمع إصلاحات الاختبارات وناشر نتيجة الأمر محفوظة وفحصها الساكن ناجح؛ المراجعة كشفت خلط بصمة المخاطر برقم سجل الحفظ، وفقدان أنواع حقول الطلب عند تحويله. UID يصلح العيبين، وE11 يجمع المصدر ويراجع ربط بدء التشغيل الفعلي؛ الأمر والحفظ والاستعادة المتكاملة لم تثبت بعد.'
s = '\n'.join(lines) + '\n'
assert summary1 in s and summary2 in s
s = s.replace(summary1, '- فحص تهيئة SI9 المعزول نجح فعليًا على الراوتر بالمصدر8e96، وتأكد تنظيفه. هذا يثبت جزء RouteA؛ الصورة وربط المجلدات وتهيئة Root والتشغيل الدائم في RouteB والقبول النهائي ما زالت مفتوحة. الحاويات متاحة بحد فحصين متزامنين.', 1)
s = s.replace(summary2, '- أُصلح خلط بصمة المخاطر ورقم سجل الحفظ وفقدان أنواع الطلب في المصدر5b. الفحص الساكن ناجح، لكن أول تجربة PAPER توقفت قبل P4 في التاريخ والدفتر وزمن الاستجابة؛ ناشر النتيجة الجديد لم يُنفّذ بعد. تصحيح معدل مُرسل الفحص تحت التحقق، وإصلاح H3 نجح97اختبارًا. ربط خدمة PAPER الفعلية وMARKET ونتيجة الأمر والاستعادة والقبول الكامل ما زالت مفتوحة.', 1)
assert hf.read_bytes() == before
hf.write_bytes(s.encode('utf-8'))
for args in (['add', '--', 'docs/HANDOFF.md'], ['commit', '-m', 'Record actual SI9 setup pass and review faithful PAPER peer cadence'], ['push', 'origin', 'main']):
    subprocess.run(['git', '-c', 'core.fsmonitor=false', *args], cwd=R, check=True)
run = subprocess.run([sys.executable, '-I', '-B', '-X', 'utf8', str(tool), str(F)], cwd=R, capture_output=True, encoding='utf-8')
(P / 'ROOT_DEFAULT_PG.log').write_text(run.stdout + run.stderr, encoding='utf-8')
assert hashlib.sha256(tool.read_bytes()).hexdigest() == tool_hash
assert git('rev-parse', 'HEAD', cwd=F).strip() == HEAD and git('status', '--porcelain', cwd=F) == ''
print((run.stdout + run.stderr)[-4500:])
raise SystemExit(run.returncode)
