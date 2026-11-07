import ast
import hashlib
import json
import subprocess
from datetime import datetime, timezone
from pathlib import Path

R = Path('C:/Users/NSDAA/CRYPTO')
W = R / '.claude/worktrees/p5-native-query-publication'
Q = R / '.cache/p6-full-closure/native-execution-prerequisites-20261107/native-query-publication-producer-v1/predispatch-context-v1/hot-owner-causal-v1/pregate-remedy-v1'
BASE = '2e5bc762cceac8aa31be1496ee41d28fd802009b'
OLD_DECIDERS = '6a217613c8f3e212a9d10ab005da95a42b156436f14e6946bc025c35f1ff7cea'
OLD_SUPERVISOR = 'c799874b734d84b96604ac82fa98d6e9b66acc3aba2d7ef13571edea938818f7'
DECIDERS = '2a1aa0e138e839eb52856717dd4fa5774e5dd561755e700360b61e6405cbff58'
SUPERVISOR = '66c98e2c5b6f1defdb35925070a2c866aa86065033b30127425d09dd48784db5'
EDITS = {'src/trader_domain/brain_specs.py': (OLD_DECIDERS, DECIDERS), 'tests/unit/brain/test_specs.py': (OLD_DECIDERS, DECIDERS), 'tests/unit/deploy/test_brain_clock_daemon_relay.py': (OLD_SUPERVISOR, SUPERVISOR)}
ACCOUNT = 'tests/unit/store/test_account_seed.py'
FILES = (*EDITS, ACCOUNT)

def git(*args: str) -> bytes:
    return subprocess.check_output(['git', *args], cwd=W)

def sha(raw: bytes) -> str:
    return hashlib.sha256(raw).hexdigest()

def publish_handoff(state: str, summary: str, answer: str) -> None:
    p = W / 'docs/HANDOFF.md'
    original = p.read_bytes()
    lines = original.decode('utf-8').splitlines()
    for prefix in ('- **ROOT/E11 native QUERY producer CURRENT:**', '| Native QUERY order/fill pending producer |'):
        hits = [i for i, line in enumerate(lines) if line.startswith(prefix)]
        assert len(hits) == 1
        lines[hits[0]] = prefix + ' ' + state if prefix.startswith('-') else prefix + ' e11_takeover / Root coordinator / P6 consumer / win-naji | ' + state + ' |'
    matches = [i for i, line in enumerate(lines) if line.startswith(('- صُلّحت بصمات الاختبار الست فقط،', '- قيد إصلاح ثلاث بصمات إضافية'))]
    assert len(matches) == 1
    lines[matches[0]] = summary
    stamp = datetime.now(timezone.utc).strftime('%Y-%m-%d %H:%M UTC')
    lines.insert(lines.index('## Now') + 2, 'ANSWER ' + stamp + ' TO ROOT/CLAUDE: ' + answer)
    assert p.read_bytes() == original
    p.write_text('\n'.join(lines) + '\n', encoding='utf-8', newline='\n')

assert git('rev-parse', 'HEAD').decode().strip() == BASE
assert not git('status', '--porcelain').strip()
out = Q / 'ADDITIONAL_LITERALS_SOURCE_PROOF.json'
assert not out.exists()
assert sha((W / 'src/trader_safebox/attestd/data/deciders.toml').read_bytes()) == DECIDERS
assert sha((W / 'deploy/router/supervisor.py').read_bytes()) == SUPERVISOR
before = {path: (W / path).read_bytes() for path in EDITS}
account_before = (W / ACCOUNT).read_bytes()
account_text = account_before.decode('utf-8')
account_import = 'from trader.store.repos.models import ExchangeCursorRow'
old_call = '        return execution_repository._ownership_history(writer, LIVE, clock, (), ())'
new_call = '''        positions = execution_repository._ownership_rows(
            writer,
            PositionRow,
            "SELECT book,venue_id,venue,symbol FROM position WHERE book=? "
            "ORDER BY venue_id,venue,symbol",
            LIVE,
            clock,
        )
        return execution_repository._ownership_history(writer, LIVE, clock, (), (), positions)'''
assert account_text.count(account_import) == 1 and account_text.count(old_call) == 1
account_fixed = account_text.replace(account_import, account_import + ', PositionRow', 1).replace(old_call, new_call, 1)
assert ast.dump(ast.parse(account_fixed.replace(account_import + ', PositionRow', account_import, 1).replace(new_call, old_call, 1))) == ast.dump(ast.parse(account_text))
production = ast.parse((W / 'src/trader/store/repos/execution.py').read_text(encoding='utf-8'))
position_query = next(n for n in ast.walk(production) if isinstance(n, ast.Assign) and any(isinstance(t, ast.Name) and t.id == 'positions' for t in n.targets) and isinstance(n.value, ast.Call) and isinstance(n.value.func, ast.Name) and n.value.func.id == '_ownership_rows')
fixture_query = next(n for n in ast.walk(ast.parse(account_fixed)) if isinstance(n, ast.Assign) and any(isinstance(t, ast.Name) and t.id == 'positions' for t in n.targets) and isinstance(n.value, ast.Call))
assert ast.literal_eval(fixture_query.value.args[2]) == ast.literal_eval(position_query.value.args[2])
for path, (old, _new) in EDITS.items():
    assert before[path].decode('utf-8').count(old) == 1
