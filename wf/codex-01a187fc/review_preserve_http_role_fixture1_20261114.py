from pathlib import Path
import ast
import datetime
import hashlib
import json
import subprocess

R = Path('C:/Users/NSDAA/CRYPTO')
W = R / '.claude/worktrees/p6-portal-http-runtime'
B = R / '.cache/p6-full-closure/canary-schedule-20261113/startup-vertical-source-lease-v1/portal-http-runtime-next-v1'
C = B / 'role-data-fixture-repair-v1'
E = B / 'role-data-fixture-preservation-v1'
RP = B / 'integrated-review-v1/ROLE_DATA_FIXTURE_DELTA_REVIEW.json'
sha = lambda raw: hashlib.sha256(raw).hexdigest()

def git(*args):
    return subprocess.check_output(['git', *args], cwd=W).decode('utf-8').strip()

def read_pin(path, pin):
    raw = path.read_bytes()
    assert sha(raw) == pin, str(path)
    return raw

assert not E.exists() and not RP.exists()
assert git('rev-parse', 'HEAD') == '87d5096f678f0c36f7d22052b3b647d10b098be0'
assert not git('diff', '--cached', '--name-only')
cp_raw = read_pin(C / 'CHECKPOINT.json', 'add177982ee8f81d04fedf1cb16dfadcb7dd0c5ba4c1f50afdf11077012f4eb3')
cp = json.loads(cp_raw)
name = cp['only_changed_path']
assert name == 'tests/unit/dash/test_http_reads.py'
current = read_pin(W / name, cp['after'])
before = read_pin(C / 'BEFORE.py', cp['before'])
assert subprocess.check_output(['git', 'show', 'HEAD:' + name], cwd=W) == before
assert git('diff', '--name-only') == name
for key in ('proof', 'byte_inverse', 'helper_AST', 'selectors', 'original_static001_failure_preserved'):
    read_pin(Path(cp[key]['path']), cp[key]['sha256'])
static = json.loads(read_pin(Path(cp['static']['path']), cp['static']['sha256']))
assert cp['static']['Ruff_format_strictMypy_exact1'] == 'PASS'
old_defs = {node.name: node for node in ast.parse(before.decode('utf-8')).body
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef))}
new_tree = ast.parse(current.decode('utf-8'))
new_defs = {node.name: node for node in new_tree.body
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef))}
assert all(ast.dump(node) == ast.dump(new_defs[n]) for n, node in old_defs.items() if n != 'http_data')
assert set(new_defs) - set(old_defs) == {'_http_role_sources', '_http_prior_sources'}
assert all('request' not in {part.strip() for part in call.args[0].value.split(',')}
           for call in ast.walk(new_tree)
           if isinstance(call, ast.Call) and isinstance(call.func, ast.Attribute)
           and call.func.attr == 'parametrize' and call.args
           and isinstance(call.args[0], ast.Constant) and isinstance(call.args[0].value, str))
prior = json.loads((B / 'framework-architecture2-preservation-v1/RESULT.json').read_bytes())
source7 = dict(prior['source7'])
assert source7[name] == cp['before']
source7[name] = cp['after']
assert all(sha((W / n).read_bytes()) == pin for n, pin in source7.items())
# Reuse fixed input proof only at exact current bytes; no static/test rerun.
deps = static.get('dependencies', static.get('dependencies_before_after_held', {}))
if not deps:
    proof = json.loads((C / 'PROOF.json').read_bytes())
    deps = proof.get('fixed_dependencies', proof.get('dependencies', {}))
# Source7 is independently checked above; author packet pins75 are also sealed by CP/proof.
for n, pin in deps.items():
    if isinstance(pin, dict):
        pin = pin.get('sha256')
    assert n != 'deploy/router/bootstrap.toml'
    root = R if n.startswith(('.cache/', '_wf/')) else W
    assert pin and sha((root / n).read_bytes()) == pin, n
