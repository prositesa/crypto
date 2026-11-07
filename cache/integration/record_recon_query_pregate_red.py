from pathlib import Path
import json
import subprocess

R = Path('C:/Users/NSDAA/CRYPTO')
W = R / '.claude/worktrees/p5-native-reconciliation-runtime'
Q = R / '.cache/p6-full-closure/native-execution-prerequisites-20261107/native-position-absence-preflight-v1/physical-pass-publisher-v1/query-first-reception-v1'
head = subprocess.check_output(['git', 'rev-parse', 'HEAD'], cwd=W, text=True).strip()
assert head == 'd860cee9039e32b51dd9cdee601582b2a1ddb92d'
assert not subprocess.check_output(['git', 'status', '--porcelain'], cwd=W)
raw = (Q / 'PRE_GATE.log').read_text(encoding='utf-8')
assert 'PREGATE RED' in raw and 'test_account_seed.py:655' in raw
p = W / 'docs/HANDOFF.md'
old = p.read_bytes()
lines = old.decode('utf-8').splitlines()
indexes = [i for i, line in enumerate(lines) if line.startswith('SOURCE_WIP / NATIVE_UNRUN. recon_takeover successor')]
assert len(indexes) == 1
claim = lines[indexes[0]]
remove = 'Next Root integrated source review, exactclean pregate+printed affected all-owner leg after explicit gate release; send precise original position_absence_pending cut supplement and ALGO Desk prepared API before any extra-file edit.'
add = ('Actual source d860cee90 now pushed honestWIP. Mandatory DEFAULT exactclean pregate on d860cee90 is RED: base490734556/479 changed/456py; outside released3, test_account_seed.py:655 lacks positions for _ownership_history and6 source pins stale across test_brain_clock_daemon_relay/test_brain_status_cancel_native against brain_spawn_helper/root_policy/account_homes. Raw PRE_GATE.log retained; no gate/native dispatch/no override, Root notified for file owners/currentmain train. This RED remainsRED, own3 statics do not clear it. Precise POSITION_ABSENCE_CUT_PROPOSAL.json now published, single original position_absence_pending node strictCount replacing raw-host cross-epoch fence, proposed6 nativeUNRUN, no source lease/no edit yet. Next Root source review and owner repair/currentmain train, then exactclean pregate+printed all-owner affected receipt after explicit gate release; precise ALGO Desk prepared/pending proposal before extra-file edits.')
assert claim.count(remove) == 1
claim = claim.replace(remove, add)
lines[indexes[0]] = claim
indexes = [i for i, line in enumerate(lines) if line.startswith('| E13/E17 native reconciliation runtime |')]
assert len(indexes) == 1
lines[indexes[0]] = '| E13/E17 native reconciliation runtime | recon_takeover successor / Root01a187fc / win-naji | ' + claim + ' |'
assert p.read_bytes() == old
p.write_text('\n'.join(lines) + '\n', encoding='utf-8', newline='\n')
subprocess.run(['git', 'diff', '--check'], cwd=W, check=True)
subprocess.run(['git', 'add', '--', 'docs/HANDOFF.md'], cwd=W, check=True)
subprocess.run(['git', 'commit', '-m', 'docs: retain default pre-gate RED and exact owner blockers'], cwd=W, check=True)
proof = json.loads((Q / 'SOURCE_PROOF.json').read_text(encoding='utf-8'))
proof['mandatory_default_pregate'] = {'head': head, 'exit': 1, 'status': 'RED', 'log': 'PRE_GATE.log', 'owner_notification': 'Root notified exact missing positions and6 stale pin findings; no unowned edits', 'whole_scope': '479 changed files/456py against merge-base490734556', 'native_dispatch': 0}
proof['handoff_red_head'] = subprocess.check_output(['git', 'rev-parse', 'HEAD'], cwd=W, text=True).strip()
(Q / 'SOURCE_PROOF.json').write_text(json.dumps(proof, indent=2) + '\n', encoding='utf-8')
print(proof['handoff_red_head'])
