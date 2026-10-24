import hashlib
import json
from pathlib import Path
root = Path('C:/Users/NSDAA/CRYPTO')
name = 'tests/architecture/rules/linter.py'
source = root / '.claude/worktrees/codex-p5-e0-guardrails' / name
manifest = json.loads((root / '.cache/continuation-20261024/linux-archives/P5-E0-048CEF/manifest.json').read_bytes())
raw = source.read_bytes()
assert hashlib.sha256(raw).hexdigest() == manifest['files'][name]
target = Path(__file__).with_name('before-tests__architecture__rules__linter.py')
target.write_bytes(raw)
receipt = {'path': name, 'sha256': hashlib.sha256(raw).hexdigest(), 'snapshot': str(target),
           'claim': '6eb29d90f', 'canonical_claim': '873d13877', 'sync': '93679 EXIT0 ROOT release'}
path = Path(__file__).with_name('linter-preimage.json')
path.write_text(json.dumps(receipt, indent=2) + '\n', encoding='utf-8')
print(hashlib.sha256(path.read_bytes()).hexdigest())
