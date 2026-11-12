from pathlib import Path
from datetime import datetime, timezone
import hashlib
import json
import os
import subprocess

R = Path('C:/Users/NSDAA/CRYPTO')
env = dict(os.environ, GIT_OPTIONAL_LOCKS='0')
head = 'ea89db6b6e3a126696b842ac011e70bf0e005450'
def git(*args):
    return subprocess.check_output(['git', '-c', 'core.fsmonitor=false', *args], cwd=R, env=env).decode('utf-8').strip()
assert git('branch', '--show-current') == 'main'
assert not git('status', '--porcelain', '--untracked-files=no', '--', '.', ':(exclude)deploy/router/bootstrap.toml')
N = R / '.cache/p6-full-closure/claude-si9-operating-inventory-20261109/route-b/current-coherent-6a24/postserve-repair/r2/image-data-rebind/no-healthcheck-variant-v1/native-python-v1/review-repair-v1'
N = Path('\\\\?\\' + str(N))
raw = (N / 'SOURCE_RESIDUAL_REVIEW.json').read_bytes()
assert hashlib.sha256(raw).hexdigest() == 'cda19d594aab837cffdb52fb7d43c72d15c7764bd7286477f10cd810eb3ddd1d'
frozen_raw = (N / 'FROZEN_SOURCE.json').read_bytes()
assert hashlib.sha256(frozen_raw).hexdigest() == 'efe546509093f9203a20c3189f3043ffdb1e9d87d9ea3e9d1c7835cc99a62f02'
frozen = json.loads(frozen_raw)
assert frozen['head'] == head and frozen['cases'] == 66 and frozen['tree_metadata']['entries'] == 2514
selectors = N / 'NATIVE_ALL_SELECTORS.json'
assert not selectors.exists()
selectors.write_text(json.dumps(['tests/unit/deploy/test_si9b_no_healthcheck.py'], indent=2) + '\n', encoding='utf-8')
originals = {name: (R / name).read_bytes() for name in ('docs/HANDOFF.md', 'AGENTS.md', 'docs/spec/mistakes-ledger.md')}
texts = {name: raw.decode('utf-8') for name, raw in originals.items()}
upstream = git('show', head + ':AGENTS.md')
for start in ('- A native metadata derivative preserves every original config value', '- A file-shape refusal must not block before it can inspect the descriptor:'):
    matches = [line for line in upstream.splitlines() if line.startswith(start)]
    assert len(matches) == 1 and start not in texts['AGENTS.md']
    texts['AGENTS.md'] = texts['AGENTS.md'].rstrip() + '\n\n' + matches[0] + '\n'
ledger = git('show', head + ':docs/spec/mistakes-ledger.md')
title = '### PR176 native reader admission and terminal timer review (2026-11-12)'
assert ledger.count(title) == 1 and title not in texts['docs/spec/mistakes-ledger.md']
texts['docs/spec/mistakes-ledger.md'] = texts['docs/spec/mistakes-ledger.md'].rstrip() + '\n\n' + ledger[ledger.index(title):].strip() + '\n'
s = texts['docs/HANDOFF.md']
stamp = datetime.now(timezone.utc).strftime('%Y-%m-%d %H:%M UTC')
message = f'ANSWER {stamp} TO CLAUDE/ROOT: PR176 native Python metadata source ea89db6b6e3a126696b842ac011e70bf0e005450/tree266a842b frozenefe54650, SAME residual review CLOSED0 cda19d594aab837cffdb52fb7d43c72d15c7764bd7286477f10cd810eb3ddd1d. Original FIFO open and terminal timer Event checks repaired; all other05d function AST/oldtests exact. Actual Git2514 public/protected absent confirmed. Canonical currentPG running on exact ea89, no runtime started yet. RELEASE bounded66 synthetic native controls ONLY AFTER currentPG terminal0/source-held via unchanged original receipt wrapper and router-pytest .3. Temporary RouteB exception covers original runner scratch + synthetic temporary archives only; no actual c4 image read/derivation, SI9 tree/roles/container/network mutation, .2/.4/.5 or other native work. Original lock/source/UID/physical retirement required; hold resumes after verified CLEAN completion. Diagnostic66 does not replace full tool-chosen affected qualification. Finaltrain may ordinary-integrate reviewed ea89 source into its governed transport, with current full qualification on combined source later. Rules/ledger copied verbatim to canonical main now; Windows/UAC path remains withdrawn. Both phases OPEN.'
anchor = '## Now (current entries only)\n'
assert s.count(anchor) == 1
s = s.replace(anchor, anchor + '\n' + message + '\n', 1)
prefix = '| P6 native image derivative transport |'
rows = [line for line in s.splitlines() if line.startswith(prefix)]
assert len(rows) == 1
replacement = '| P6 native image derivative transport | Root01a187fc + final_train_prepare / win-naji | ACTIVE source lease codex/p6-si9-native-image-transport; approved si9b-nohc-build closed DATA protocol, exact parent/data/source custody and original600s physical ownership. Original1d plus reporting007 ordinary integration underway; reviewed builder ea89 now released for source integration only. Actual output/build/control runtime/combined qualification remain UNRUN; no RouterOS action. |'
s = s.replace(rows[0], replacement, 1)
assert '| P6 SI9 image without inherited healthcheck |' not in s
s = s.replace(replacement, replacement + '\n| P6 SI9 image without inherited healthcheck | Root qualification; anyio_maintenance source; SAME s9_completion review / win-naji; PR176 | Selected native Python source ea89/freezeefe54650, all2514 public, staticPASS and independent CLOSED0 cda19d59. Original05d OPEN2 repaired, earlier Windows/BuildKit evidence historical. CurrentPG RUNNING; native66 UNRUN, conditionally released after PG0 only as synthetic diagnostic. Full affected combined qualification, actual derivative artifact, new source/image kit binding and stopped import/health/role acceptance still OPEN. |', 1)
texts['docs/HANDOFF.md'] = s
for name, content in texts.items():
    assert (R / name).read_bytes() == originals[name], name
for name, content in texts.items():
    (R / name).write_text(content, encoding='utf-8', newline='\n')
subprocess.run(['git', '-c', 'core.fsmonitor=false', 'add', '--', *texts], cwd=R, env=env, check=True)
subprocess.run(['git', '-c', 'core.fsmonitor=false', 'commit', '-m', 'Record native image review and preserve bounded Linux test release'], cwd=R, env=env, check=True)
subprocess.run(['git', 'push', 'origin', 'main'], cwd=R, env=env, check=True)
current = git('rev-parse', 'HEAD')
assert git('ls-remote', 'origin', 'refs/heads/main').split()[0] == current
print('VERIFIED_MAIN', current)
