from pathlib import Path
import datetime
import hashlib
import json
import subprocess

R = Path('C:/Users/NSDAA/CRYPTO')
W = R / '.claude/worktrees/p6-native-release-facts'
B = R / '.cache/p6-full-closure/canary-schedule-20261113/startup-vertical-source-lease-v1'
E = B / 'native201-source-oracle-red4-repair-v1'
OLD = 'd29d9b616383ac7407095e2043a3f0da92f736de'
BR = 'codex/p6-native-release-facts'
NAME = 'tests/unit/scaffold/test_linux_gate_router.py'
BEFORE_SHA = '7c4a7eca3e998e1f408028cb2c887c35e0f0d6c2e0f90132200e013cacaaf9dd'
DENIED = '007735c8c2f6a76bc7e5788597dbf8b32228b47f'


def git(*args, data=None):
    return subprocess.run(['git', '-C', str(W), *args], input=data,
                          capture_output=True, check=True).stdout


def out(*args):
    return git(*args).decode('utf-8').strip()


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


assert out('rev-parse', 'HEAD') == OLD
assert out('symbolic-ref', '--short', 'HEAD') == BR
assert out('ls-remote', 'origin', 'refs/heads/' + BR).split()[0] == OLD
meta = git('ls-tree', '-r', '-z', OLD)
assert all(row.split(b'\t', 1)[0].split()[-1].decode() != DENIED
           for row in meta.split(b'\0') if row)
assert sha((W / NAME).read_bytes()) == BEFORE_SHA
assert git('show', OLD + ':' + NAME) == (W / NAME).read_bytes()
assert not out('diff-index', '--cached', '--no-renames', '--name-only', OLD, '--')
hp = W / 'docs/HANDOFF.md'
before = hp.read_bytes()
assert git('show', OLD + ':docs/HANDOFF.md') == before
prep = B / 'native201-unit58-diagnostic-preparation-v2/RESULT.json'
assert sha(prep.read_bytes()) == '2b56134ce7201fa34f21c6c5e8e3f9ccb57f0c4fc253a8ba2e35929df90875d4'
oracle = B / 'native201-unit58-diagnostic-preparation-v2/SOURCE_ORACLE_RESULT.json'
context = B / 'native201-unit58-diagnostic-preparation-v2/ORACLE_FINDINGS_SOURCE_CONTEXT.json'
details = json.loads(context.read_bytes())
assert [item['line'] for item in details['findings']] == [2878, 3017, 3027, 3095]
E.mkdir(exist_ok=False)
stamp = datetime.datetime.now(datetime.UTC).isoformat()
claim = {'at': stamp, 'status': 'SOURCE_TEST1_CLAIM_BEFORE_CACHE_OR_PHYSICAL_EDIT',
         'owner': 'RootCodex01a1d35d-6f16 +p6_sse_fixture_fix /win-naji; same Draft201',
         'parent': OLD, 'frozen_functional_source': 'c5028d2cc45e417cda3f160e72505b688f371681',
         'path': NAME, 'before_sha256': BEFORE_SHA,
         'effective_authority': 'Native L10 claimed source3 plus AGENTS891-893 independent oracle/current added-lines guard42+d01; no product expansion.',
         'measured_failure': {'oracle_sha256': sha(oracle.read_bytes()),
                              'context_sha256': sha(context.read_bytes()),
                              'lines': [2878, 3017, 3027, 3095]},
         'permitted': 'Cache derivative of ONLY named test: independently literal fixed public pack name/purpose at four measured sites; genuine biting controls if needed in same existing scope. Preserve payload contents, old assertions, budgets and product files.',
         'closed_values': ['router-pack.tar.gz', 'release-native-observe-hold'],
         'execution': 'NONE by author: AST/compiler/configured Ruff/Mypy and pinned oracle source checker only, no product/tests imports or Docker/native/Git/HF/physical writes.',
         'next': 'Freeze exact test delta/inverse/causal selectors/request0/current source-oracle; Root reviews before physical commit and resource release. Diagnostic result cannot become formal pre-gate or phase acceptance.',
         'history_debt': '5b historical-input qualification remains OPEN; no skip or hash-only waiver.'}
