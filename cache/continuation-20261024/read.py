from pathlib import Path
import sys

sys.stdout.reconfigure(encoding='utf-8')
path = Path(sys.argv[1])
start = int(sys.argv[2]) if len(sys.argv) > 2 else 1
count = int(sys.argv[3]) if len(sys.argv) > 3 else 150
for number, line in enumerate(path.read_text(encoding='utf-8').splitlines(), 1):
    if start <= number < start + count:
        print(f'{number}: {line}')
