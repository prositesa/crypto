"""Preserve held observer1 and only its claimed existing SafeBox FILE digest."""
from pathlib import Path
from datetime import datetime, timezone
import copy
import hashlib
import json
import os
import stat
import subprocess
import tomllib

R = Path('C:/Users/NSDAA/CRYPTO')
W = R / '.claude/worktrees/p6-current-status-startup'
B = R / '.cache/p6-full-closure/canary-schedule-20261113/startup-vertical-source-lease-v1'
F = B / 'root-safebox-fixture1-qualification-v1/unconfirmed2/observation-source-v1'
E = B / 'root-manifest-rpc-observation-v1'
NAME = 'tests/safebox/attestd/test_current_status_native_execution.py'
MF = 'src/trader_safebox/data/MANIFEST.toml'
OLD = 'df3aaae28884f397fd7dd30848e0ddf1792303b35036d7731f7ad6d366a597cd'
NEW = '1ec76fa014308d637ef881fa93338b68d10a943514ba1dc4916d2ba717cd8e33'
HEAD = '6df26acffb2c2bc5a9985853915376a68a87b7f8'
PROTECTED = 'deploy/router/bootstrap.toml'
sha = lambda raw: hashlib.sha256(raw).hexdigest()
env = dict(os.environ, GIT_OPTIONAL_LOCKS='0')
def git(*args):
    return subprocess.check_output(['git', '-c', 'core.fsmonitor=false', *args], cwd=W, env=env)
assert git('rev-parse', 'HEAD').decode().strip() == HEAD
assert git('branch', '--show-current').decode().strip() == 'codex/p6-current-status-startup'
assert set(git('diff', '--name-only').decode('utf-8').splitlines()) == {NAME}
assert not git('diff', '--cached', '--name-only').strip()
names = [row.split(b'\t', 1)[1].decode('utf-8') for row in git('ls-tree', '-r', '-z', 'HEAD').split(b'\0') if row]
assert len(names) == 2513 and PROTECTED not in names
assert sha((W / 'docs/spec/readme-answers.md').read_bytes()) == '2b73d03415792ea820ba78bce760670c613b1d5f2e96fd3010482438cc49e2b9'
assert sha((B / 'answers-reconciliation-v2/QUALIFICATION.json').read_bytes()) == 'd4cce6873a5d7d48bf9426a8288527439171bf2c05506e31aaab05aeb2fc02fb'
claim = B / 'root-safebox-fixture1-qualification-v1/unconfirmed2/observation-claim-v1/CLAIM.json'
assert sha(claim.read_bytes()) == '68d45104589efb87fcfa911eaffb9bd5aa8485d4b93b787ce5bb81fa2190f696'
cpraw = (F / 'CHECKPOINT.json').read_bytes()
assert sha(cpraw) == 'c3f547e9cde2cac267b930cd289c8ec91a768005ed90d514c5353d4b57a434af'
cp = json.loads(cpraw)
staticraw = (F / 'static-002/RESULT.json').read_bytes()
assert sha(staticraw) == cp['static_sha256'] == '3f354e6a5eb5d16571f4b8e1d8e205010da9af1bd3802e4416b53cbe45142104'
staticresult = json.loads(staticraw)
assert staticresult['source_before_after_held'] and all(row['exit'] == 0 for row in staticresult['checks'].values())
assert sha((F / 'PROOF.json').read_bytes()) == cp['proof_sha256'] == 'cfc72eb5537f0d22a28e2b4fbe0894d55534d6a86e64d743a6475931790b624d'
reviewraw = (B / 'integrated-review-v1/DELTA_SAFEBOX_RPC_OBSERVATION_REVIEW.json').read_bytes()
assert sha(reviewraw) == 'b1161761afd17e5c64d14f41d7ef849b106bbf23f4d2ecd1c6f66c899446849a'
assert json.loads(reviewraw)['status'] == 'SOURCE_ONLY_C0_OBSERVATION_NOT_CURE'
native = (W / NAME).read_bytes()
assert sha(native) == cp['source'][NAME]['sha256'] == NEW
source_receipt = B / 'root-homes-pin-repair-v1/safebox-fixture1-source-commit-v1/RESULT.json'
assert sha(source_receipt.read_bytes()) == 'cb67aed6eb8e17c1601eb119ba4467356b58af7f0a29a71f9d8166cae2aef919'
source33 = json.loads(source_receipt.read_bytes())['source_pins']
assert len(source33) == 33
for name, expected in source33.items():
    if name != NAME:
        assert name != PROTECTED and sha((W / name).read_bytes()) == expected, name
