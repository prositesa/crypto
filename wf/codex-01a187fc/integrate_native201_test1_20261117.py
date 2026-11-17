from pathlib import Path
import datetime
import hashlib
import json
import os
import subprocess

R = Path('C:/Users/NSDAA/CRYPTO')
W = R / '.claude/worktrees/p6-native-release-facts'
B = R / '.cache/p6-full-closure/canary-schedule-20261113/startup-vertical-source-lease-v1'
P = B / 'native201-source-oracle-red4-repair-v1'
E = P / 'physical-integration-v1'
OLD = '2dbb89cca1b7bc0463e7a66a2d7526a75075f72b'
BR = 'codex/p6-native-release-facts'
NAME = 'tests/unit/scaffold/test_linux_gate_router.py'


def git(*args, data=None):
    return subprocess.run(['git', '-C', str(W), *args], input=data,
                          capture_output=True, check=True).stdout


def out(*args):
    return git(*args).decode('utf-8').strip()


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


def require_raw_clean():
    names = out('diff-files', '--no-renames', '--name-only', '--').splitlines()
    for name in names:
        assert (W / name).read_bytes() == git('show', 'HEAD:' + name), name
    if names:
        out('update-index', '--refresh', '--', *names)
    assert not out('diff-files', '--no-renames', '--name-only', '--')


assert sha((P / 'CLAIM.json').read_bytes()) == 'd66da96c129ac31ffdd492a9db598079d350b1bfcc04c71f98d01c66913a118e'
assert sha((P / 'AUTHOR_RESULT.json').read_bytes()) == '52e71f9df771bd6f6ed2328c899b4cc293f57ea40ee864cc0f5b91f9a160e2dd'
assert sha((P / 'independent-test1-review-v1/RESULT.json').read_bytes()) == '62d20037753de8137235241558b3a96e90337be2dd2f5770ffb68bb0e6774846'
assert out('rev-parse', 'HEAD') == OLD and out('symbolic-ref', '--short', 'HEAD') == BR
assert out('ls-remote', 'origin', 'refs/heads/' + BR).split()[0] == OLD
metadata = git('ls-tree', '-r', '-z', OLD)
assert all(row.split(b'\t', 1)[0].split()[-1] != b'007735c8c2f6a76bc7e5788597dbf8b32228b47f'
           for row in metadata.split(b'\0') if row)
assert not out('diff-index', '--cached', '--no-renames', '--name-only', OLD, '--')
require_raw_clean()
before_test = (W / NAME).read_bytes()
assert sha(before_test) == '7c4a7eca3e998e1f408028cb2c887c35e0f0d6c2e0f90132200e013cacaaf9dd'
target = (P / 'proposal' / NAME).read_bytes()
assert sha(target) == 'a1c0aae8ab49f1a1b102ba4dab6dac0d9754a1e2ec8a8dba0dbc0a0a0f25eae4'
assert hashlib.sha1(b'blob ' + str(len(target)).encode('ascii') + b'\0' + target).hexdigest() == '327eb8188b99835fdcb0f89b8bdd614e76fd1a52'
hp = W / 'docs/HANDOFF.md'
before_hf = hp.read_bytes()
assert git('show', OLD + ':docs/HANDOFF.md') == before_hf
E.mkdir(exist_ok=False)
stamp = datetime.datetime.now(datetime.UTC).isoformat()
ls = before_hf.decode('utf-8').splitlines()
ids = [i for i, line in enumerate(ls) if line.startswith('ANSWER ') and 'NATIVE_RELEASE_L10_PRODUCER_CURRENT' in line]
assert len(ids) == 1
ls[ids[0]] = (f'ANSWER {stamp} TO ROOT / CODEX-P5: NATIVE_RELEASE_L10_PRODUCER_CURRENT '
              'TEST1_ORACLE_RED4_REPAIR_SOURCE_INTEGRATED_THIS_COMMIT. Beforeclaim2db/d66, frozenCP2d9/AUTHOR52e7, independenttestdeltaSOURCE_C062d20037. '
              'Exact4literalpack/purpose sites nowa1c0aae8/OID327eb818; product4550+8091/other151functions/499asserts-decorators held. '
              'Current42+d01 sourceoraclePASS6efc/Ruff-format-Mypy1PASS1da4, originalRED4/cachepathRuff641 preserved. '
              '27fn58casesUNRUN; originalf7dc productreview remainsboundedcodeonly. NEXT refresh new exactsource metadata manifest/ASToracle/diagnosticdispatcher withoutretagging oldPG89; '
              'coordinateoneP5/6Docker slot thenoriginal845 diagnosticA58only. Formal5b/privatehistorypolicyqualification/default/native/cohort/wholegates/verifiedmerge/release/full6OPEN; no Rootcontrol/role grant.')
