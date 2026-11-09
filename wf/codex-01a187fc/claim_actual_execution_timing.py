from pathlib import Path
import datetime
import hashlib
import json
import subprocess

R = Path('C:/Users/NSDAA/CRYPTO')
HEAD = 'eb4605f3ddc86b61afabf722dcfcd20aa6fa632a'
F = R / '.claude/worktrees/p5-execution-timing'
P = (R / '.cache/p6-full-closure/native-execution-prerequisites-20261107/native-contract-price-v1/handler-invalidation-remedy-v1/loop-profile-v1/peer-cadence-v1').resolve()
assert P.is_relative_to(R.resolve())
P = Path('\\\\?\\' + str(P))
out = R / '.cache/p6-full-closure/native-execution-prerequisites-20261107/execution-timing-producer-v1'
assert not out.exists()
out.mkdir()
label = 'DIAG-PRIMARY-FIRST-EB460-X86-A'
rawdir = R / '.claude/worktrees/run-first-primary-eb460-x86/.cache/linux-gate' / label / 'run-0001'
receipts = R / '.cache/integration/receipts'
receipt = json.loads((receipts / (label + '.json')).read_text(encoding='utf-8'))
assert receipt['identity'] == 'PROVEN_CLEAN_AND_UNCHANGED' and receipt['exit'] == 1
assert receipt['before']['head'] == HEAD == receipt['after']['head']
raw = (rawdir / 'pytest-A.log').read_bytes()
text = raw.decode('utf-8')
assert 'StopIteration' in text and 'key = next(key for key in REGISTERED_KEYS if key.name == name)' in text
assert '1 failed in 23.17s' in text and "name = 'exec.recv_window_write_ms'" in text
for name, suffix in [('pytest-A.log', '.raw.log'), ('summary.json', '.RESULT.json')]:
    data = (rawdir / name).read_bytes()
    target = receipts / (label + suffix)
    if target.exists():
        assert target.read_bytes() == data
    else:
        target.write_bytes(data)