old_mf = (W / MF).read_bytes()
assert sha(old_mf) == '95924278e04c1ade9567a33ca4fc86acd6ce14e999f067ae79c69fd792878c98'
old_data = tomllib.loads(old_mf.decode('utf-8'))
rows = old_data['file']
assert len(rows) == len({row['path'] for row in rows}) == 321
assert all(row['path'] != PROTECTED for row in rows)
row = next(row for row in rows if row['path'] == NAME)
assert row['kind'] == 'FILE' and row['sha256'] == OLD
assert old_mf.count(OLD.encode('ascii')) == 1 and NEW.encode('ascii') not in old_mf
new_mf = old_mf.replace(OLD.encode('ascii'), NEW.encode('ascii'), 1)
assert new_mf.replace(NEW.encode('ascii'), OLD.encode('ascii'), 1) == old_mf
new_data = tomllib.loads(new_mf.decode('utf-8'))
inverse = copy.deepcopy(new_data)
next(row for row in inverse['file'] if row['path'] == NAME)['sha256'] = OLD
assert inverse == old_data
assert [list(row) for row in rows] == [list(row) for row in new_data['file']]
def physical():
    result = {}
    for item in rows:
        name = item['path']
        assert name != PROTECTED and not Path(name).is_absolute() and '..' not in Path(name).parts
        path = W / name
        assert path.resolve().is_relative_to(W.resolve()) and not path.is_symlink() and stat.S_ISREG(path.lstat().st_mode)
        result[name] = sha(path.read_bytes())
    return result
before_physical = physical()
assert [row['path'] for row in rows if row['sha256'] != before_physical[row['path']]] == [NAME]
lock_proof = json.loads((B / 'root-manifest-denied-v2/PROOF.json').read_bytes())['all7_locks_exact']
locks = {name: sha((W / name).read_bytes()) for name in lock_proof}
assert len(locks) == 7 and locks == lock_proof
hfraw = (W / 'docs/HANDOFF.md').read_bytes()
hf = hfraw.decode('utf-8')
assert 'CLAIM BEFOREEDIT observation-claim-v1' in hf and 'SourceMFRootoneFILErowdf3' in hf
prefix = '- نجح ضابط تنظيف الأنبوب، لكن الحالتين تتوقفان قبل اختبار التنظيف المقصود.'
assert sum(line.startswith(prefix) for line in hf.splitlines()) == 1
assert not E.exists()
E.mkdir()
(E / 'MANIFEST.before.toml').write_bytes(old_mf)
(E / 'MANIFEST.after.toml').write_bytes(new_mf)
(E / 'NativeTest.source.py').write_bytes(native)
(E / 'HANDOFF.before.md').write_bytes(hfraw)
rule = '2026-11-13 failure-only fixture observability: preserve the exact first failure and capture only bounded task state, structural frames and closed labels before cleanup changes the evidence. Keep exception text, locals and raw private requests out of observations. An observer runs after failure and cannot be credited as its cure; retain the original timeouts, assertions and actual failed receipts.'
ledger = '### Metadata-only fixture observation after an actual primary failure (2026-11-13)\n\nThe unconfirmed native-cleanup function actually failed both cases before reaching its intended cleanup subject (ROOTcdfed/rawaca), while the real-pipe sentinel passed separately. Root claimed one failure-only fixture helper plus one except before the existing finally to capture bounded server task/structural-frame/exception-TYPE/closed-FORMAT/count/grant/native state. Author CPc3f547/source1ec76/static3f354/proofcfc72 and independent sourceC0b116 retain every original101 case, assertion, payload, cleanup and50ms bound. No exception messages, locals, raw requests, private data, new lint waiver or product change are permitted. This commit changes only that test and its existing MF FILE digest, preserving321 rows/kinds/PIN/INVARIANT/order/7locks by physical hashes and byte/deepTOML inverse. A fresh original preGate and only the failed2 observation diagnostic follow. RED stops for owner diagnosis; an unreproduced error is not a demonstrated cure. Original243 remains interrupted/unqualified with strict summary absent; full Phase6 and real-account work remain open/blocked as recorded.\n'
docs = {}
for name, addition in {'AGENTS.md': rule, 'docs/spec/mistakes-ledger.md': ledger}.items():
    raw = (W / name).read_bytes()
    assert addition.split('\n', 1)[0] not in raw.decode('utf-8')
    docs[name] = (raw, addition)
