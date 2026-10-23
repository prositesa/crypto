from pathlib import Path
import json
import re

root = Path('C:/Users/NSDAA/CRYPTO')
lock = root / '.git/sync-state/lock'
print('SYNC LOCK', lock.read_text() if lock.exists() else 'absent')
wf = root / '_wf/claude-85437152'
print('WORKFLOW FILES', [p.name for p in wf.iterdir()])
stop = wf / 'stopped-runs-20261024.txt'
if stop.exists():
    print('STOPPED RUNS', stop.read_text(encoding='utf-8'))
projects = Path('C:/Users/NSDAA/.claude/projects')
sessions = [p for d in projects.glob('C--Users-NSDAA-CRYPTO*') for p in d.glob('*.jsonl')]
sessions.sort(key=lambda p: p.stat().st_mtime, reverse=True)
for p in sessions[:2]:
    print('LATEST CLAUDE', p)
    messages = []
    with p.open(encoding='utf-8') as stream:
        for line in stream:
            try:
                item = json.loads(line)
            except ValueError:
                continue
            if item.get('type') != 'assistant':
                continue
            content = item.get('message', {}).get('content', [])
            text = '\n'.join(c.get('text', '') for c in content if isinstance(c, dict) and c.get('type') == 'text')
            if text:
                messages.append(re.sub(r'[A-Za-z0-9_+/=-]{48,}', '[LONG TOKEN REDACTED]', text))
    for message in messages[-3:]:
        print(message[-5500:])
