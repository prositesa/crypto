import json
import re
from pathlib import Path
root=Path('C:/Users/NSDAA/CRYPTO')
run=root/'.cache/continuation-20261024/linux-archives/P4-GUARD-REGRESSION-RED/P4-GUARD-ORIGINAL-REGRESSION'
print((run/'result.json').read_text())
text=(run/'run.log').read_text(encoding='utf-8')
for line in text.splitlines():
    if len(line)<600 and (re.search(r'\b\d+ (passed|failed|error|skipped)',line) or line.startswith(('GREEN','RED','Gate','Image','  -'))): print(line)
archive=run.parent/'source'
print('NATIVE RECEIPTS')
for p in (archive/'.cache').rglob('*'):
    if p.is_file() and p.suffix=='.json' and ('P4-GUARD' in str(p) or p.name in ['result.json','report.json']):
        print(p.relative_to(archive))
