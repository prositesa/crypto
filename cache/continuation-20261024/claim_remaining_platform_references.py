from pathlib import Path
import hashlib
import json
import subprocess

root = Path('C:/Users/NSDAA/CRYPTO')
tree = Path('C:/Users/NSDAA/.codex/worktrees/linux-runtime-reconciliation/CRYPTO')
out = root / '.cache/continuation-20261024/linux-runtime-reconciliation/reference-claims'
assert not out.exists()
out.mkdir()
paths = ['docs/README.md', 'docs/AI_AGENT.md', 'docs/AI_PROVIDERS.md', 'docs/EXECUTION.md', 'docs/RECONCILIATION.md', 'docs/RISK_PORTFOLIO.md', 'docs/MARKET_INTELLIGENCE.md', 'docs/TOOLS.md', 'docs/research/binance.md', 'docs/research/providers.md', 'docs/research/runtime.md', 'docs/spec/ai-native-spec.md', 'docs/spec/user-decisions.md', 'tests/architecture/rules/contracts.py']
preimages = {n: hashlib.sha256((tree/n).read_bytes()).hexdigest() for n in paths}
def git(t, *a):
    return subprocess.check_output(['git', '-c', 'core.fsmonitor=false', *a], cwd=t, text=True, encoding='utf-8').strip()
updates = []
for i, t in enumerate((tree, root)):
    p = t/'docs/HANDOFF.md'
    raw = p.read_bytes()
    text = raw.decode('utf-8')
    (out/f'{i}.HANDOFF.before.md').write_bytes(raw)
    old = '  unchanged. CLI/process_guard/contracts/scope source needs separate exact claims.\n'
    new = ('  unchanged. ROOT additionally CLAIMS13 existing platform-reference documents plus the\n'
           '  matching tests/architecture/rules/contracts.py display-name fixture only. Audit shows\n'
           '  docs/README.md exists in the actual task tree and still states Windows/noVPS; old\n'
           '  provider/execution/recovery references also need correction. Dated research and old\n'
           '  answers remain historical, not Linux evidence or a new product rule. CLI/process_guard/\n'
           '  functional contracts/scope source still needs separate exact claims.\n')
    assert text.count(old) == 1
    text = text.replace(old, new, 1)
    at = text.index('|---|---|---|\n', text.index('## Work board ('))+len('|---|---|---|\n')
    row = '| Linux platform reference reconciliation | win-naji; Codex01a16a93 ROOT; codex/linux-runtime-reconciliation | CLAIMED exact13 existing docs plus contracts.py matching display-name fixture, listed reference-claims/receipt.json. After successfulsync: correct current Windows/noVPS/laptop continuity/provider-kill claims, label original research/answers historical; retain financial/security decisions and all contract semantics. MV owns separate3docs; no source overlap. |\n'
    assert '| Linux platform reference reconciliation |' not in text
    text = text[:at]+row+text[at:]
    text = text.replace('- **NEXT:** sync the new4+1 claims before source release.', '- **NEXT:** sync the new exact reference claims before source release.', 1)
    assert p.read_bytes() == raw
    p.write_text(text, encoding='utf-8', newline='\n')
    subprocess.run(['git', '-c', 'core.fsmonitor=false', 'add', '--', 'docs/HANDOFF.md'], cwd=t, check=True)
    subprocess.run(['git', '-c', 'core.fsmonitor=false', 'commit', '-m', 'docs: claim remaining Windows platform reference corrections'], cwd=t, check=True)
    branch = git(t, 'branch', '--show-current')
    subprocess.run(['git', '-c', 'core.fsmonitor=false', 'push', 'origin', branch], cwd=t, check=True)
    updates.append({'branch': branch, 'head': git(t, 'rev-parse', 'HEAD')})
receipt = {'updates': updates, 'root_paths': paths, 'preimages': preimages, 'source_release': 'WAIT_SUCCESSFUL_SYNC', 'native_tests': 0}
(out/'receipt.json').write_text(json.dumps(receipt, indent=2), encoding='utf-8', newline='\n')
print(json.dumps(receipt), flush=True)