assert (W / MF).read_bytes() == old_mf and (W / NAME).read_bytes() == native
(W / MF).write_bytes(new_mf)
after_physical = physical()
assert before_physical == after_physical
assert all(row['sha256'] == after_physical[row['path']] for row in new_data['file'])
assert locks == {name: sha((W / name).read_bytes()) for name in locks}
proof = {'path': MF, 'before_sha256': sha(old_mf), 'after_sha256': sha(new_mf),
         'only_FILE_hash_change': {NAME: {'before': OLD, 'after': NEW}}, 'row_count': len(rows),
         'whole_byte_inverse_exact': new_mf.replace(NEW.encode('ascii'), OLD.encode('ascii'), 1) == old_mf,
         'deep_TOML_inverse_exact': inverse == old_data, 'row_order_and_field_order_exact': [list(row) for row in rows] == [list(row) for row in new_data['file']],
         'all321_physical_hashes_before_after_held': before_physical == after_physical,
         'all321_after_hashes_match': all(row['sha256'] == after_physical[row['path']] for row in new_data['file']),
         'physical_hashes': after_physical, 'all7_locks_exact': locks, 'claim_sha256': sha(claim.read_bytes()),
         'observer_checkpoint_sha256': sha(cpraw), 'static_sha256': sha(staticraw), 'independent_review_sha256': sha(reviewraw),
         'all_other_fields_kinds_PIN_INVARIANT_bindings_fixed': inverse == old_data,
         'scope': 'ONE_EXISTING_FILE_DIGEST_COMPANION_NO_PRODUCT_OR_RUNTIME_ACCEPTANCE'}
(E / 'PROOF.json').write_text(json.dumps(proof, indent=2) + '\n', encoding='utf-8')
for name, (raw, addition) in docs.items():
    saved = E / 'DOCS_BEFORE' / name
    saved.parent.mkdir(parents=True, exist_ok=True)
    saved.write_bytes(raw)
    assert (W / name).read_bytes() == raw
    nl = b'\r\n' if raw.endswith(b'\r\n') else b'\n'
    (W / name).write_bytes(raw + nl + addition.replace('\n', nl.decode('ascii')).encode('utf-8') + nl)
