from pathlib import Path
import datetime
import hashlib
import json
import subprocess

R = Path('C:/Users/NSDAA/CRYPTO')
C = R / '.cache/claude-85437152/si8'
BASE = '2ab432a65a23dc9fb0f77b55489b8b9e5380c4c8'
BRANCH = 'claude/p5-si8-compose'
W = R / '.claude/worktrees/si8-root-pair-client'
assert not W.exists()
assert subprocess.check_output(['git', '-c', 'core.fsmonitor=false', 'rev-parse', BRANCH], cwd=R).decode().strip() == BASE
assert hashlib.sha256((R / '.cache/si-design/PLAN.md').read_bytes()).hexdigest() == '7298b6ecc32f4abc5b5f92438d3ed884bdc7083eec78ad4e242e830184e27d5d'
for name, sha in [('UID_PAIR_WRAPPER_PREFLIGHT.json', 'ea2ceb84172dc2548b6fc1c6ecd3dfa1e2c2e9aac6d255355af931b1549cd961'), ('UID_PAIR_CONDITIONAL_DECISION_PROPOSAL.json', '505b2d413297c37d834d1396d3b6c0a98698fd2d5dbe7b934177f5c92a2781c3')]:
    assert hashlib.sha256((C / name).read_bytes()).hexdigest() == sha
claim = {
    'format': 'root.si8.exact-pair-client.claim.v1',
    'owner': 'Root01a187fc + UID conditional server successor / win-naji',
    'branch': BRANCH, 'base': BASE, 'worktree': str(W),
    'effective_plan_sha256': '7298b6ecc32f4abc5b5f92438d3ed884bdc7083eec78ad4e242e830184e27d5d',
    'effective_scope': 'Existing SI8/4.4/4.8 trusted Root pair list/approve/reject exact preview; Linux-only and Q-SI3-1/A3 unchanged. User5/6 priority. No new secret/schema/vault/Core write or later phase.',
    'root_files': {'deploy/router/supervisor_image.py': '_wrapper safebox closed pair branch +new _sbox_pair +finite module protocol; old init/import/vps/role bodies held', 'deploy/router/safebox_state.py': 'NEW fixed pair-only plain no-FD frame/typed public preview/y-n/unknown flow using original role/source/peer/stamp/clock/bounds; old import/init bodies held', 'tests/unit/deploy/test_safebox_pair_client.py': 'NEW whole client/control tests', 'src/trader_safebox/data/MANIFEST.toml': 'ONLY actual changed code/test rows required by original manifest after handback'},
    'uid_files': {'src/trader_safebox/approve/pairing.py': 'list_root Root-only expected_ref; approve_root/reject_root strict old or conditional args; _decide precise conditional branch/helper using existing actual request_id PK, current clock under owned SQL turn, exact pending/unexpired predicates/rowcount1; old web/code-only flow held', 'tests/safebox/approve/test_pairing.py': 'WHOLE existing Root-list schema adaptation only when actual new internal expected_ref requires it; retain privacy/oracles', 'tests/safebox/approve/test_pairing_root_reference.py': 'NEW whole actual same-database conditional preview identity tests'},
    'coordination': 'Root alone commits/updates branch HF/MANIFEST. UID edits ONLY own files and returns immutable diff/proof without git stage/commit; no same-file edits. Canonical cache/memory only. Existing standalone page926 is DIFFERENT/older and untouched.',
    'transport': 'Current persistent root.sock cannot reuse import _exchange three SCM_RIGHTS/EOF wait. No FD plain one bounded correlated frame, own close. No retry after possible decision send; result UNCONFIRMED on observer/peer loss. Exact retained Root request_id never printed; displayed code/source/device/age only.',
    'held': 'Actual Kernel hash8aa667 unchanged absent concrete Kernel delta. No source function move/split/rename, no schema/web/token/cookie/device-finish/financial permission change, no real device approval, SMTP/paid/LIVE/router acts.',
    'reuse': '2ab/43b delivered composition/review/native debts retained; source readonly packets ea2ceb84/505b2d41; no repeated original passed checks without changed input. Final current gates/review/IMAGE/release/deployment/full5/6 acceptance owed.'
}
(C / 'ROOT_PAIR_CLIENT_ENGINEERING_CLAIM.json').write_text(json.dumps(claim, indent=2) + '\n', encoding='utf-8', newline='\n')
stamp = datetime.datetime.now(datetime.UTC).strftime('%Y-%m-%d %H:%M UTC')
line = f'ANSWER {stamp} TO UID/E11/RECON: CLAIM BEFORE SOURCE Root resumes existingclaude/p5-si8-compose exact2ab (not older page926), canonicaltemp si8-root-pair-client, effectiveSIplan7298b6ec/4.4+4.8+SI8+SI-FV/Linux/QSI3A3 held. Root exactIMAGE _wrapper/newpair protocol+new safebox_state closed plain noFD one-frame client/newwholedeploytest/MANIFEST actualrows; UID disjoint Pairing4nodes+conditionalhelper/existingwholepairtest+NEWrootreferencetest. EXISTINGactualrequest_id PK used INTERNAL expected_ref afterpublicpreview/y-n, neverprinted; sameSQL pending/unexpired conditionalrowcount and sameoriginaldaemon/role/source, no wrong-code-reuse/unknown retry. No schema/newsecret/Kernel delta/web/cookie/finance/rootRuntimepermission/actualdevice/SMTP/LIVE/useract. Root soleGit/HF/MANIFEST writer, UID file-only handback; no functionmove/split or testsignaturewaiver. Exactclaim ROOT_PAIR_CLIENT_ENGINEERING_CLAIM.json; preflights ea2ceb84/505b2d41 reused. SourceKitbcf/ZIP2adc independentreviewCLOSED0 24faa66c/closedpacketb5c788c0, onlySOURCE; actualU0/U1/modes/log/ACKsize/wholeexit andpartial01debtHOLD remain. RootP6 A/B ongoing; ReconP5 currentsharedsetup14preP4 failures ownsactualcause, E11readonlypeer/historyhelp. Full5/6OPEN.\n'
for repo in (R,):
    hf = repo / 'docs/HANDOFF.md'
    before = hf.read_bytes()
    text = before.decode('utf-8').replace('\r\n', '\n')
    anchor = '## Now (current entries only)\n'
    assert text.count(anchor) == 1
    text = text.replace(anchor, anchor + '\n' + line, 1)
    rows = text.splitlines(keepends=True)
    hits = [i for i, row in enumerate(rows) if row.startswith('| P5 SI8 safe-box page composition |')]
    assert len(hits) == 1
    rows[hits[0]] = '| P5 SI8 safe-box page composition | Root01a187fc client / UID conditional server / win-naji | Delivered2ab/43b composition and old gates/review retained. NOW CLAIMED missing Root pair CLI on EXISTING claude/p5-si8-compose/base2ab, finite Root/UID file leases in ROOT_PAIR_CLIENT_ENGINEERING_CLAIM.json; Root sole Git/HF/MANIFEST writer. Source not authored yet. Remaining router/fullintegrated gates/actualIMAGE and later key/account/limits/mail/DEVICE_PAIRED obligations remain OPEN. No actualdevice/router/LIVE act. |\n'
    kit_hits = [i for i, row in enumerate(rows) if row.startswith('| P6 Route B rendered RouterOS kit and closed driver protocol |')]
    assert len(kit_hits) == 1
    rows[kit_hits[0]] = '| P6 Route B rendered RouterOS kit and closed driver protocol | Root01a187fc / E11 source / UID independentreview / win-naji | CurrentSourcebcf/ZIP2adc reviewed CLOSED0_SOURCE_ONLY24faa66c, closedpacketb5c788c0; immutable per-EACHremove field/ID fix preserves knownlegitimateprefix/uncertainty. No currentnative/operator readiness: U0/U1 actualgetters/modes/log/censuses/actualACKsize/wholeexit/partial01 debtHOLD. RootSource61pathA/B inprogress; protectedwindowNOTOPEN/no usercommand now. |\n'
    text = ''.join(rows)
    assert hf.read_bytes() == before
    hf.write_text(text, encoding='utf-8', newline='\n')
    for args in (['diff', '--check'], ['add', '--', 'docs/HANDOFF.md'], ['commit', '-m', 'Claim trusted SI8 pairing client and original request binding'], ['push', 'origin', 'main']):
        subprocess.run(['git', '-c', 'core.fsmonitor=false', *args], cwd=repo, check=True)
