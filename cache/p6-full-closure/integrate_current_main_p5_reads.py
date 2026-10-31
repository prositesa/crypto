import hashlib
import json
import pathlib
import subprocess
import sys

sys.stdout.reconfigure(encoding='utf-8')
ROOT = pathlib.Path('C:/Users/NSDAA/CRYPTO')
WT = ROOT / '.claude/worktrees/project-status-remaining-dd262f'
E = ROOT / '.cache/claude-85437152/takeover/codex-p5-20261031/e17-native-admin-peer-v1'
def git(*args):
    return subprocess.check_output(['git', *args], cwd=WT)
def run(*args):
    subprocess.run(['git', *args], cwd=WT, check=True)
before = git('rev-parse', 'HEAD').decode().strip()
assert before == 'f72884e8ccd0411b0fe5ca140668c44254cabe14'
main = git('rev-parse', 'origin/main').decode().strip()
assert main == 'e7cd780571b82378c2933cb2051af2b279cc26b3'
assert git('diff', '--name-only', '--diff-filter=U').decode().splitlines() == ['docs/HANDOFF.md']
ready = json.loads((E/'READY.json').read_text(encoding='utf-8'))
for name, wanted in ready['readonly_base_pins'].items():
    assert hashlib.sha256((WT/name).read_bytes()).hexdigest() == wanted, name
text = git('show', f'{main}:docs/HANDOFF.md').decode('utf-8')
old = next(x for x in text.splitlines() if x.startswith('| P5 E17 actual native admin peers |'))
new = '| P5 E17 actual native admin peers | ROOT01a187fc / win-naji; author /root/p6_helper_runtime CACHE-only completed | Source fdfd589f and wrapper-v2 READYf4c3 source-ready/unrun. Current main e7cd/verified Audit76 integrated ordinarily into SAME codex/p5-e17-admin-reads branch; all nine source/runner/broker pins exact, original native failures/passes retained. NEXT adopt sole new test under existing claim565545, pure freeze/bind then actual Core1001/Portal1002 witness. ARM/full gates/SIZE/review/PR/full E17 remain OPEN. |'
text = text.replace(old, new)
(WT/'docs/HANDOFF.md').write_bytes(text.encode('utf-8'))
run('add', 'docs/HANDOFF.md')
run('diff', '--cached', '--check')
run('commit', '-m', 'merge(main): integrate verified audit dependency into admin reads')
head = git('rev-parse', 'HEAD').decode().strip()
proof = {'before':before, 'main':main, 'head':head, 'readonly_nine_pins_held':ready['readonly_base_pins'], 'only_conflict':'docs/HANDOFF.md', 'native_executed':False, 'phase_closed':False}
(E/'main-integration.json').write_text(json.dumps(proof,indent=2)+'\n',encoding='utf-8')
run('push', 'origin', 'HEAD:codex/p5-e17-admin-reads')
print(json.dumps({'head':head,'pins':len(ready['readonly_base_pins']),'native_executed':False}))
