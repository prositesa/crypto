from pathlib import Path
import re
import sys
sys.stdout.reconfigure(encoding='utf-8')
tree = Path('C:/Users/NSDAA/.codex/worktrees/linux-runtime-reconciliation/CRYPTO')
names = sys.argv[1:] or ['docs/README.md', 'docs/AI_AGENT.md', 'docs/AI_PROVIDERS.md', 'docs/EXECUTION.md', 'docs/RECONCILIATION.md', 'docs/RISK_PORTFOLIO.md', 'docs/MARKET_INTELLIGENCE.md', 'docs/TOOLS.md', 'docs/spec/ai-native-spec.md', 'docs/spec/user-decisions.md']
pattern = re.compile(r'Windows|DPAPI|Job Object|Credential Manager|Task Scheduler|laptop|\bPC\b|logon|sleep|lid close|GPU')
for name in names:
    lines = (tree / name).read_text(encoding='utf-8').splitlines()
    print('\nFILE', name)
    for i, line in enumerate(lines):
        if pattern.search(line):
            print(f'{i+1}: {line[:2400]}')