ids = [i for i, line in enumerate(ls) if line.startswith('| P6 L10 bundle and manifest ')]
assert len(ids) == 1
ls[ids[0]] = '| P6 L10 bundle and manifest | Root+p6_sse author /p6_disable testreview /win-naji; Draft201 | Test1 exact4literalfix a1c0 SOURCE_INTEGRATED_THIS_COMMIT, sourceC062d2/oraclePASS/staticPASS. Product4550/8091 held;27fn58UNRUN. Newsource-manifest/diagnosticdispatch qualification thenone-slotactual58; formalhistoryPG/default/native/wholegates/full6OPEN. |'
ids = [i for i, line in enumerate(ls) if line.startswith('- المرحلة٦ مفتوحة.')]
assert len(ids) == 1
ls[ids[0]] += ' نُقل تصحيح المواضع الأربعة بعد نجاح المراجعة وفحوص المصدر؛ تشغيل الحالات٥٨ هو التالي بعد تأهيل نسخة التشغيل.'
after_hf = ('\n'.join(ls) + '\n').encode('utf-8')
(E / 'test-before.py').write_bytes(before_test)
(E / 'HF-before.md').write_bytes(before_hf)
assert (W / NAME).read_bytes() == before_test and hp.read_bytes() == before_hf
temp = E / 'test-install.tmp'
temp.write_bytes(target)
os.replace(temp, W / NAME)
hp.write_bytes(after_hf)
for name, raw in [(NAME, target), ('docs/HANDOFF.md', after_hf)]:
    oid = git('hash-object', '-w', '--stdin', data=raw).decode().strip()
    out('update-index', '--cacheinfo', '100644,' + oid + ',' + name)
assert set(out('diff-index', '--cached', '--no-renames', '--name-only', OLD, '--').splitlines()) == {NAME, 'docs/HANDOFF.md'}
tree = out('write-tree')
head = git('commit-tree', tree, '-p', OLD,
           data=b'Pin independent native release fixture expectations\n').decode().strip()
out('update-ref', 'refs/heads/' + BR, head, OLD)
require_raw_clean()
assert sha((W / NAME).read_bytes()) == sha(target)
out('-c', 'pack.window=0', 'push', '--no-thin', 'origin', 'HEAD:refs/heads/' + BR)
assert out('ls-remote', 'origin', 'refs/heads/' + BR).split()[0] == head
result = {'at': stamp, 'status': 'TEST1_REPAIR_COMMITTED_PUSHED_REMOTE_VERIFIED_SOURCE_ONLY',
          'parent': OLD, 'head': head, 'tree': tree, 'count': len([row for row in metadata.split(b'\0') if row]),
          'changed_paths': [NAME, 'docs/HANDOFF.md'], 'target_sha256': sha(target),
          'product_files_unchanged': True, 'pytest_cases': 58, 'runtime_started': False,
          'formal_pre_gate_accepted': False, 'phase6': 'OPEN'}
raw = (json.dumps(result, indent=2) + '\n').encode('utf-8')
(E / 'RESULT.json').write_bytes(raw)
print(json.dumps(result, indent=2), flush=True)
print('RESULT_SHA256', sha(raw), flush=True)