raw = (json.dumps(claim, ensure_ascii=False, indent=2) + '\n').encode('utf-8')
(E / 'CLAIM.json').write_bytes(raw)
ls = before.decode('utf-8').splitlines()
ids = [i for i, line in enumerate(ls) if line.startswith('ANSWER ') and 'NATIVE_RELEASE_L10_PRODUCER_CURRENT' in line]
assert len(ids) == 1
ls[ids[0]] = (f'ANSWER {stamp} TO ROOT / CODEX-P5: NATIVE_RELEASE_L10_PRODUCER_CURRENT '
              f'CURRENT_ORACLE_RED4_SOURCE_TEST1_REPAIR_CLAIMED_BEFORE_EDIT. Claim{sha(raw)} atB/native201-source-oracle-red4-repair-v1; '
              'sameRoot+p6_sse onlytests/unit/scaffold/test_linux_gate_router.py before7c4a. '
              'Actualnew42+d01 sourcechecker RED4 at2878/3017 ROUTER_PACK,3027/3095 RELEASE_NATIVE_CASE; '
              'originaldiagnostic58dispatcher guard correctly refused BEFORE clone/label/test, prep2b561/Ee2a2. '
              'NEXT independentliteral fixture/purpose expectations and causal controls in testonly, frozenproof/static/oracle thenRootreview/physicalcommit; '
              'product2 unchanged4550/8091, no assertions/payload/budget/grant relaxation. CurrentP5one-slotreturneduntilready; noDocker/nativebythisauthor. '
              'OriginalPG89f actual0/93/publicRAW retained but5bhistoryUNQUALIFIED; originalSourceIRf7dc remains oldsource-only. '
              'FormalcurrentPG/58runtime/default/cohort/fullgates/verifiedmerges/release/full6 OPEN.')
ids = [i for i, line in enumerate(ls) if line.startswith('| P6 L10 bundle and manifest ')]
assert len(ids) == 1
ls[ids[0]] = '| P6 L10 bundle and manifest | Root+p6_sse_fixture_fix /win-naji; Draft201 | Actualneworacle RED4, test1 repair CLAIMED BEFORE EDIT; product4550/8091 held, testbefore7c4a. Independentliteral fixture/purpose+causal proof next; diagnostic58 notstarted, formal5bhistoryPG/default/native/full6 OPEN. |'
ids = [i for i, line in enumerate(ls) if line.startswith('- المرحلة٦ مفتوحة.')]
assert len(ids) == 1
ls[ids[0]] += ' كشف الحارس الجديد أربع ملاحظات في توقعات الاختبارات؛ حُجز تصحيح ملف الاختبار وحده قبل التشغيل مع ثبات المنتج.'
after = ('\n'.join(ls) + '\n').encode('utf-8')
assert hp.read_bytes() == before and out('rev-parse', 'HEAD') == OLD
(E / 'HF-before.md').write_bytes(before)
hp.write_bytes(after)
oid = git('hash-object', '-w', '--stdin', data=after).decode().strip()
out('update-index', '--cacheinfo', '100644,' + oid + ',docs/HANDOFF.md')
assert out('diff-index', '--cached', '--no-renames', '--name-only', OLD, '--') == 'docs/HANDOFF.md'
tree = out('write-tree')
head = git('commit-tree', tree, '-p', OLD,
           data=b'Claim Native201 independent-oracle test repair before editing\n').decode().strip()
out('update-ref', 'refs/heads/' + BR, head, OLD)
out('-c', 'pack.window=0', 'push', '--no-thin', 'origin', 'HEAD:refs/heads/' + BR)
assert out('ls-remote', 'origin', 'refs/heads/' + BR).split()[0] == head
result = {'at': stamp, 'status': 'BEFORE_EDIT_CLAIM_COMMITTED_REMOTE_VERIFIED',
          'parent': OLD, 'head': head, 'tree': tree, 'claim_sha256': sha(raw),
          'source_edited': False, 'test_or_runtime_started': False, 'main_pointer_pending': True}
raw = (json.dumps(result, indent=2) + '\n').encode('utf-8')
(E / 'RESULT.json').write_bytes(raw)
print(json.dumps(result, indent=2), flush=True)
print('RESULT_SHA256', sha(raw), flush=True)
