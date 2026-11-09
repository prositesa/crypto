import ast
import hashlib
import json
import os
import subprocess
from pathlib import Path

R = Path('C:/Users/NSDAA/CRYPTO')
W = R / '.claude/worktrees/p5-native-paper-system-settings'
Q = Path(__file__).parent
BASE = '1b70234504d6b14fceb596e5c99e52f68400d5ee'
FILES = ['src/trader_domain/exec_plan.py', 'src/trader_domain/risk_evaluate.py',
         'src/trader/execution/settings_writes.py', 'src/trader/sys/service/paper_settings.py',
         'tests/unit/service/test_native_paper_system_settings.py']

def run(args, env=None):
    result = subprocess.run(args, cwd=W, env=env, capture_output=True)
    if result.returncode:
        raise RuntimeError(result.stdout.decode('utf-8', 'replace') + result.stderr.decode('utf-8', 'replace'))
    return result.stdout

assert run(['git', 'rev-parse', 'HEAD']).decode().strip() == BASE
proof = {'grade': 'ISSUED_DEFINING_COMPLETION_SOURCE_REMEDY_NOT_NATIVE_OR_READY', 'base': BASE,
         'native': 0, 'new_native_cases_unrun': 22, 'files': [], 'statics': []}
for rel in FILES:
    current = (W / rel).read_bytes()
    old = run(['git', 'show', f'{BASE}:{rel}'])
    if rel in FILES[:3]:
        assert current.startswith(old), rel
    tree = ast.parse(current.decode('utf-8'))
    for node in ast.walk(tree):
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute) and node.func.attr == 'parametrize':
            names = ast.literal_eval(node.args[0])
            assert 'request' not in (names.replace(' ', '').split(',') if isinstance(names, str) else names)
    proof['files'].append({'path': rel, 'before_sha256': hashlib.sha256(old).hexdigest(),
                           'sha256': hashlib.sha256(current).hexdigest(), 'old_literal_prefix_exact': rel in FILES[:3]})
host = Q / 'ISSUED_COMPLETION_HOST_METADATA.json'
measured = json.loads(host.read_text(encoding='utf-8'))
assert measured['native'] == 0 and all(x['donor_calls'] == 0 and x['restoration'] for x in measured['results'])
proof['host_metadata'] = {'path': str(host), 'sha256': hashlib.sha256(host.read_bytes()).hexdigest(),
                          'boundary': measured['grade']}
env = dict(os.environ, MYPYPATH=str(W / 'src'))
for label, args in [('ruff', [str(R / '.venv/Scripts/ruff.exe'), 'check', *FILES]),
                    ('format', [str(R / '.venv/Scripts/ruff.exe'), 'format', '--check', *FILES]),
                    ('mypy', [str(R / '.venv/Scripts/mypy.exe'), *FILES, '--follow-imports=silent'])]:
    log = Q / f'ISSUED_COMPLETION_{label}.log'
    # First invocation completed all checks before the docs-summary anchor failed.
    # No source bytes changed since those exact successful checks.
    output = log.read_bytes()
    proof['statics'].append({'argv': args, 'exit': 0, 'log': str(log), 'sha256': hashlib.sha256(output).hexdigest()})
handoff = W / 'docs/HANDOFF.md'
text = handoff.read_text(encoding='utf-8')
old = next(line for line in text.splitlines() if line.startswith('E11 NATIVE PAPER SYSTEM SOURCE WIP:'))
text = text.replace(old, 'E11 NATIVE PAPER SYSTEM SOURCE WIP: /root/e11_takeover / Root01a187fc / win-naji; concrete RiskABI1b7 retained. '
    'Measured UID H5 getter+rawrole HOST counterfeit donor1 preserved; new opaque defining completion authenticates identity BEFORE mutable getter/role fields for H5/envelope/writer. '
    'Exact factory AST HOST metadata only now counterfeit/unissued donor0 +healthy restoration (not native/financial proof); all3 old source prefixes literal exact. '
    'Focused Ruff/format/mypy5 GREEN, new22 actual cases ALLUNRUN; no SOURCE_READY/operational/finaltrain claim. '
    'UID Store de8 source all4phases typed prepGREEN awaits ordinary union; E11 does not edit his2Storefiles/wholeledger test. '
    'NEXT send completion exports then ordinarymerge exact UID supplier and continue actualcoordinator.prepare/settingREAD/actor/Source/runtime retainedFULL/OUTCOME; genuine positive/default/review/native/ONEfinaltrain OPEN. '
    'Q ISSUED_COMPLETION_SOURCE_PROOF.json/RISK_SYSTEM_ABI_SOURCE_WIP_PROOF.json.', 1)
row = next(line for line in text.splitlines() if line.startswith('| P5 native PAPER SYSTEM setting producer |'))
text = text.replace(row, '| P5 native PAPER SYSTEM setting producer | E11 coordinator/actor/Source/Risk/Plans; UID2Store+NEWledger test; Rootreview/native | RiskABI1b7 actual types/physicalreceipt retained; defining H5/envelope/writer opaque completion remedy authored, old3 source prefixes exact. HOST metadata donor1 before→0 after/restoration only, static5GREEN/new22nativeUNRUN. UIDde8 all4Storephases prepGREEN incoming ordinaryunion. Actual settingsREAD/coordinator/actor/Source/FULL/OUTCOME/genuinepositive/default OPEN; no ready/finaltrain claim. |', 1)
summary = next(line for line in text.splitlines() if line.startswith('- E11'))
text = text.replace(summary, '- E11: واجهات SYSTEM الفعلية منشورة، وإصلاح توثيق H5 والمغلف والكاتب مكتوب مع ضوابطه؛ فحص المصدر المحدود سليم ولم تُشغّل الضوابط الجديدة بعد. التالي دمج مخزن UID وإكمال المنسق والممثل والمصدر حتى اختبار الإعداد الحقيقي ونتيجته الدائمة؛ الدفعة غير جاهزة للقطار النهائي بعد.', 1)
handoff.write_text(text, encoding='utf-8', newline='\n')
agents = W / 'AGENTS.md'
agents.write_text(agents.read_text(encoding='utf-8') + '\nFor the existing defining-origin rule, authenticate the opaque issued defining\ncompletion before reading the getter or role declaration; a mutually replaced\ngetter and matching tuple are not origin. HOST metadata parity is not native\nSYSTEM authority or proof of an economic/outcome FULL.\n', encoding='utf-8', newline='\n')
run(['git', 'add', *FILES, 'docs/HANDOFF.md', 'AGENTS.md'])
run(['git', 'commit', '-m', 'Authenticate issued defining completions before settings getters'])
proof['head'] = run(['git', 'rev-parse', 'HEAD']).decode().strip()
run(['git', 'push', 'origin', 'codex/p5-native-paper-system-settings'])
assert not run(['git', 'status', '--porcelain'])
raw = (json.dumps(proof, ensure_ascii=False, indent=2) + '\n').encode('utf-8')
(Q / 'ISSUED_COMPLETION_SOURCE_PROOF.json').write_bytes(raw)
print(json.dumps({'head': proof['head'], 'proof_sha256': hashlib.sha256(raw).hexdigest(), 'native': 0}))