source33[NAME], source33[MF] = NEW, sha(new_mf)
assert all(sha((W / name).read_bytes()) == expected for name, expected in source33.items())
state = ('THISCOMMIT preserves failure-only fixture observation1 CPc3f547/source1ec76/static3f354/proofcfc72 and independent Root SOURCE_C0b116; '
         'all101 cases/business payload/assertion/cleanup/timing held, original50ms unchanged. Only bounded task state, <=8 structural frames, exception TYPE, request count/grant/native flags and closed reply FORMAT labels before cleanup; no exception text/locals/private bytes. '
         'Observer is AFTER primary failure and cannot cure its cause. Existing MF FILEhashdf3→1ec76 ONLY/newMF' + sha(new_mf) + ', all321physical/deepTOML/byteinverse/rowfields/kinds/PIN/INVARIANT/order/7locks fixed, proof' + sha((E / 'PROOF.json').read_bytes()) + '. '
         'All production/policy/sourceother31 and Coretest3a11 held. Prior actual newpipe1 PASS6a1fb and unconfirmed2 FAIL2/CLEANcdfed/rawaca at H18f2 remain distinct; repaired Core4 PASS98fd and original4F2P9e25 retained. '
         'Original243 INTERRUPTED/UNQUALIFIED/INCOMPLETE, INFRA3/137, strict summary ABSENT, receipt2a4a/cleanup3854 retained. Literal new5 total250 unchanged, no whole250 result. '
         'NEXT freeze/push, fresh original04a8/3da defaultPG2513 then only unchanged failed unconfirmedcleanup wholefunction2 via original4ce1/845 diagnostic and archive; capture primary observer notes before cleanup. '
         'On RED archive/record/owner-report/STOP; on PASS record not-reproduced/missing cause and STOP, never claim observation fixed cause. No old1/4/6 replay, remaining237/235/formal54/native/default/cohort/portal/VERSION/finaltrain/merge/deploy/full6 acceptance. '
         'Effective SAMEpath answers2b73 qualifiedd4cce exact EOF appendix: real account sign-ins/captures/canaries/L0L1 probes BLOCKED until P7/P8 acceptance, no early sign-in or auth credit. '
         'Same delegated p6_gate_orchestrator exclusive CurrentW Git/index/HF/MF, source authors HOLD; Parent PortalW separate. PR193 OPEN/DRAFT/no auto-merge, sync99892 LOCK_HELD/cache mirror UNCONFIRMED/no break.')
event = {'expected_head': HEAD, 'evidence_leaf': 'rpc-observation-source-commit-v1',
         'stage_files': [NAME, MF, 'AGENTS.md', 'docs/spec/mistakes-ledger.md'], 'source_pins': source33,
         'now': 'ANSWER ' + datetime.now(timezone.utc).isoformat() + ' TO ROOT / STARTUP AUTHORS: CURRENTSTARTUP ' + state,
         'row': '| P6 genuine current-account STARTUP STATUS vertical | RootCodex01a1d35d-6f16 / delegated p6_gate_orchestrator WGit/HF/MF / win-naji; codex/p6-current-status-startup | ' + state + ' [Draft PR193](https://github.com/prositesa/crypto/pull/193). |',
         'summary_prefix': prefix, 'summary': '- حُفظ رصد محدود لخادم اختبار الخزنة مع إبقاء الخطأ الأصلي والمهلة والتأكيدات كما هي. التالي فحص المصدر وتشغيل حالتي الفشل وحدهما لكشف السبب؛ الرصد لا يُعد إصلاحًا. محاولة٢٤٣ غير مكتملة، والتسجيل الحقيقي مؤجل إلى قبول٧و٨، والمرحلة٦ مفتوحة.',
         'commit_message': 'test: preserve failure-only RPC observation and exact SafeBox file digest',
         'scope': 'FIXTURE_OBSERVATION1_AND_ONE_FILE_DIGEST_SOURCE_STATIC_ONLY_NO_RUNTIME_ACCEPTANCE'}
path = R / '_wf/codex-01a187fc/startup_rpc_observation_source_event_20261113.json'
assert not path.exists()
path.write_text(json.dumps(event, indent=2, ensure_ascii=False) + '\n', encoding='utf-8')
print(json.dumps({'manifest_sha256': sha(new_mf), 'proof_sha256': sha((E / 'PROOF.json').read_bytes()), 'event': str(path), 'event_sha256': sha(path.read_bytes())}))
