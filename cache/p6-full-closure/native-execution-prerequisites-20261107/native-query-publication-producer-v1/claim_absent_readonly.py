import json
from pathlib import Path
import subprocess

root = Path('C:/Users/NSDAA/CRYPTO/.claude/worktrees/p5-native-query-publication')
q = Path(__file__).parent / 'order-absence-preflight'
q.mkdir(exist_ok=True)
path = root / 'docs/HANDOFF.md'
text = path.read_text(encoding='utf-8')
old = 'Next: Root reviews the coherent remedy, P6 binds the actual captured Source/full publisher, then a released affected native scope.'
new = ('Root has source-only accepted the evidence consistency remedy; formal review follows. Coherent d7cbc is released to P6 for development integration. '
       'E11 now claims READ-ONLY genuine order ABSENT producer preflight in this same task. '
       'Trace original absence proof, previous-read lifetime, native journal/machine and missing pending consumer; propose a minimum scope before any product edit. '
       'The d7cbc packet and native18 stay frozen and held. P6 retains actual Source/full publisher work; no POSITION_ABSENT financial mirror is treated as order evidence.')
assert text.count(old) == 2
text = text.replace(old, new)
old = 'Root review and released affected native checks are next; no phase acceptance.'
new = ('Root source-only accepts the evidence remedy, with formal review and released native18 still pending. '
       'E11 claims the next READ-ONLY order ABSENT producer preflight; P6 keeps Source/full publisher custody. No new native, product edit or phase acceptance.')
assert text.count(old) == 1
text = text.replace(old, new)
path.write_text(text, encoding='utf-8', newline='\n')
(q / 'CLAIM.json').write_text(json.dumps({'owner': 'E11 under Root same E3/E13 task', 'kind': 'READONLY', 'source': 'd7cbc1f704ffb8eec262ffd9b3822f509f669a06', 'plan': 'a370c679 E3/E13/E17/AM5', 'goal': 'Minimum actual normal-order ABSENT producer and real captured-history proof/pending consumer contract', 'prohibited': ['product edits', 'native runs', 'fake QUERY/STREAM', 'conflating POSITION_ABSENT financial data', 'new branch/memory'], 'native18': 'frozen HOLD'}, indent=2) + '\n', encoding='utf-8')
for args in (['add', '--', 'docs/HANDOFF.md'], ['commit', '-m', 'Claim same-task read-only order absence producer preflight'], ['push', 'origin', 'codex/p5-native-query-publication']):
    subprocess.run(['git', '-C', str(root), *args], check=True)
