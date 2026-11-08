from datetime import UTC, datetime
from pathlib import Path
import hashlib
import json
import subprocess

r = Path('C:/Users/NSDAA/CRYPTO')
w = r / '.claude/worktrees/p6-image-input-identity'
q = r / '.cache/p6-full-closure/train7-pr142-inherited-repair-v1/root-container-union/reviewed142-dependency-v1'
q.mkdir(parents=True, exist_ok=True)
base = 'a2a542c5199de14817a23c66b44c251c95f80b7f'
carrier = '597c6f19d3315420134a96bffdcdb6caf6ebeeb4'
canonical_claim = '4949c582ec1769c0ef9adda1d4964238ddb92eb4'


def git(*args: str) -> str:
    return subprocess.check_output(['git', '-C', str(w), *args], encoding='utf-8').strip()


assert git('rev-parse', 'HEAD') == base
assert git('branch', '--show-current') == 'codex/p6-image-input-identity'
assert not git('status', '--porcelain')
claim = subprocess.check_output(['git', '-C', str(r), 'show', f'{canonical_claim}:docs/HANDOFF.md']).decode('utf-8')
assert 'CLAIM SAME136 dependencyintegration continuation for E11takeover' in claim
assert base in claim
for path in ('docs/HANDOFF.md', 'AGENTS.md'):
    (q / (Path(path).stem + '_A2_ORIGINAL' + Path(path).suffix)).write_bytes((w / path).read_bytes())
plans = {p: hashlib.sha256((r / p).read_bytes()).hexdigest() for p in ('.cache/p5-design/PLAN.md', '.cache/brain-design/PLAN.md')}
assert list(plans.values()) == ['d89bdc11cbe75db335600f370718db711addc1f9de7547673d20bbfba7db30b2', '0b990ed7e9893675b4855a37992e328b795a8c2efad1e03d796a7762717dd216']
status = ('CLAIM BEFOREMERGE E11 /root/e11_takeover +Root01a187fc /win-naji SAME136 atclean a2a542c5199de14817a23c66b44c251c95f80b7f, canonicalrelease4949c582. Ordinarydependencymerge ONLY reviewed142resultcarrier597c6f19d3315420134a96bffdcdb6caf6ebeeb4 (executedc7dc product+40PASS/RootbatchCLOSED0), preservecurrent1363staleoracle remedies/native385 and allsource/filter/template/COPY semantics. PreserveALLAGENTS/HF conflictsides andcanonical60/61/62; STOPunexpectedproductconflict, no performance fix/newfeature. Prior385+73+4+40 reusedonlyafterexactinputqualification, H1-H5 source/callee8f8bc retainedbounded. Currentplansd89/brain0b; currentprepgate/affectedarchitecture beforeClaudecandidate, no ARMSTOP500/fullphase/mergeACK. NormalSyncLOCK_HELD known retained/no newattempt/override, canonicalcache/memoryunchanged.')
p = w / 'docs/HANDOFF.md'
text = p.read_text(encoding='utf-8')
assert text.count('## Now (current entries only)\n') == 1
text = text.replace('## Now (current entries only)\n', '## Now (current entries only)\n\n- **TRAIN7 PR136 reviewed142 dependency integration CURRENT:** ' + status + '\n\nANSWER ' + datetime.now(UTC).strftime('%Y-%m-%d %H:%M UTC') + ' TO ROOT: canonical4949 releaseREAD, actuala2 clean/sameGitHubhead verified. Claim BEFORE ordinary reviewed142carrier merge; no product edits/native launched.\n', 1)
lines = text.splitlines(keepends=True)
count = 0
out = []
for line in lines:
    if line.startswith('| TRAIN7 PR136 container context union repair |'):
        out.append('| TRAIN7 PR136 container context union repair | Root/E11 /root/e11_takeover / win-naji / SAME136 | ' + status + ' |\n')
        count += 1
    else:
        out.append(line)
assert count == 1
p.write_text(''.join(out), encoding='utf-8', newline='')
subprocess.run(['git', '-C', str(w), 'add', '--', 'docs/HANDOFF.md'], check=True)
subprocess.run(['git', '-C', str(w), 'commit', '-m', 'docs: claim reviewed account repair dependency integration'], check=True)
head = git('rev-parse', 'HEAD')
assert git('diff', '--name-only', base, head) == 'docs/HANDOFF.md'
assert not git('status', '--porcelain')
(q / 'PRE_MERGE_CLAIM_E11.json').write_text(json.dumps({'status': 'CLAIMED_BEFORE_MERGE', 'base': base, 'premerge_claim': head, 'supplier': carrier, 'canonical_release': canonical_claim, 'plans': plans, 'tree_clean': True, 'concurrent136state': 'NONE; localHEAD/GitHubhead botha2 beforeclaim', 'cache_memory': 'canonical original only'}, indent=2) + '\n', encoding='utf-8')
subprocess.run(['git', '-C', str(w), 'push', 'origin', 'HEAD:refs/heads/codex/p6-image-input-identity'], check=True)
print('CLAIM136=' + head)
