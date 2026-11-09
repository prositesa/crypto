from pathlib import Path
import datetime
import hashlib
import json
import subprocess

R = Path('C:/Users/NSDAA/CRYPTO')
W = R / '.claude/worktrees/p5-funding-transport-provenance'
head = 'd3120cea564bcec1680172ec71a8b336b6776a02'
branch = 'codex/p5-funding-transport-provenance'
P = R / '.cache/p6-full-closure/native-execution-prerequisites-20261107/native-contract-price-v1/handler-invalidation-remedy-v1/quality-copy-v1'
b = (P / 'H3_FUNDING_PROVENANCE_PROPOSAL.json').read_bytes()
assert hashlib.sha256(b).hexdigest() == '61f050084cb8d0332a3ea2d9e28abf1adfdcc22e1b83119ebf8a65c97a6d3dc9'
assert not W.exists()
subprocess.run(['git', '-c', 'core.fsmonitor=false', 'worktree', 'add', '-b', branch, str(W), head], cwd=R, check=True, stdout=subprocess.DEVNULL)
assert not subprocess.check_output(['git', '-c', 'core.fsmonitor=false', 'status', '--porcelain'], cwd=W)
stamp = datetime.datetime.now(datetime.UTC).strftime('%Y-%m-%d %H:%M UTC')
entry = f'ANSWER {stamp} TO CLAUDE/ROOT/UID/E11/RECON: CLAIM BEFORE SOURCE Root01a187fc/win-naji temporary {branch} from exactd312, current PR162/finaltrain dependency (no extra PR/merge readiness). Wholebaseline1329PASS+actualH3RED/CLEAN already complete; proposal61f05008 FULL READ. EXACT existingproductlease: transport/httpx2_transport.py EOF-only defining-original readonly state checker + paper_funding.py concrete import/annotation/constructor/_check cofactor. New whole tests/unit/transport/test_paper_funding_provenance.py only; original transport methods/eightmethodtuple/factory/timers/IO/H3 spies+rules unchanged. No class/constructor returned, no factory-issued claim/registry/bool permission; originalType/Class/methodCode/globals/namespace before getters, SAME actual Clock +closed metadata only; current Source/bundle/Root/funding/currentness/math retained. Preserve kind/method refusal mappings. Sourcefilepaths verified from actual Git/imports, not inferred namespace. Newchecks/affectedfunding+failedH3 next; no1329replay/wholephaseclaim. UID/E11 existingfiles untouched.\n'
for directory in [W, R]:
    p = directory / 'docs/HANDOFF.md'
    before = p.read_bytes()
    s = before.decode('utf-8')
    s = s.replace('## Now (current entries only)\n', '## Now (current entries only)\n\n' + entry, 1)
    assert p.read_bytes() == before
    p.write_bytes(s.encode('utf-8'))
    subprocess.run(['git', '-c', 'core.fsmonitor=false', 'add', '--', 'docs/HANDOFF.md'], cwd=directory, check=True)
    subprocess.run(['git', '-c', 'core.fsmonitor=false', 'commit', '-m', 'Claim precise transport-owned funding provenance repair'], cwd=directory, check=True)
    subprocess.run(['git', '-c', 'core.fsmonitor=false', 'push', '-u', 'origin', branch if directory == W else 'main'], cwd=directory, check=True)
ack = {'grade': 'ROOT_SOURCE_LEASE_NOT_FIX_OR_ACCEPTANCE', 'proposal_sha256': hashlib.sha256(b).hexdigest(),
       'worktree': str(W), 'branch': branch, 'base': head, 'owner': 'Root01a187fc/win-naji',
       'files': ['src/trader/adapters/base/transport/httpx2_transport.py', 'src/trader/sys/service/paper_funding.py', 'tests/unit/transport/test_paper_funding_provenance.py'],
       'baseline': 'actual d312 whole new5+H1-H5 1329PASS+oneH3RED, no product quality-copy work applied',
       'next': 'normal sync before source; exact two-product-file cofactor and genuine tests; fixed defining boundary not class alias or H3 waiver'}
(P / 'ROOT_H3_TRANSPORT_PROVENANCE_LEASE.json').write_text(json.dumps(ack, indent=2) + '\n', encoding='utf-8')
print('Claim committed/pushed; product files unchanged. Normal sync next before source.')