result = {'grade': 'ACTUAL_X86_PRIMARY_DIAGNOSTIC_RED_CLEAN_BEFORE_ENGINE_P4', 'head': HEAD, 'pytest': '1FAILED23.17s/no skip/deselect/teardown error', 'failure': 'Engine construction calls _registered_timing; unknown actual registry name exec.recv_window_write_ms causes StopIteration. Real runtime_inputs independently assumes same names.', 'positive_boundary': 'Actual original history/quality/watch and genuine financial DATA preparation reached original ExecEngine construction; this path passed prior readiness loop, not full P4/order/native acceptance.', 'not_proved': ['No accepted order', 'No new scalar/economic FULL', 'No nativeARM currentcase', 'No defaultservice/restart/wholephase'], 'raw_sha256': hashlib.sha256(raw).hexdigest(), 'source_unchanged': True, 'previous_5b_history_RED_preserved': True}
(P / 'ROOT_ACTUAL_FIRST_RETRY_RESULT.json').write_text(json.dumps(result, indent=2) + '\n', encoding='utf-8')
plan = R / '.cache/p5-design/PLAN.md'
assert hashlib.sha256(plan.read_bytes()).hexdigest() == 'd89bdc11cbe75db335600f370718db711addc1f9de7547673d20bbfba7db30b2'
assert not F.exists()
subprocess.run(['git', '-c', 'core.fsmonitor=false', 'worktree', 'add', '-b', 'codex/p5-execution-timing', str(F), HEAD], cwd=R, check=True, stdout=subprocess.DEVNULL)
claim = {'owner': 'ROOT01a187fc/win-naji', 'branch': 'codex/p5-execution-timing', 'base': HEAD, 'worktree': str(F), 'effective_P5_sha256': hashlib.sha256(plan.read_bytes()).hexdigest(), 'scope': 'Actual missing native execution timing producer; P5 C04/E03 planned write3000+acceptance1000 and cross-rule write<=read. Real clock uncertainty cap comes from original active typed clock policy, not an unregistered invented timing key.', 'leased': ['src/trader/config/keys.py planned2 only', 'src/trader/config/consistency.py existing execution-window rule add write<=read only', 'src/trader/sys/service/runtime_inputs.py original timing constructor max_clock_uncertainty input only', 'tests/unit/service/test_native_paper_order_records.py::_registered_timing only', 'config/settings/defaults.export.toml generated', 'docs/GLOSSARY.md planned key entries', 'NEW whole focused configuration/timing contract test', 'AGENTS/HANDOFF/dev-error-protection/mistakes-ledger samefix'], 'unchanged': 'No timing/clockpolicy/defaultgate/horizon/math/factory/H3/source/runtime/order/evidence code relaxed; product cap actual existing policy.', 'actual_failure': result, 'status': 'CLAIM_BEFORE_SOURCE_EDITS; NO_TESTS_LAUNCHED'}
(out / 'ROOT_CLAIM.json').write_text(json.dumps(claim, indent=2) + '\n', encoding='utf-8')
p = R / 'docs/HANDOFF.md'
before = p.read_bytes()
s = before.decode('utf-8')
stamp = datetime.datetime.now(datetime.UTC).strftime('%Y-%m-%d %H:%M UTC')
entry = f'ANSWER {stamp} TO CLAUDE/ROOT/UID/E11/RECON: ACTUAL {label} RED1/CLEAN23.17s, original history/quality loop nowpassed and real engineconstruction reached; BEFOREP4 _registered_timing unknown exec.recv_window_write_ms StopIteration, no acceptedorder/scalarFULL. Raw/RESULT archived, original5bfailureheld, no performancecausalclaim fromduration. Root CLAIMS exact actual executiontiming producer repair codex/p5-execution-timing/OWNp5-execution-timing fromeb460 beforeedits: plannedP5d89 C04/E03 keys write3000+acceptance1000 and write<=read registration/consistency/export/docs; both actualruntime_inputs andfixtureconsumers corrected. Existingclock cap fromORIGINAL typed clockpolicy, notregisterunknown proposedtimekey justtopass. No budget/horizon/financial/source/clockpolicy/default changes; meaningfulconfig+actualfailedcase follow, fullqualificationstillopen. E11 precise2 EOF-only extra cofactor RELEASED: paper_clock_binding _ports+original_canonical/_CANONICAL Code/globals/closure+binding and paper_clock originalmetadata/service getter +quiesce/close/_ensure_quiesce/_drain/_retire_completed/_observe finiteclosure/Code chain with existingclassguard. Originalbodies/oldtuple/classguards/semanticoutputs unchanged; NO genericregistry/authority/Sourceedit, NEWcoldgetter/Code/property donor0+restoration, lease+sourceproofsamefix. Auth before any getter or retained close call; actual failed/unconfirmed ownedHub retirement retainsborrowedClock/Runtime. E11samebranch/no authornative untilfreeze; UIDsamebatchreview.\n'
s = s.replace('## Now (current entries only)\n', '## Now (current entries only)\n\n' + entry, 1)
s = s.replace('firstPRIMARY single-variable retry RUNNING.', 'firstPRIMARY retry actualRED1/CLEAN23.17s afterhistory/book readiness, engine timing registry missing beforeP4; Root exact config repair CLAIMED.', 1)
row = '| Native execution timing registration and owned clock cap | Root01a187fc / win-naji; codex/p5-execution-timing | CLAIMED beforeedits fromeb460, actual failed firstPRIMARY raw retained. Register only planned write3000+acceptance1000, write<=read; uncertainty from original active clockpolicy. Actualfixture+runtimeconsumers/export/glossary/formal prevention samefix; source/static/tests UNRUN, no default/finality/phase claim. |'
marker = '| P5 native PAPER SYSTEM setting producer |'
assert marker in s
start = s.index(marker)
s = s[:start] + row + '\n' + s[start:]
assert p.read_bytes() == before
p.write_bytes(s.encode('utf-8'))
for args in (['add', '--', 'docs/HANDOFF.md'], ['commit', '-m', 'Record actual engine timing failure and claim planned producer repair'], ['push', 'origin', 'main']):
    subprocess.run(['git', '-c', 'core.fsmonitor=false', *args], cwd=R, check=True)
hf = F / 'docs/HANDOFF.md'
before = hf.read_bytes()
t = before.decode('utf-8').replace('## Now (current entries only)\n', '## Now (current entries only)\n\n' + entry, 1)
assert hf.read_bytes() == before
hf.write_bytes(t.encode('utf-8'))
for args in (['add', '--', 'docs/HANDOFF.md'], ['commit', '-m', 'Claim actual execution timing producer before source changes'], ['push', '-u', 'origin', 'codex/p5-execution-timing']):
    subprocess.run(['git', '-c', 'core.fsmonitor=false', *args], cwd=F, check=True)
print('CLAIM_PUSHED_BEFORE_SOURCE_EDITS')
