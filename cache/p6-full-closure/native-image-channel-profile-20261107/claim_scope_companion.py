from pathlib import Path
import importlib.util
import json
import subprocess

ROOT=Path('C:/Users/NSDAA/CRYPTO')
WORK=ROOT/'.claude/worktrees/p5-native-channel-scope'
BRANCH='codex/p5-native-channel-scope'
BASE='6b7aafb1259645126573b8119865c440408c4a5a'
assert not WORK.exists()
assert subprocess.run(['git','show-ref','--verify','--quiet','refs/heads/'+BRANCH],cwd=ROOT).returncode==1
subprocess.run(['git','worktree','add','-b',BRANCH,str(WORK),BASE],cwd=ROOT,check=True)
spec=importlib.util.spec_from_file_location('record',ROOT/'.cache/continuation-20261024/record_terminal_20261105.py'); mod=importlib.util.module_from_spec(spec); spec.loader.exec_module(mod)
path=WORK/'docs/HANDOFF.md'; lines=path.read_text(encoding='utf-8').splitlines()
prefix='- **P5 E17 restored execution inputs CURRENT'
rows=[l for l in lines if l.startswith(prefix)]; assert len(rows)==1
claim=(' ROOT SCOPE COMPANION CLAIM BEFORE SOURCE, Root01a187fc / win-naji, main4de9d85d5: ONLY tests/architecture/rules/scope.py and WHOLE tests/architecture/test_tripwires.py on codex/p5-native-channel-scope. '
 'Base6b7aafb12 preserves UID original source; no runtime source edits. Exact consumer sbox_channel896bce80 has two SCOPE-NET nodes: socket metadata import and fixed open_unix_connection. '
 'Applicable P5 AM5 (2160/2181/2182), SI4/SI5 fixed peer matrix and actual PA1: only gate.read/stream.attach at /run/trader-sbox/sbox.sock with genuine policy/native peer checks. '
 'No scanner relaxation, no remote/write/secret/process/readiness/slot/GO-LIVE grant, no safebox MANIFEST change. '
 'Add exact two finding grants with closed count/node/endpoint companion controls; run meaningful original architecture qualification, obtain integrated nonauthor review, and ordinary-integrate into same PR134 continuation. '
 'Root owns these2 files exclusively until release. UID/P6/E11/Claude source leases remain separate. No new PR/project memory and no inherited/full-phase acceptance transfer.')
changes=[(prefix,rows[0]+claim)]
table=[l for l in lines if l.startswith('| P5 E17 restored execution inputs |')]
assert len(table)==1
changes.append(('| P5 E17 restored execution inputs |',table[0][:-2]+claim+' |'))
newhead=mod.update(WORK,BASE,'docs: claim precise native channel scope companion before source edits',changes,
 '- ROOT بدأت ربط التصريح المعماري المحدد لاتصال Core المحلي بالخزنة؛ المصدر الأصلي لصاحبه محفوظ، والتعديل محصور في التصريح وفحصه.',True)
(ROOT/'.cache/p6-full-closure/native-image-channel-profile-20261107/SCOPE_COMPANION_CLAIM.json').write_text(json.dumps({'branch':BRANCH,'worktree':str(WORK),'base':BASE,'claim_head':newhead,'files':['tests/architecture/rules/scope.py','tests/architecture/test_tripwires.py'],'phase_accepted':False},indent=2)+'\n',encoding='utf-8')
