from pathlib import Path
import json
import subprocess

ROOT = Path('C:/Users/NSDAA/CRYPTO')
Q = ROOT / '.cache/p6-full-closure/p5-gate-write-profile-20261107'
WORK = ROOT / '.claude/worktrees/p5-native-gate-write-profile'
BRANCH = 'codex/p5-native-gate-write-profile'
BASE = 'a74eb7203'

def git(work, *args):
    return subprocess.check_output(['git', '-c', 'core.fsmonitor=false', *args], cwd=work, encoding='utf-8').strip()

def finish(work, branch, message):
    subprocess.run(['git', 'diff', '--check'], cwd=work, check=True)
    subprocess.run(['git', 'add', '--', 'docs/HANDOFF.md'], cwd=work, check=True)
    subprocess.run(['git', 'commit', '-m', message], cwd=work, check=True)
    subprocess.run(['git', 'push', 'origin', branch], cwd=work, check=True)
    head = git(work, 'rev-parse', 'HEAD')
    assert git(work, 'ls-remote', 'origin', 'refs/heads/' + branch).split()[0] == head
    return head

assert git(ROOT, 'status', '--porcelain') == '' and not WORK.exists()
base = git(ROOT, 'rev-parse', BASE)
Q.mkdir(exist_ok=False)
claim = {
    'owner': 'Root source / UID nonauthor review / win-naji; SAME PR134 continuation',
    'base': base, 'branch': BRANCH, 'temporary_copy': str(WORK),
    'effective_scope': 'P5 E7/E17 AM5 and original SI5; expected peer/limits DATA producer only, not write permission',
    'preflight': 'implementation-inputs/write-channel-producer-preflight-20261107/PRODUCER_PREFLIGHT.json, SHA5cbe7850241322518ce7917de7988e21c0528cba8dab48271bd084a705242ec2',
    'source_lease': ['src/trader/sys/service/sbox_channel.py (new class/import only; all old named nodes exact)', 'tests/unit/service/test_sbox_write_profile.py (NEW WHOLE module)'],
    'decision': 'Separate closed NativeGateWriteProfile source view over SAME exact NativeImageChannelProfile/Settings/Clock. Reuse only actual Root-protected expected-peer/frame-limit DATA. Existing policy/purposes/parser/read/stream behavior exact; original SignedVenueClient/SoftwareLiveLock/native SafeBox still sole consumed write transport and authorizers.',
    'budgets': 'Actual registered EXEC_GATE_WRITE_TIMEOUT_MS for connect; metadata observation retains original stricter read bound, caller send_by/deadline remains original. No invented defaults or broader read profile.',
    'lifetime': 'No second pool/executor/profile file/publisher/actor. Same original native metadata borrower; check actual Settings/Clock/owner and revocation before/after await. Bootstrap owns original metadata retirement.',
    'preserve': ['IMAGE and policy bytes', 'NativeReadOpener two purposes', 'SignedVenueClient and whole original tests', 'SoftwareLiveLock phase checks', 'slot/LIVE/HUMAN/Guard/allowlist', 'all original source/test AST'],
    'acceptance': 'Exact source/static/inverse/selector preflight; meaningful same-owner/data/budget/revocation and original client closed controls, one bounded native run and nonauthor review before handback. No factory/phase acceptance.',
    'remaining': 'Actual software PassedPhaseSource/per-venue factory and native accepted effects remain open; missing phase source stays closed.',
    'full_gate_released': False,
}
(Q / 'CLAIM.json').write_text(json.dumps(claim, indent=2) + '\n', encoding='utf-8')
body = ('CLAIM BEFORE SOURCE: Root owns ONLY sbox_channel.py new NativeGateWriteProfile/import (all old named nodes exact) +NEW WHOLE test_sbox_write_profile.py; UID keeps Admin/app repair. '
        'Original SignedVenueClient already implements writes, so no new LinkOpener/transport/pool. Separate closed profile view borrows SAME actual NativeImageChannelProfile/Settings/Clock and protected expected-peer/frame DATA; policy bytes/two read purposes/parser/opener stay exact. '
        'Original registered write timeout supplies connect; original read bound may constrain metadata observation; caller send_by/deadline and client/software/SafeBox guards unchanged. '
        'No metadata-as-slot/LIVE approval, second owner/publisher or favourable phase fact. Source/static/inverse controls then one focused native run +UID nonauthor review; samePR134 handback, no newPR/fullgate/phase acceptance. '
        'Canonical claim .cache/p6-full-closure/p5-gate-write-profile-20261107/CLAIM.json; missing actual PassedPhaseSource/default lanes remain explicit.')

def insert(path, main):
    prior = path.read_bytes()
    text = prior.decode('utf-8')
    anchor = '## Now (current entries only)\n\n' if main else '## Now\n\n'
    table = '| PR | Exact head | Source status and dependency |\n|---|---|---|\n' if main else '| Task | Owner | Current status |\n| --- | --- | --- |\n'
    assert text.count(anchor) == text.count(table) == 1
    text = text.replace(anchor, anchor + '- **P5 closed native gate-write profile CURRENT:** ' + body + '\n', 1)
    text = text.replace(table, table + '| P5 closed native gate-write profile | Root source / UID review / win-naji | ' + body + ' |\n', 1)
    assert path.read_bytes() == prior
    path.write_text(text, encoding='utf-8', newline='\n')

insert(ROOT / 'docs/HANDOFF.md', True)
main = finish(ROOT, 'main', 'docs: claim native write profile data view over original transport')
subprocess.run(['git', 'worktree', 'add', '-b', BRANCH, str(WORK), base], cwd=ROOT, check=True)
insert(WORK / 'docs/HANDOFF.md', False)
head = finish(WORK, BRANCH, 'docs: claim closed write profile before source on same PR134 continuation')
(Q / 'CLAIM_COMMIT.json').write_text(json.dumps({'main': main, 'claim_head': head, 'source_base': base, 'branch': BRANCH}, indent=2) + '\n', encoding='utf-8')
print(json.dumps({'main': main, 'claim_head': head, 'source_base': base}), flush=True)