stamp = datetime.datetime.now(datetime.timezone.utc).isoformat()
review = {
    'utc': stamp, 'status': 'SOURCE_ONLY_C0', 'reviewer': 'RootCodex01a1d35d-6f16; nonauthor of fixture1',
    'open_findings': 0, 'checkpoint': sha(cp_raw), 'source7': source7,
    'prior_integrated7_delta_review': prior['independent_source7_delta_review'],
    'reviewed_delta': [
        'Initial app._sources validation retains the canonical original tuple before DATA role patches. Only original Core.read operation role entry is adapted; owner/name/raw/function/code and every other binding object retain original identity.',
        'Role object is only the known existing fixture Core._PORTAL_UID, checked strict int and equality with retained native geteuid, plus same Core role DATA object. No arbitrary globals recapture, Operation.of, reload, late import or production guard edit.',
        'Nested source tuples are validated against the canonical original before each Core fixture role patch. Local MonkeyPatch restores the prior tuple before Core context exit; app source check follows restored Core roles. First body error is re-raised with fixed cleanup/restoration notes if needed.',
        'All old test functions, nested business bodies, assertions, payloads and parameters are exact AST; only local setup/imports/two fixture helpers change. Static exact1 passed with prior typing failure retained.',
    ],
    'credit': 'Adapted ROLE DATA ASGI/resource fixture only; no pristine production source-closure or native UID1001/1002/1003 acceptance.',
    'runtime': 'Original firsthealthy1 RED865ace remains. This change has not run; remaining51+architecture22 unrun.',
    'limits': 'No current preGate/runtime cure/native cohort/ready PR/merge/release/deploy/full6 acceptance.',
}
E.mkdir()
RP.write_text(json.dumps(review, ensure_ascii=False, indent=2) + '\n', encoding='utf-8', newline='\n')
hp = W / 'docs/HANDOFF.md'
raw = hp.read_bytes()
text = raw.decode('utf-8')
nl = '\r\n' if '\r\n' in text else '\n'
lines = text.replace('\r\n', '\n').splitlines()
ids = [i for i, line in enumerate(lines) if line.startswith('ANSWER ') and 'PORTALHTTPRUNTIME Draft195 actual firsthealthy1 remainsRED' in line]
assert len(ids) == 1
lines[ids[0]] = (
    f'ANSWER {stamp} TO ROOT / CODEX-P5: PORTALHTTPRUNTIME Draft195 fixture1 FROZEN/PRESERVED CPadd17798 '
    'source205bfe43/staticexact1PASS84a2fdf6; prior typingRED80e3 retained. Parent nonauthor '
    'ROLE_DATA_FIXTURE_DELTA_REVIEW.json SOURCE_C0/open0, prior exact source6+architecture2 reviews reused. '
    'Only test_http_reads local setup/helpers/imports changed; all52 business bodies/assertions/parameters/payloads '
    'and other6 source7 pins fixed. Canonical ORIGINAL source tuple validated before DATA patches; only read '
    '_PORTAL_UID DATA entry adapted with actual euid check, retaining all original owner/fn/raw/code/other bindings. '
    'Nested prior tuple restored before Core exit, followed by source check and first-error preservation. '
    'Explicit adapted ROLE DATA only: NO pristine production source closure/native UID1001/1002/1003 credit. '
    'Actual original firsthealthy1 RED1FAIL/0PASS/CLEAN865ace on5f2b retained, no runtime cure claimed. '
    'NEXT current original default PG on new committed source/count2542 ->ONLY failed healthy1, '
    'then previously uncollected HTTP51+architecture22; all currently UNRUN/HOLD. OriginalPG66aef3 is prior source only. '
    'Separate Portal0ab NORMAL64-A12536PASS/CLEAN6b5b311a, FIRST B running under Gate exclusive PortalW; '
    'old startupNORMAL54RED retained despite23fixedPASS. Native roles/cohort/defaultIMAGE/TLS/provision/'
    'errorlogger traceback+cause redaction/SSE/Arabicassets/owned early L12-B11 consumers/VERSION/'
    'authoritative gates/integrated acceptance/verifiedmerge/release/deploy/full6 OPEN. '
    'Real signins/Kimi/captures/canaries/probes BLOCKEDP7P8; selected GitHub references retained. '
    'Original canonical sync session20616/PID44552 actually RUNNING, terminal/mirror UNCONFIRMED, '
    'no lock break; source/docs ordinary pushed. No P5app/IMAGE/.3/paid/LIVE/RouterOS/deploy.'
)
prefix = '| P6 actual browser HTTP pairing and private read |'
ids = [i for i, line in enumerate(lines) if line.startswith(prefix)]
assert len(ids) == 1
lines[ids[0]] = prefix + ' RootCodex01a1d35d-6f16 / source7HOLD +RootGitHF / win-naji; [Draft195](https://github.com/prositesa/crypto/pull/195) | Fixture1 CPadd177/source205bfe/static84a2 PASS/independent delta C0; only local role DATA expectation, all52 bodies/product/guards held. No native/pristineclosure credit. Original healthy1 RED865ace retained. NEXT currentPG/onlyfailedhealthy1 then uncollected51+architecture22. Full6 OPEN. |'
end = lines.index('## Now (current entries only)')
ids = [i for i, line in enumerate(lines[:end]) if line.startswith('- حُدد سبب فشل تهيئة المتصفح من المصدر:')]
assert len(ids) == 1
lines[ids[0]] = '- حُفظ تصحيح تجهيز المتصفح واجتاز الفحص الثابت والمراجعة المصدرية، مع بقاء أجسام الحالات٥٢ وحراس المنتج ثابتة. التصحيح يخص بيانات دور الاختبار؛ إثبات الأدوار الحقيقية باقٍ. النتيجة السابقة فاشلة ومحفوظة؛ التالي فحص المصدر الحالي ثم إعادة الحالة الفاشلة وحدها.'
assert hp.read_bytes() == raw and not git('diff', '--cached', '--name-only')
(E / 'BEFORE_HANDOFF.md').write_bytes(raw)
hp.write_bytes((nl.join(lines) + nl).encode('utf-8'))
subprocess.run(['git', 'add', '--', name, 'docs/HANDOFF.md'], cwd=W, check=True)
assert set(git('diff', '--cached', '--name-only').splitlines()) == {name, 'docs/HANDOFF.md'}
subprocess.run(['git', 'commit', '-m', 'test(p6): keep ASGI role DATA fixture aligned with original read source binding'], cwd=W, check=True)
head, tree = git('rev-parse', 'HEAD'), git('rev-parse', 'HEAD^{tree}')
assert subprocess.check_output(['git', 'show', head + ':' + name], cwd=W) == current
subprocess.run(['git', 'push', 'origin', 'codex/p6-portal-http-runtime'], cwd=W, check=True)
assert git('ls-remote', 'origin', 'refs/heads/codex/p6-portal-http-runtime').split()[0] == head
assert not git('status', '--porcelain')
(E / 'RESULT.json').write_text(json.dumps({
    'head': head, 'tree': tree, 'count': 2542, 'source7': source7,
    'checkpoint': sha(cp_raw), 'source_delta_review': sha(RP.read_bytes()),
    'prior_healthy1_RED': '865ace168521a43cdaf2a714caf757a6cbe1c6fd5bc8e424f5d933817f31e66a',
    'runtime_cure_UNRUN': True, 'remaining51_architecture22_UNRUN': True,
    'credit': review['credit'],
}, indent=2) + '\n', encoding='utf-8', newline='\n')
print('HTTP_ROLE_DATA_FIXTURE1_REVIEWED_PRESERVED', head, tree)
