"""Apply SI0's existing exact-text plan handoffs (L-1), without inventing new designs."""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
source = (ROOT / '.cache/si-design/PLAN.md').read_text(encoding='utf-8')
sections = {name: source.split(f'### 6.{name} ', 1)[1] for name in 'ABCD'}
for name, following in [('A', 'B'), ('B', 'C'), ('C', 'D')]:
    sections[name] = sections[name].split(f'### 6.{following} ', 1)[0].split('\n', 1)[1].strip()

path = ROOT / '.cache/p5-design/PLAN.md'
text = path.read_text(encoding='utf-8')
marker = 'P5 AMENDMENT 5 2026-10-16 (the user): THE SAFE BOX, PLACEHOLDER'
if marker in text:
    text = text.split(marker, 1)[0].rstrip() + '\n\n' + sections['B'] + '\n'
    path.write_text(text, encoding='utf-8', newline='\n')
    print('P5: replaced the existing placeholder with SI 6.B')

routes = {
    'LX AMENDMENT 6': 'linux-design',
    'MV ADDENDUM': 'mv-design',
    'Brain AMENDMENT 6': 'brain-design',
    'P10 AMENDMENT 3': 'p10-design',
    'P12 AMENDMENT 2': 'p12-design',
    'P17 AMENDMENT 3': 'p17-design',
    'LEARNING AMENDMENT': 'learning-design',
    'KR hand-off.': 'kr-design',
}
parts = sections['C'].split('\n- **')
for part in parts:
    block = part if part.startswith('- **') else '- **' + part
    for prefix, folder in routes.items():
        if not block.startswith('- **' + prefix):
            continue
        path = ROOT / '.cache' / folder / 'PLAN.md'
        text = path.read_text(encoding='utf-8')
        title = block.split('\n', 1)[0]
        if title in text:
            print(f'{folder}: handoff already present')
            continue
        path.write_text(text.rstrip() + '\n\n' + block.strip() + '\n', encoding='utf-8', newline='\n')
        print(f'{folder}: appended exact SI 6.C handoff')
