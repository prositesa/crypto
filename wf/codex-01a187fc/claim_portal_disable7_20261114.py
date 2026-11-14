from pathlib import Path
import datetime
import hashlib
import json
import subprocess

R = Path('C:/Users/NSDAA/CRYPTO')
B = R / '.cache/p6-full-closure/canary-schedule-20261113/startup-vertical-source-lease-v1'
H = B / 'portal-http-runtime-next-v1'
E = H / 'disable-source7-claim-v1'
W = R / '.claude/worktrees/p6-portal-disable'
branch = 'codex/p6-portal-disable'
base = 'eac16910fcc11937737b91b04b05c3be77bc7161'
sha = lambda raw: hashlib.sha256(raw).hexdigest()
assert not E.exists() and not W.exists() and W.resolve().is_relative_to(R.resolve())

def git(*args, cwd=R):
    return subprocess.check_output(['git', *args], cwd=cwd).decode('utf-8').strip()

assert git('branch', '--show-current') == 'main' and not git('status', '--porcelain')
assert subprocess.run(['git', 'show-ref', '--verify', '--quiet', 'refs/heads/' + branch], cwd=R).returncode == 1
assert not git('ls-remote', '--heads', 'origin', branch)
dp = H / 'disable-next-preflight-v1/DELTA_DECISIONS.json'
dr = dp.read_bytes()
assert sha(dr) == '1a1fed135113c0fda10d15c7d71ec48938e3075a96c4c6c7fb0fd5efc5a6c2d7'
d = json.loads(dr)
assert sha((H / 'disable-next-preflight-v1/QUALIFICATION.json').read_bytes()) == 'e9b04eac1f9de2c8b156e29d75995e98ff7e73e3fbe497e7a41a350d3f811425'
paths = d['exact_claim_7']
assert len(paths) == len({p['path'] for p in paths}) == 7
entries = {n.decode('utf-8') for n in subprocess.check_output(['git', 'ls-tree', '-rz', '--name-only', base], cwd=R).split(b'\0') if n}
assert len(entries) == 2542 and 'deploy/router/bootstrap.toml' not in entries
before = {}
for row in paths:
    n = row['path']
    assert n != 'deploy/router/bootstrap.toml'
    if row['exists_before']:
        data = subprocess.check_output(['git', 'show', base + ':' + n], cwd=R)
        assert sha(data) == row['before_sha256']
        before[n] = data
    else:
        assert n not in entries