cause = {'state': 'MEASURED_EXACT_LITERAL_AND_SIGNATURE_CAUSES_BEFORE_FIX', 'source': BASE, 'scope': 'Root explicitly released three measured literal nodes; Claude explicit HANDOFF21:00 TO ROOT/E11 then released ONLY actual account fixture caller+PositionRow import+same original materialized-row query. Other algorithms/assertions/allowed policy unchanged.', 'original_default_pregate': {'path': str(Q / 'PRE_GATE_AFTER_SIX_PINS.log'), 'receipt_sha256': sha((Q / 'PRE_GATE_AFTER_SIX_PINS_RECEIPT.json').read_bytes())}, 'source_before_sha256': {**{p: sha(raw) for p, raw in before.items()}, ACCOUNT: sha(account_before)}, 'literal_changes': EDITS, 'actual_deciders': {'sha256': DECIDERS, 'qualification': 'Same actual task bytes exact Root reviewed foundation07681/PR48 data hash; no safebox data or MANIFEST edit'}, 'actual_supervisor_sha256': SUPERVISOR, 'account_seed': 'Exact callee requires positions sixth arg; caller has five. Original fixture writes seed/cursor JSON only, no materialized positions; reuse actual original _ownership_rows PositionRow query/book/Clock rather than fabricate empty/default rows. Claude exact hunk release received after ownership HOLD; no other hunk may change.', 'product3_c0fa_and_causal_af52': 'held unchanged, nativeUNRUN'}
(Q / 'ADDITIONAL_LITERAL_CLAIM_CAUSE.json').write_text(json.dumps(cause, indent=2) + '\n', encoding='utf-8')
publish_handoff('e11_takeover SAMEtask; CLAIM BEFORE supplemental3 literal edits PLUS actual account fixture precise hunk now explicitly RELEASED by Claude HANDOFF21:00 TO ROOT/E11 (supersedes ownershipHOLD). Current defaultpregate exact2e5 RED4/staticreceipt79d0: measured account_seed six-vs-five arg cause plus deciders constant/test and supervisor literal. Only PositionRow import and _cold_ownership_scan original _ownership_rows exact SQL/book/Clock result as sixth positions arg; other test/_history/assertions/bounds exact. Root released3 literal nodes; same-task deciders2a1 exact reviewed07681, supervisor66c98. Shared pin-table notice before edits; prior sixpins statics2GREEN retained. Product3 c0fa/causalaf52/getter/native unchanged. Next exact4file repair ->statics/cleanWIP ->DEFAULT currentmain pregate/printed allowner scope, no native/full until Root. Evidence ADDITIONAL_LITERAL_CLAIM_CAUSE.json; full5/6OPEN.', '- قيد إصلاح ثلاث بصمات إضافية والاستدعاء المحدد الذي سلّمه كلاودي صراحةً؛ سيُقرأ مدخل المراكز من الجدول الفعلي بالطريقة الأصلية. لا يوجد تغيير في منطق التنفيذ أو تشغيل فعلي.', 'CLAIM BEFORE exact3 supplemental literals+Claude explicitly released ONLY actual Store fixture helper/import/materialized-row query21:00; currentRED4/79d0 preserved. No other account test hunk, native/getter/source-ready change.')
for args in (['git', 'diff', '--check'], ['git', 'add', '--', 'docs/HANDOFF.md'], ['git', 'commit', '-m', 'docs: claim three measured provenance literal repairs'], ['git', 'push', 'origin', 'codex/p5-native-query-publication']):
    subprocess.run(args, cwd=W, check=True)
claim_head = git('rev-parse', 'HEAD').decode().strip()
for path, (old, new) in EDITS.items():
    p = W / path
    assert p.read_bytes() == before[path]
    text = before[path].decode('utf-8')
    repaired = text.replace(old, new, 1)
    assert ast.dump(ast.parse(repaired.replace(new, old, 1))) == ast.dump(ast.parse(text))
    ast.parse(repaired)
    p.write_text(repaired, encoding='utf-8', newline='\n')
