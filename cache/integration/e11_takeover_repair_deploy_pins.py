import ast
import hashlib
import json
import re
import subprocess
from datetime import datetime, timezone
from pathlib import Path

R = Path('C:/Users/NSDAA/CRYPTO')
W = R / '.claude/worktrees/p5-native-query-publication'
Q = R / '.cache/p6-full-closure/native-execution-prerequisites-20261107/native-query-publication-producer-v1/predispatch-context-v1/hot-owner-causal-v1/pregate-remedy-v1'
BEFORE = 'a27d57e9287cf2d96a00305bc1589dabf7018209'
FILES = ('tests/unit/deploy/test_brain_clock_daemon_relay.py', 'tests/unit/deploy/test_brain_status_cancel_native.py')
TARGETS = ('brain_spawn_helper.py', 'brain_root_policy.py', 'brain_account_homes.py')

def git(*args: str) -> bytes:
    return subprocess.check_output(['git', *args], cwd=W)

def sha(raw: bytes) -> str:
    return hashlib.sha256(raw).hexdigest()

assert git('rev-parse', 'HEAD').decode().strip() == BEFORE
assert not git('status', '--porcelain').strip()
out = Q / 'DEPLOY_PINS_SOURCE_PROOF.json'
assert not out.exists()
claim = json.loads((Q / 'CLAIM_BEFORE_EDITS.json').read_text(encoding='utf-8'))
account = 'tests/unit/store/test_account_seed.py'
assert sha((W / account).read_bytes()) == claim['original_sha256'][account]
changes = []
for path in FILES:
    p = W / path
    raw = p.read_bytes()
    assert sha(raw) == claim['original_sha256'][path]
    (Q / (p.name + '.original-bytes')).write_bytes(raw)
    body = raw.decode('utf-8')
    parsed = ast.parse(body)
    pins = next(n.value for n in parsed.body if isinstance(n, ast.Assign) and any(isinstance(t, ast.Name) and t.id == '_PINS' for t in n.targets))
    previous = ast.literal_eval(pins)
    assert set(TARGETS) <= set(previous)
    # Qualify all retained table entries; only the six measured entries may differ.
    actual = {name: sha((W / 'deploy/router' / name).read_bytes()) for name in previous}
    assert {name for name in previous if previous[name] != actual[name]} == set(TARGETS)
    updated = body
    for name in TARGETS:
        pattern = re.compile(r'(?P<prefix>"' + re.escape(name) + r'": ")[0-9a-f]{64}(?P<suffix>")')
        assert len(pattern.findall(updated)) == 1
        updated = pattern.sub(lambda m: m.group('prefix') + actual[name] + m.group('suffix'), updated)
        changes.append({'file': path, 'target': 'deploy/router/' + name, 'old': previous[name], 'actual_sha256': actual[name]})
    inverse = updated
    for name in TARGETS:
        assert inverse.count(actual[name]) == 1
        inverse = inverse.replace(actual[name], previous[name], 1)
    assert ast.dump(ast.parse(inverse)) == ast.dump(parsed)
    ast.parse(updated)
    assert p.read_bytes() == raw
    p.write_text(updated, encoding='utf-8', newline='\n')
checks = []
for args in (['ruff.exe', 'check', *FILES], ['ruff.exe', 'format', '--check', *FILES], ['mypy.exe', '--strict', *FILES]):
    command = [str(R / '.venv/Scripts' / args[0]), *args[1:]]
    completed = subprocess.run(command, cwd=W, capture_output=True, text=True, encoding='utf-8', errors='replace')
    checks.append({'argv': command, 'exit': completed.returncode, 'output': completed.stdout + completed.stderr})
    (Q / 'DEPLOY_PINS_STATICS.json').write_text(json.dumps(checks, indent=2) + '\n', encoding='utf-8')
    if completed.returncode:
        raise SystemExit(completed.returncode)
assert sha((W / account).read_bytes()) == claim['original_sha256'][account]
products = ('src/trader/sys/service/runtime_inputs.py', 'src/trader/sys/service/order_records.py', 'src/trader/store/repos/order_machine.py')
for path in products:
    assert (W / path).read_bytes() == git('show', 'c0fa62e934fc4faffa5d15348bb4ad22cf7010e1:' + path)
