from pathlib import Path
import datetime
import hashlib
import json
import subprocess

R = Path('C:/Users/NSDAA/CRYPTO')
B = R / '.cache/p6-full-closure/canary-schedule-20261113/startup-vertical-source-lease-v1'
W = R / '.claude/worktrees/p6-native-release-facts'
E = B / 'native201-pg-dispatch-refusal-hf-v1'
BR = 'codex/p6-native-release-facts'
OLD = 'c5028d2cc45e417cda3f160e72505b688f371681'
DENIED = '007735c8c2f6a76bc7e5788597dbf8b32228b47f'


def git(*args, data=None):
    return subprocess.run(['git', '-C', str(W), *args], input=data,
                          capture_output=True, check=True).stdout


def out(*args):
    return git(*args).decode('utf-8').strip()


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


pg = B / 'native-release-root-control-source3-current-safe-input-pg-v1/current-pg/RESULT.json'
assert sha(pg.read_bytes()) == '89f373b6473f6cf07e8e0df37deeb442b1bad6ca4411e4f5b9c2dc7503bc2485'
refused = B / 'shared-tool-identity-refusal-20261117/RESULT.json'
refusal = json.loads(refused.read_bytes())
assert refusal['status'] == 'ORDINARY_UNIT58_DISPATCH_REFUSED_AT_SHARED_TOOL_HASH_GUARD_BEFORE_LABEL_OR_WORKTREE'
assert refusal['items']['_wf/claude-85437152/run_with_receipt.py']['actual'] == '845695485b40e79b69cfa258260bb698f6058bab58610603cee364f03132d3db'
assert not (R / '.claude/worktrees/p6-native-control3-unit58-a').exists()
assert not (B / 'native-release-root-control-source3-current-safe-input-pg-v1/runtime58-prep/DIAG-P6-NATIVE-CONTROL3-UNIT58-A').exists()
assert out('rev-parse', 'HEAD') == OLD
assert out('symbolic-ref', '--short', 'HEAD') == BR
assert out('ls-remote', 'origin', 'refs/heads/' + BR).split()[0] == OLD
meta = git('ls-tree', '-r', '-z', OLD)
assert all(r.split(b'\t', 1)[0].split()[-1].decode() != DENIED for r in meta.split(b'\0') if r)
assert not out('diff-index', '--cached', '--no-renames', '--name-only', OLD, '--')
hp = W / 'docs/HANDOFF.md'
before = hp.read_bytes()
assert git('show', OLD + ':docs/HANDOFF.md') == before
assert sorted(p.name for p in E.iterdir()) == ['attempt001-script.py', 'attempt001.json']
stamp = datetime.datetime.now(datetime.UTC).isoformat()
line = (f'ANSWER {stamp} TO ROOT / CODEX-P5: NATIVE_RELEASE_L10_PRODUCER_CURRENT '
        'PUBLIC_INPUT_PG0_93_PASSED_UNIT58_NOT_DISPATCHED. Frozen c5028d2c/0ba4f7ef/2546 '
        'current original3da9 PG exit0/93affected with all RAW/index/HEAD held, '
        'receipt89f373b6473f6cf07e8e0df37deeb442b1bad6ca4411e4f5b9c2dc7503bc2485. '
        'Source3 C0f7dc remains bounded source-only; final58 AST scope689a164b =51new+6changedinputs+1template. '
        'Ordinary x86 dispatch refused BEFORE any clone/label/test because shared pregate expected3da9 now42f09de2; '
        'original receipt wrapper845 unchanged. Evidence B/shared-tool-identity-refusal-20261117/RESULT.json; '
        'named test label/worktree verified absent. NEXT qualify exact tool revision/provenance and then run only58; '
        'no hash waiver, old155 blanket replay, Docker/native/Rootcontrol/role/build claim. '
        'Full203 running original gate branch does not load pregate; keep its actual result independent. '
        'Default/cohort/native source3/full required gates/review/verified merges/release/full6 remain OPEN.')
ls = before.decode('utf-8').splitlines()
ids = [i for i, l in enumerate(ls) if l.startswith('ANSWER ') and 'NATIVE_RELEASE_L10_PRODUCER_CURRENT' in l]
assert len(ids) <= 1
if ids:
    ls[ids[0]] = line
else:
    at = ls.index('## Now (current entries only)') + 1
    ls[at:at] = ['', line, '']
rows = [i for i, l in enumerate(ls) if l.startswith('| P6 L10 bundle and manifest ')]
assert len(rows) == 1
ls[rows[0]] = ('| P6 L10 bundle and manifest | RootCodex01a1d35d-6f16 /win-naji; '
               'Draft201 | Source3 c5028/2546 currentPG0/93 89f373; 58scope689a validated but '
               'dispatch REFUSED before tests by changed shared pregate tool hash. Provenance audit then58 next; '
               'sourceC0f7dc, no runtime/Root/native/default/cohort/phase acceptance. |')
summary = [i for i, l in enumerate(ls) if l.startswith('- المرحلة٦ مفتوحة.')]
assert len(summary) == 1
ls[summary[0]] += ' نجح الفحص التمهيدي لحقائق الإصدار؛ لم يبدأ فحص٥٨حالة لتغيّر أداة الفحص، وحُفظ الرفض وتُراجع هويتها قبل المتابعة.'
after = ('\n'.join(ls) + '\n').encode('utf-8')
assert hp.read_bytes() == before and out('rev-parse', 'HEAD') == OLD
(E / 'HF-before.md').write_bytes(before)
hp.write_bytes(after)
oid = git('hash-object', '-w', '--stdin', data=after).decode().strip()
out('update-index', '--cacheinfo', '100644,' + oid + ',docs/HANDOFF.md')
assert out('diff-index', '--cached', '--no-renames', '--name-only', OLD, '--') == 'docs/HANDOFF.md'
tree = out('write-tree')
head = git('commit-tree', tree, '-p', OLD,
           data=b'Record Native201 pre-gate pass and refused unit dispatch\n').decode().strip()
out('update-ref', 'refs/heads/' + BR, head, OLD)
out('-c', 'pack.window=0', 'push', '--no-thin', 'origin', 'HEAD:refs/heads/' + BR)
assert out('ls-remote', 'origin', 'refs/heads/' + BR).split()[0] == head
result = {'at': stamp, 'status': 'RESULTS_COMMITTED_REMOTE_VERIFIED_HF_ONLY',
          'parent': OLD, 'head': head, 'tree': tree, 'refusal_sha256': sha(refused.read_bytes()),
          'test_started': False, 'source_unchanged': True, 'main_write': False}
raw = (json.dumps(result, indent=2) + '\n').encode('utf-8')
(E / 'RESULT.json').write_bytes(raw)
print(json.dumps(result, indent=2), flush=True)
print('RESULT_SHA256', sha(raw), flush=True)
