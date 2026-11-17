from pathlib import Path
import datetime
import hashlib
import json
import subprocess

R = Path('C:/Users/NSDAA/CRYPTO')
B = R / '.cache/p6-full-closure/canary-schedule-20261113/startup-vertical-source-lease-v1'
E = B / 'paired-http-market-stream-cache-author-v1/exchange-models-addendum-v1'
W = R / '.claude/worktrees/p6-portal-arabic-assets'
M = R / '.claude/worktrees/p6-public-market-stream'
OLD = '06c6b15e86d34668452b2197d1d550ee468a8d22'
MH = 'bee1fdcffb66d59313ff56eb0e9c705226a266b7'
BR = 'codex/p6-portal-arabic-assets'
NAME = 'src/trader_domain/exchange_models.py'
DENIED = '007735c8c2f6a76bc7e5788597dbf8b32228b47f'


def git(w, *args, data=None):
    return subprocess.run(['git', '-C', str(w), *args], input=data,
                          capture_output=True, check=True).stdout


def out(w, *args):
    return git(w, *args).decode('utf-8').strip()


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


pins = {}
for w, head, role in [(W, OLD, 'HTTP199'), (M, MH, 'Core200')]:
    assert out(w, 'rev-parse', 'HEAD') == head
    meta = git(w, 'ls-tree', '-r', '-z', head)
    rows = [r for r in meta.split(b'\0') if r]
    assert all(r.split(b'\t', 1)[0].split()[-1].decode() != DENIED for r in rows)
    row = [r for r in rows if r.split(b'\t', 1)[1].decode() == NAME]
    assert len(row) == 1
    oid = row[0].split(b'\t', 1)[0].split()[-1].decode()
    raw = git(w, 'cat-file', 'blob', oid)
    assert raw == (w / NAME).read_bytes()
    pins[role] = {'head': head, 'oid': oid, 'sha256': sha(raw), 'bytes': len(raw)}
    if role == 'Core200':
        assert b'MARKET_EXCHANGE_MODELS_ORIGINALS' in raw
assert pins['HTTP199']['sha256'] != pins['Core200']['sha256']
assert pins['Core200']['sha256'] == 'b5aa7b32a8a92d6b4b8bfc1ba3cc75176fa8d5b358120a827373b5a77d765222'
assert git(W, 'show', OLD + ':src/trader_domain/clock.py') == git(M, 'show', MH + ':src/trader_domain/clock.py')
assert not out(W, 'diff-index', '--cached', '--no-renames', '--name-only', OLD, '--')
assert out(W, 'ls-remote', 'origin', 'refs/heads/' + BR).split()[0] == OLD
hp = W / 'docs/HANDOFF.md'
before = hp.read_bytes()
assert git(W, 'show', OLD + ':docs/HANDOFF.md') == before
E.mkdir(exist_ok=False)
stamp = datetime.datetime.now(datetime.UTC).isoformat()
claim = {'at': stamp, 'status': 'EXACT_DEPENDENCY_COPY_ADDENDUM_BEFORE_CACHE_EDIT',
         'path': NAME, 'pins': pins, 'owner': 'same p6_paired_http_preflight cache author / Root',
         'measured_cause': 'Strict Mypy003: Core200 contract_family imports MARKET_EXCHANGE_MODELS_ORIGINALS absent in HTTP199 exchange_models; its sole first-party clock input is held.',
         'permitted': 'Copy exact reviewed Core200 dependency bytes in cache proposal only; no authored edit.',
         'unchanged': 'All original cache-only limits; no physical source, new scope grant, network, runtime or phase acceptance.',
         'next': 'Requalify complete import and capture closure; preserve original static failure and exact source identities.'}
raw = (json.dumps(claim, indent=2) + '\n').encode('utf-8')
(E / 'CLAIM.json').write_bytes(raw)
ls = before.decode('utf-8').splitlines()
ids = [i for i, l in enumerate(ls) if l.startswith('ANSWER ') and 'PAIRED_HTTP_MARKET_STREAM CURRENT' in l]
assert len(ids) == 1
ls[ids[0]] += (f' ADDENDUM {stamp}: exact eighth dependency {NAME} Core200 '
               f'SHA{pins["Core200"]["sha256"]} authorized CACHECOPY_ONLY before edit, '
               f'claim{sha(raw)}; measured missing original capture export in strict Mypy, '
               'no rule/permission/source/runtime scope expansion.')
ids = [i for i, l in enumerate(ls) if l.startswith('| P6 paired HTTP market stream cache proposal ')]
assert len(ids) == 1
ls[ids[0]] = ls[ids[0]].replace('seven Core200 dependencies exact; contract_family copy addendum before edit', 'eight Core200 dependencies exact; both domain witness copy addenda before edit')
ids = [i for i, l in enumerate(ls) if l.startswith('- المرحلة٦ مفتوحة.')]
assert len(ids) == 1
ls[ids[0]] += ' أُضيف اعتماد أصلي ناقص إلى حجز مقترح البث بعد أن كشفه فحص الأنواع، دون توسيع الصلاحيات.'
after = ('\n'.join(ls) + '\n').encode('utf-8')
assert hp.read_bytes() == before and out(W, 'rev-parse', 'HEAD') == OLD
(E / 'HF-before.md').write_bytes(before)
hp.write_bytes(after)
oid = git(W, 'hash-object', '-w', '--stdin', data=after).decode().strip()
out(W, 'update-index', '--cacheinfo', '100644,' + oid + ',docs/HANDOFF.md')
assert out(W, 'diff-index', '--cached', '--no-renames', '--name-only', OLD, '--') == 'docs/HANDOFF.md'
tree = out(W, 'write-tree')
head = git(W, 'commit-tree', tree, '-p', OLD,
           data=b'Claim exact market exchange-model dependency before cache join\n').decode().strip()
out(W, 'update-ref', 'refs/heads/' + BR, head, OLD)
out(W, '-c', 'pack.window=0', 'push', '--no-thin', 'origin', 'HEAD:refs/heads/' + BR)
assert out(W, 'ls-remote', 'origin', 'refs/heads/' + BR).split()[0] == head
result = {'head': head, 'parent': OLD, 'tree': tree, 'claim_sha256': sha(raw),
          'dependency': pins['Core200'], 'status': 'REMOTE_VERIFIED_CLAIM_BEFORE_EDIT'}
raw = (json.dumps(result, indent=2) + '\n').encode('utf-8')
(E / 'RESULT.json').write_bytes(raw)
print(json.dumps(result, indent=2), flush=True)
print('RESULT_SHA256', sha(raw), flush=True)