subprocess.run(['git', '-c', 'core.fsmonitor=false', 'worktree', 'add', str(W), BRANCH], cwd=R, check=True, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE)
hf = W / 'docs/HANDOFF.md'
before = hf.read_bytes()
text = before.decode('utf-8').replace('\r\n', '\n')
assert text.count('## Now (current entries only)\n') == 1
text = text.replace('## Now (current entries only)\n', '## Now (current entries only)\n\n' + line, 1)
rows = text.splitlines(keepends=True)
hits = [i for i, row in enumerate(rows) if row.startswith('| P5 SI8 safe-box page composition |')]
assert len(hits) == 1
rows[hits[0]] = '| P5 SI8 safe-box page composition | Root01a187fc client / UID conditional server / win-naji | Existing2ab composition delivered/reviewed, not pending oldPR106. NOW CLAIMED Root pair CLI+exact original request decision, effectiveplan7298 and finite Root/UID file leases in ROOT_PAIR_CLIENT_ENGINEERING_CLAIM.json. Root sole Git/HF/MANIFEST writer, source not authored yet. Meaningful source/native/gates/review/IMAGE/release and remainingSI8 obligations OPEN; no actualdevice/router/LIVE act. |\n'
text = ''.join(rows)
assert hf.read_bytes() == before
hf.write_text(text, encoding='utf-8', newline='\n')
for args in (['diff', '--check'], ['add', '--', 'docs/HANDOFF.md'], ['commit', '-m', 'Claim exact preview pairing client on existing SI8 source branch'], ['push', 'origin', BRANCH]):
    subprocess.run(['git', '-c', 'core.fsmonitor=false', *args], cwd=W, check=True)
print('ROOT_PAIR_CLIENT_CLAIMED', str(W))