assert (W / ACCOUNT).read_bytes() == account_before
(W / ACCOUNT).write_text(account_fixed, encoding='utf-8', newline='\n')
checks = []
for args in (['ruff.exe', 'check', *FILES], ['ruff.exe', 'format', '--check', *FILES], ['mypy.exe', '--strict', *FILES]):
    command = [str(R / '.venv/Scripts' / args[0]), *args[1:]]
    run = subprocess.run(command, cwd=W, capture_output=True, text=True, encoding='utf-8', errors='replace')
    checks.append({'argv': command, 'exit': run.returncode, 'output': run.stdout + run.stderr})
    (Q / 'ADDITIONAL_LITERALS_STATICS.json').write_text(json.dumps(checks, indent=2) + '\n', encoding='utf-8')
    if run.returncode:
        raise SystemExit(run.returncode)
assert ast.dump(ast.parse((W / ACCOUNT).read_text(encoding='utf-8').replace(account_import + ', PositionRow', account_import, 1).replace(new_call, old_call, 1))) == ast.dump(ast.parse(account_text))
for p in ('src/trader/sys/service/runtime_inputs.py', 'src/trader/sys/service/order_records.py', 'src/trader/store/repos/order_machine.py'):
    assert (W / p).read_bytes() == git('show', 'c0fa62e934fc4faffa5d15348bb4ad22cf7010e1:' + p)
assert sha((W / 'tests/unit/service/test_runtime_inputs.py').read_bytes()) == 'af52f2ebaad9835a5ceea6b0ec7f6249da7024edd58b2971b1e6a0e1c76198f7'
record = {**cause, 'state': 'MEASURED_INPUT_REPAIRS_STATIC_GREEN_NATIVE_UNRUN_DEFAULT_PREGATE_PENDING', 'claim_head': claim_head, 'source_after_sha256': {p: sha((W / p).read_bytes()) for p in FILES}, 'inverse': 'Whole three literal modules AST exact after reversing only three SHA values; entire account fixture module AST exact after inverse of only PositionRow import/original actual materialized-row query+sixth argument. Original _history/test assertions/bounds unchanged; no product3/allowed policy change.', 'statics': 'Ruff/check/format/strictmypy4GREEN', 'next': 'Clean default current-main pregate and printed all-owner affected scope; original-source causal native command awaits Root dispatch, no native/full acceptance.'}
out.write_text(json.dumps(record, indent=2) + '\n', encoding='utf-8')
publish_handoff('e11_takeover SAMEtask; all9 measured provenance literals repaired (six2e5 +only deciders constant/test/supervisor literal) AND Claude explicitly released account fixture _cold_ownership_scan now supplies actual original materialized PositionRow reader result as required sixth arg. Extra4 Ruff/check/format/strictmypyGREEN; inverse wholeAST proof preserves every other algorithm/assertion/bound/_history. Actualdeciders2a1 exact reviewed07681 and supervisor66c98; no SafeBox data/manifest/policy edit. Original7RED8335 and defaultRED4/static79d0 retained historical; clean DEFAULT current-main pregate/printed affected scope stillPENDING, no readiness. Product3 c0fa and realClock20k heldWriter causalaf52 unchanged/nativeUNRUN; no getter fix before measured actual cause. Evidence pregate-remedy-v1/ADDITIONAL_LITERALS_SOURCE_PROOF.json. Next cleancommit/defaultpregate ->Root coordinated original-source causal command only, required allowner/gates/train acceptance separate. No native/full/merge/phase claim; full5/6OPEN.', '- صُلّحت البصمات التسع والاستدعاء المحدد بعد تسليم كلاودي؛ الاختبار يقرأ المراكز الفعلية بالطريقة الأصلية، وفحوص التنسيق والأنواع ناجحة. فحص التجهيز الافتراضي والتشغيل السببي باقيان تحت التنسيق، وكود التنفيذ لم يتغير.', 'Supplemental3 measured literals and exact Claude-released fixture helper/import fixed/statics4GREEN only; actual source inputs/proofheld. Current defaultpregate pending; originalREDs retained, no native/getter/ready claim.')
for args in (['git', 'diff', '--check'], ['git', 'add', '--', *FILES, 'docs/HANDOFF.md'], ['git', 'commit', '-m', 'fix: repair measured provenance pins and ownership fixture input'], ['git', 'push', 'origin', 'codex/p5-native-query-publication']):
    subprocess.run(args, cwd=W, check=True)
head = git('rev-parse', 'HEAD').decode().strip()
(Q / 'ADDITIONAL_LITERALS_SOURCE_COMMIT.json').write_text(json.dumps({'head': head, 'proof_sha256': sha(out.read_bytes()), 'native': 'UNRUN', 'account_fixture': 'CLAUDE_RELEASED_EXACT_HUNK_REPAIRED'}, indent=2) + '\n', encoding='utf-8')
print('SOURCE', head)
print('PROOF', sha(out.read_bytes()))
