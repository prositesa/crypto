from pathlib import Path
import datetime
import hashlib
import json
import subprocess

R = Path('C:/Users/NSDAA/CRYPTO')
B = R / '.cache/p6-full-closure/canary-schedule-20261113/startup-vertical-source-lease-v1'
W = R / '.claude/worktrees/p6-portal-arabic-assets'
E = B / 'paired-http-market-stream-cache-author-v1'
BRANCH = 'codex/p6-portal-arabic-assets'
EXPECTED = '93f49f327dd16917a93e5b167270e0e98a931e90'
DENIED = '007735c8c2f6a76bc7e5788597dbf8b32228b47f'


def git(*args, data=None):
    return subprocess.run(['git', '-C', str(W), *args], input=data,
                          capture_output=True, check=True).stdout


def out(*args):
    return git(*args).decode('utf-8').strip()


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


pre = B / 'paired-http-market-stream-preflight-v1/PRE_EDIT.json'
assert sha(pre.read_bytes()) == '09bfee91db23ff7e9c91b4b554eddecf08d3888d113be29b9c57a95de1a24aa4'
for authority in json.loads(pre.read_bytes())['authority']['plans']:
    if not authority.get('volatile'):
        assert sha((R / authority['path']).read_bytes()) == authority['sha256']
assert out('rev-parse', 'HEAD') == EXPECTED
assert out('symbolic-ref', '--short', 'HEAD') == BRANCH
assert out('ls-remote', 'origin', 'refs/heads/' + BRANCH).split()[0] == EXPECTED
metadata = git('ls-tree', '-r', '-z', EXPECTED)
assert all(row.split(b'\t', 1)[0].split()[-1].decode() != DENIED
           for row in metadata.split(b'\0') if row)
assert not out('diff-index', '--cached', '--no-renames', '--name-only', EXPECTED, '--')
hp = W / 'docs/HANDOFF.md'
before = hp.read_bytes()
assert git('show', EXPECTED + ':docs/HANDOFF.md') == before
E.mkdir(exist_ok=False)
stamp = datetime.datetime.now(datetime.UTC).isoformat()
claim = {
    'at': stamp, 'status': 'CLAIM_BEFORE_CACHE_SOURCE_EDIT',
    'owner': 'RootCodex01a1d35d-6f16 / p6_paired_http_preflight / win-naji',
    'base': EXPECTED, 'source_base': '7553ce504936b35a2a5a734f54c2d2fda5e51ae8',
    'market_dependency': 'bee1fdcffb66d59313ff56eb0e9c705226a266b7',
    'preflight_sha256': sha(pre.read_bytes()),
    'authority': 'L12 early portal / B11; preflight effective map ebfaedd2 unchanged; React P17 later',
    'edit_cache_only': ['src/trader_dash/app.py', 'src/trader_dash/security.py',
                        'tests/architecture/test_tripwires.py'],
    'create_cache_only': ['src/trader_dash/http_market_stream.py',
                          'tests/unit/dash/test_http_market_stream.py'],
    'dependency_copy_only': ['src/trader_dash/core.py', 'src/trader_domain/health_wire.py',
                             'src/trader_domain/market_models.py',
                             'src/trader_domain/market_quality.py',
                             'tests/unit/dash/test_core_market.py',
                             'tests/architecture/rules/scope_portal.py'],
    'constraints': ['No physical source edits, branch, worktree, import of product/tests or runtime dispatch.',
                    'No shared tool edits or permission/rule relaxation.',
                    'Preserve HTTP199 assets/capture/security fixes and market200 native retirement.',
                    'No fullpayload producer, browser consumer, Root/SQLite/vault/P5 edits.',
                    'Claim is cache proposal only; actual joined tests/gates remain UNRUN.'],
    'next': 'Author minimal paired STREAM route with independent retained lifetime and causal tests; source proof/static review before physical release.',
}
raw = (json.dumps(claim, indent=2, ensure_ascii=False) + '\n').encode('utf-8')
(E / 'CLAIM.json').write_bytes(raw)
line = (f'ANSWER {stamp} TO ROOT / CODEX-P5: PAIRED_HTTP_MARKET_STREAM CURRENT '
        f'CACHE_SOURCE_CLAIM_BEFORE_EDIT. Root01a1d35d-6f16 +p6_paired_http_preflight/win-naji owns '
        f'ONLY B/paired-http-market-stream-cache-author-v1 proposal paths in CLAIM.json sha{sha(raw)}. '
        f'BaseHTTP199 {EXPECTED}/source7553 plus exact Core200 bee1 dependency; immutable read-only preflight09bfee reused. '
        'Edit cached app/security/ARCH and new helper/test only, copy six exact reviewed dependency paths. '
        'Preserve static assets, strict READ/write custody, native retirement and generic scope rules. '
        'NEXT independently retained paired STREAM route/currentness/backpressure/disconnect/cleanup-debt and causal tests; '
        'no physical source edit/test launch/new grant/default/fullpayload/UI or phase acceptance. '
        'Full203 original gate continues unchanged, P5 physical startup sources held.')
