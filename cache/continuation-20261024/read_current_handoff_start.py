from pathlib import Path
import re

path = Path('C:/Users/NSDAA/CRYPTO/docs/HANDOFF.md')
lines = path.read_text(encoding='utf-8').splitlines()
start = next((i for i, line in enumerate(lines) if line.startswith('## Now (')), None)
if start is None:
    raise SystemExit('Now section missing')
for i in range(start, min(len(lines), start + 125)):
    print(f'{i + 1}: {lines[i]}')
print('\n--- matching current board rows ---')
for i, line in enumerate(lines):
    if line.startswith('|') and re.search(r'H4|Phase4|independent P5|P5 guardrail|R0-R8|R11', line, re.I):
        print(f'{i + 1}: {line}')