stamp = datetime.datetime.now(datetime.timezone.utc).isoformat()
claim = {
    'utc': stamp, 'owner': 'RootCodex01a1d35d-6f16/win-naji; /root/p6_safebox_failure source7/ownTaskGitHF, Root review/main/gates/merges',
    'task': 'One existing provider.disable consumer through paired HTTPS POST, original native Core and original HUMAN journal/precondition',
    'branch': branch, 'worktree': str(W), 'base': base, 'base_tree': '02de727b1d2d6037ed7565a31139b5a19edb4be9', 'base_count': 2542,
    'preflight': 'e9b04eac1f9de2c8b156e29d75995e98ff7e73e3fbe497e7a41a350d3f811425', 'decisions': sha(dr),
    'paths7': paths, 'scope': d['path_ownership'],
    'HTTP': d['closed_HTTP_input'], 'mapping': d['decision_1_HTTP_mapping'], 'same_loop_bound': d['decision_2_consumption_scope'],
    'security_effect_order': 'Original security owner and same original custody. Final open-connection await, original native peer/endpoint check, then fresh original paired_write+current cookie/stored-CSRF/generation checks and lookup DeviceRecord.token_digest, encode fixed AdminWriteV2 brain.provider.disable changes=(), writer.write with no await gap. No stored device/grant/auth DTO/callback or retry of escaped/unknown send. Original source declarations must cover actual WRITE delegate chain before use.',
    'fixed': 'Domain/adminwire/devices/CoreServer/BrainAdmin/Runtime source fixed. Existing read and pair behavior/old52 business bodies/payloads/oracles fixed, except explicitly claimed finite2 role DATA entries from canonical original source tuple in one fixture file. No pristine/native UID1001/1002 credit from DATA. App remains ASGI-only, no listener/default/TLS/SSE/assets/other verb/other writes or new packages/schema/lock/primitive.',
    'architecture': 'Root-owned explicit WRITE permission as part of these two named architecture paths is delegated within this claim. First measure original scanner actual findings/counts, then exact two original native network callsites and one disable WRITE purpose/consumed frame/auth provenance. Preserve READ controls and unrelated capability refusal; do not only raise a count or add broad STREAM/network allowance. No scanner/conftest/canonical gate tool edits.',
    'workflow': 'Own taskW Git/index/HANDOFF only; update current own Now/row/Arabic summary with every meaningful source/result commit, push/remote verify. Explicit SOURCEWIP/staticRED/runtimeUNRUN stays not ready. One draft PR after concrete source batch. Parent Root owns later integrated batch review/gate dispatch/main merge queue; no per-slice independent-review wait.',
    'execution': 'No product/test/helper imports on Windows; AST/compile/exact static allowed, no pytest/Docker/native/router/provider/paid/LIVE/deploy without Root dispatch. Evidence/workflows only existing canonical R/_wf and H/disable-author-v1; no second project memory/cache. No outside7 edit without new proved Root claim extension.',
    'start': 'HOLD until claim pushed on main/task and original sync invoked, then actionable Root source release.',
    'effective': 'Reuse e9b04 exact six plan/amendment pins with no authority change; early L12/B11 basic consumer, P9/P17 remain their existing owners. No Core exchange write or live/paid authority.',
}
hp = R / 'docs/HANDOFF.md'
raw = hp.read_bytes()
text = raw.decode('utf-8')
nl = '\r\n' if '\r\n' in text else '\n'
assert 'PORTALDISABLE7 CLAIM' not in text
row_prefix = '| P6 paired provider disable consumer |'
assert row_prefix not in text
lines = text.replace('\r\n', '\n').splitlines()
idx = lines.index('## Now (current entries only)')
entry = (f'ANSWER {stamp} TO ROOT / CODEX-P5: PORTALDISABLE7 CLAIM; RootCodex01a1d35d-6f16/win-naji +SBoxsource7, '
    f'{branch}/p6-portal-disable fromHTTPdoccarriereac16910/T02de727b/count2542. Preflighte9b04+decisions1a1fed '
    'same effective6 owner early L12/B11; one concrete existing provider.disable consumer, no broader framework. '
    'Exact7 paths/BEFORE hashes in HTTP/disable-source7-claim-v1/CLAIM.json; source NOT STARTED pending pushed '
    'claim/originalsync/Root release. Fixed POST path provider, exactbody if_settings_sha256 from existing GET, '
    'fixed disable/changes=(); actual original Core verifies SHA and records HUMAN before state update. '
    'Fresh SAMEcustody/pairedwrite/currentcookie+CSRF+generation/tokenDigest AFTER final peerawait and native '
    'endpoint check, no-await to first frame/no cached grant/authDTO/callback/retry. Valid correlated original '
    'refusal409+existing fixed public body; CURRENT/APPLIED200; original admission/malformed/HOLD/transport '
    'mapping stays, unknown send503 not acknowledgement. Serialization is same eventloop only, no cross-thread '
    'transaction/lock expansion. Security WRITE source closure and exact consumed-path architecture controls '
    'must be added explicitly, not count-only grant. Source3prod+one fixture finite2+newtest+Rootarch2 only; '
    'old52 business oracles/read/pair/domain/devices/CoreServer/BrainAdmin/Runtime fixed. RoleDATA adaptation '
    'does not qualify native1001/1002; no listener/TLS/assets/SSE/other writes/newpackages or release authority. '
    'SBox owns onlytaskW/source7/GitHF; Root main/review/gates. HTTP current component originalPG thenfirst66 '
    'underGate exclusiveHTTPW; its1+73/0e5f and Portal64A/B/0ab receipts remain frozen. VERSION29 active '
    'separate source WIP/Draft196/IRopen3/static debt; no SourceScope collision or paid/live/router act. '
    'Native/default/cohort/earlyconsumers/VERSION/fullgates/review/verifiedmerges/release/deploy/full6 OPEN; '
    'real signins/Kimi/captures/canaries/probes BLOCKEDP7P8. Shared existingmemory8ac2 updated in place, '
    'mirrorUNCONFIRMED; originalsync20616partial0 and51615LOCKHELD1, no deletion waiver/lockbreak.')