assert sha((W / 'tests/unit/service/test_runtime_inputs.py').read_bytes()) == 'af52f2ebaad9835a5ceea6b0ec7f6249da7024edd58b2971b1e6a0e1c76198f7'
record = {'status': 'SIX_MEASURED_LITERAL_PIN_REPAIRS_STATIC_GREEN_NATIVE_UNRUN_ACCOUNT_FIXTURE_HOLD', 'base': BEFORE, 'cause': 'Original exact7 pregateRED8335/ORIGINAL_SOURCE_PREGATE_RED.json plus actual current committed script SHA mismatch; no guessed body or budget fix.', 'changes': changes, 'unchanged': 'Both entire deploy test ASTs exact after inverse six literal SHA replacements; all other _PINS entries match actual scripts; no product code/assertion/native fixture behavior changed.', 'account_seed': 'UNTOUCHED, actual source hash preserved; active ClaudePR151/152 ownership discovered and Root STOP supersedes earlier release pending explicit Claude hunk release. No source-ready claim.', 'source_sha256': {path: sha((W / path).read_bytes()) for path in FILES}, 'statics': 'Ruff check/format and strict mypy2 GREEN', 'native': 'UNRUN; original actual SystemClock20k heldWriter causal test unchanged af52 and product3 c0fa unchanged. No hot getter remedy before measured actual causal run.', 'next': 'Clean WIP commit then DEFAULT current-main pregate; preserve remainingRED if active-owner account fixture not yet released. No native/full acceptance until Root coordination and required all-owner affected receipts.'}
out.write_text(json.dumps(record, indent=2) + '\n', encoding='utf-8')
p = W / 'docs/HANDOFF.md'
old = p.read_bytes()
lines = old.decode('utf-8').splitlines()
state = ('e11_takeover SAMEtask; six measured literal pins repaired ONLY in two released deploy test tables to actual branch scripts. Ruff/check/format/strictmypy2 GREEN; inverse wholeAST exact/all otherpinsheld, product3 c0fa and causaltestaf52 unchanged/nativeUNRUN. Original7 pregateRED8335 retained. Account_seed actualStore fixture is UNTOUCHED/HOLD: openPR151/152 Claude ownership found; Root STOP supersedes earlier supplemental release, waiting explicit Claude hunk release/no assumed override. No source-ready/native/merge. Evidence hot-owner-causal-v1/pregate-remedy-v1/DEPLOY_PINS_SOURCE_PROOF.json. Next clean WIPcommit ->DEFAULT currentmain pregate, preserve current arityRED until authorized exact actual-position-row fixture repair; printed all-owner leg before Root coordinated causal/gates. Hot getter remains original/UNFIXED pending actual cause; fullQUERY/ABSENT/PAPER/5/6OPEN.')
for prefix in ('- **ROOT/E11 native QUERY producer CURRENT:**', '| Native QUERY order/fill pending producer |'):
    hits = [i for i, line in enumerate(lines) if line.startswith(prefix)]
    assert len(hits) == 1
    lines[hits[0]] = prefix + ' ' + state if prefix.startswith('-') else prefix + ' e11_takeover / Root coordinator / P6 consumer / win-naji | ' + state + ' |'
prefix = '- سُلّمت لكوديكس ثلاثة ملفات اختبار محددة لإصلاح فحص التجهيز المثبت:'
hits = [i for i, line in enumerate(lines) if line.startswith(prefix)]
assert len(hits) == 1
lines[hits[0]] = '- صُلّحت بصمات الاختبار الست فقط، وفحص التنسيق والأنواع ناجح. ملف اختبار الحساب لم يتغير؛ ظهر أنه عند كلاودي فطلب المنسق تسليم الجزء المحدد أولًا. كود المنتج واختبار سبب تعليق الكاتب ما زالا محفوظين دون تشغيل فعلي.'
stamp = datetime.now(timezone.utc).strftime('%Y-%m-%d %H:%M UTC')
lines.insert(lines.index('## Now') + 2, 'ANSWER ' + stamp + ' TO ROOT/CLAUDE: Six measured deploy pin literals corrected under released2-file scope; actual account_seed UNTOUCHED, Root STOP/ClaudePR151+152 pending explicit hunk release. Statics2GREEN only; no native/source-ready/getter remedy.')
assert p.read_bytes() == old
p.write_text('\n'.join(lines) + '\n', encoding='utf-8', newline='\n')
for args in (['git', 'diff', '--check'], ['git', 'add', '--', *FILES, 'docs/HANDOFF.md'], ['git', 'commit', '-m', 'test: repair six measured stale deployment source pins'], ['git', 'push', 'origin', 'codex/p5-native-query-publication']):
    subprocess.run(args, cwd=W, check=True)
head = git('rev-parse', 'HEAD').decode().strip()
(Q / 'DEPLOY_PINS_SOURCE_COMMIT.json').write_text(json.dumps({'head': head, 'proof_sha256': sha(out.read_bytes()), 'source_sha256': record['source_sha256'], 'native': 'UNRUN', 'account_fixture': 'HOLD_UNCHANGED'}, indent=2) + '\n', encoding='utf-8')
print('SOURCE', head)
print('PROOF', sha(out.read_bytes()))