ls = before.decode('utf-8').splitlines()
assert not any('PAIRED_HTTP_MARKET_STREAM CURRENT' in l for l in ls)
at = ls.index('## Now (current entries only)') + 1
ls[at:at] = ['', line, '']
summary = [i for i, l in enumerate(ls) if l.startswith('- المرحلة٦ مفتوحة.')]
assert len(summary) == 1
ls[summary[0]] += ' أُسند ربط بث السوق بالواجهة بعمر مستقل للاتصال؛ العمل الحالي مقترح مصدر محفوظ قبل الدمج والتشغيل.'
row = ('| P6 paired HTTP market stream cache proposal | RootCodex01a1d35d-6f16 '
       '+p6_paired_http_preflight /win-naji; HTTP199 | CLAIMED BEFORE EDIT, cache only. '
       'Preflight09bfee; app/security/ARCH +newhelper/test, six Core200 dependencies exact. '
       'Route/independent lifetime/currentness/backpressure/cleanup proof and source review next; '
       'physical/runtime/fullpayload/UI/full6 OPEN. |')
idx = [i for i, l in enumerate(ls) if l.startswith('| P6 early local Arabic portal assets ')]
assert len(idx) == 1
ls.insert(idx[0] + 1, row)
after = ('\n'.join(ls) + '\n').encode('utf-8')
assert hp.read_bytes() == before and out('rev-parse', 'HEAD') == EXPECTED
(E / 'HF-before.md').write_bytes(before)
hp.write_bytes(after)
oid = git('hash-object', '-w', '--stdin', data=after).decode().strip()
out('update-index', '--cacheinfo', '100644,' + oid + ',docs/HANDOFF.md')
assert out('diff-index', '--cached', '--no-renames', '--name-only', EXPECTED, '--') == 'docs/HANDOFF.md'
tree = out('write-tree')
head = git('commit-tree', tree, '-p', EXPECTED,
           data=b'Claim paired market HTTP stream cache source before editing\n').decode().strip()
out('update-ref', 'refs/heads/' + BRANCH, head, EXPECTED)
out('-c', 'pack.window=0', 'push', '--no-thin', 'origin', 'HEAD:refs/heads/' + BRANCH)
assert out('ls-remote', 'origin', 'refs/heads/' + BRANCH).split()[0] == head
result = {'at': stamp, 'status': 'CLAIM_COMMITTED_PUSHED_REMOTE_VERIFIED_BEFORE_CACHE_EDIT',
          'parent': EXPECTED, 'head': head, 'tree': tree, 'claim_sha256': sha(raw),
          'non_HF_source': 'UNCHANGED', 'main_HF': 'HELD_BY_P5_NO_ROOT_WRITE',
          'source_edit': False, 'test_launch': False}
rr = (json.dumps(result, indent=2) + '\n').encode('utf-8')
(E / 'RESULT.json').write_bytes(rr)
print(json.dumps(result, indent=2), flush=True)
print('RESULT_SHA256', sha(rr), flush=True)