lines[idx+1:idx+1] = ['', entry, '']
ids = [i for i, line in enumerate(lines) if line.startswith('| P6 actual browser HTTP pairing and private read |')]
assert len(ids) == 1
lines.insert(ids[0], row_prefix + ' RootCodex01a1d35d-6f16 / SBox source7/ownTaskGitHF / win-naji; codex/p6-portal-disable | CLAIM7 on eac169/2542, preflighte9b04/decisions1a1fed. One fixed disable POST/HUMAN/precondition/currentDevice afterpeer; no genericwrite/authDTO/retry. Source NOT STARTED pending pushedclaim/sync/Root release; native/default/IR/gates/full6 OPEN. |')
end = lines.index('## Now (current entries only)')
ids = [i for i, line in enumerate(lines[:end]) if line.startswith('- نجح فحص ربط البوابة في الجزأينA وB بـ١٢٥٣٦ اختبارًا لكل جزء.')]
assert len(ids) == 1
lines[ids[0]] += ' حُجز مستهلك تعطيل المزوّد من البوابة وفق الأمر الأصلي وتحقق الجهاز عند الإرسال؛ لم يبدأ مصدره بعد، ولا أمر تداول أو صلاحيةLIVE.'
assert hp.read_bytes() == raw and not git('diff', '--cached', '--name-only')
E.mkdir()
for n, data in before.items():
    p = E / 'BEFORE' / n
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_bytes(data)
(E / 'BEFORE_MAIN_HANDOFF.md').write_bytes(raw)
(E / 'CLAIM.json').write_text(json.dumps(claim, ensure_ascii=False, indent=2) + '\n', encoding='utf-8', newline='\n')
new = (nl.join(lines) + nl).encode('utf-8')
hp.write_bytes(new)
subprocess.run(['git', 'add', '--', 'docs/HANDOFF.md'], cwd=R, check=True)
assert git('diff', '--cached', '--name-only') == 'docs/HANDOFF.md'
subprocess.run(['git', 'commit', '-m', 'docs(p6): claim one paired native provider disable consumer'], cwd=R, check=True)
subprocess.run(['git', 'push', 'origin', 'main'], cwd=R, check=True)
mainhead = git('rev-parse', 'HEAD')
assert git('ls-remote', 'origin', 'refs/heads/main').split()[0] == mainhead
subprocess.run(['git', 'worktree', 'add', '-b', branch, str(W), base], cwd=R, check=True, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE)
assert git('branch', '--show-current', cwd=W) == branch and not git('status', '--porcelain', cwd=W)
for n, data in before.items():
    assert (W / n).read_bytes() == data
(W / 'docs/HANDOFF.md').write_bytes(new)
subprocess.run(['git', 'add', '--', 'docs/HANDOFF.md'], cwd=W, check=True)
assert git('diff', '--cached', '--name-only', cwd=W) == 'docs/HANDOFF.md'
subprocess.run(['git', 'commit', '-m', 'docs(p6): initialize isolated paired disable task claim'], cwd=W, check=True)
subprocess.run(['git', 'push', '-u', 'origin', branch], cwd=W, check=True)
head = git('rev-parse', 'HEAD', cwd=W)
assert git('ls-remote', 'origin', 'refs/heads/' + branch).split()[0] == head
assert not git('status', '--porcelain', cwd=W)
(E / 'RESULT.json').write_text(json.dumps({'main_claim': mainhead, 'task_claim': head, 'branch': branch, 'worktree': str(W), 'source_base': base, 'paths7': [row['path'] for row in paths], 'source_not_started': True, 'next': 'original sync invocation then Root source release'}, indent=2) + '\n', encoding='utf-8', newline='\n')
print('PORTAL_DISABLE7_CLAIM_PUSHED_MAIN_AND_TASK', mainhead, head)
