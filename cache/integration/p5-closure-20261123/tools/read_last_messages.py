"""Read only the last few assistant texts; never save transcript content into project state."""
import json
from pathlib import Path
import re

root = Path('C:/Users/NSDAA/.claude/projects')
files = [path for directory in root.glob('C--Users-NSDAA-CRYPTO*') for path in directory.glob('*.jsonl')]
print('Transcript candidates in known project locations:', len(files))
if files:
    path = max(files, key=lambda item: item.stat().st_mtime)
    with path.open('rb') as source:
        source.seek(max(0, path.stat().st_size - 2_000_000))
        tail = source.read().decode('utf-8', errors='replace')
    messages = []
    for line in tail.splitlines():
        try:
            row = json.loads(line)
        except json.JSONDecodeError:
            continue
        if row.get('type') != 'assistant':
            continue
        parts = row.get('message', {}).get('content', [])
        text = '\n'.join(part.get('text', '') for part in parts if part.get('type') == 'text')
        if text:
            messages.append(text)
    for text in messages[-3:]:
        print(re.sub(r'[A-Za-z0-9_+/=-]{40,}', '[redacted-long-token]', text)[-1700:])
