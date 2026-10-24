from pathlib import Path
import hashlib
import json

root = Path('C:/Users/NSDAA/CRYPTO')
cache = root / '.cache/continuation-20261024'
base = json.loads((cache / 'linux-archives/P4-INTEGRATED-COUNT/manifest.json').read_text(encoding='utf-8'))
final = json.loads((cache / 'linux-archives/P4-H4-ASSEMBLED/manifest.json').read_text(encoding='utf-8'))
h3 = json.loads((cache / 'h3-recovery/source-commit.json').read_text(encoding='utf-8'))['files_sha256']
r14 = json.loads((cache / 'r14-property-domains/source-commit.json').read_text(encoding='utf-8'))['source_pins']
source = cache / 'linux-archives/P4-H4-ASSEMBLED/source'
assert final['head'] == 'b9096e80e6332ed7c37cd08ca5c6979001ea9a80'
assert all(hashlib.sha256((source / name).read_bytes()).hexdigest() == pin for name, pin in final['files'].items())
changed = {name for name in set(base['files']) | set(final['files']) if base['files'].get(name) != final['files'].get(name)}
assert changed == set(h3) | set(r14) | {'docs/HANDOFF.md'}
assert all(final['files'][name] == pin for name, pin in (h3 | r14).items())
production_changes = sorted(name for name in changed if name.startswith('src/'))
assert production_changes == ['src/trader_domain/risk_evaluate.py', 'src/trader_domain/risk_verify.py']
record = {'status': 'ASSEMBLY_REVIEW_CLOSED_SIX_EXPECTED_PATHS_ONLY', 'head': final['head'],
          'files': len(final['files']), 'all_manifest_hashes_verified': True,
          'changes_from_180': sorted(changed), 'parent_five_pins_preserved': h3 | r14,
          'production_changes_only': production_changes,
          'all_other_production_pins_unchanged': True,
          'scope': 'Exact union of reviewed H3 production/test and R14 test-only changes plus HANDOFF; no unexplained merge change. No tests repeated.',
          'acceptance': 'H4 preparation source only, not full gate or phase acceptance'}
(cache / 'h4-inventory/assembled-source-review.json').write_text(json.dumps(record, indent=2) + '\n', encoding='utf-8')
roadmap = root / '.cache/ROADMAP.md'
text = roadmap.read_text(encoding='utf-8')
old = '  عند100/61/120. شرط10000لكل خاصية ما زال مفتوحًا لهذه الثلاث، دون إعفاء أو تضخيم للعدد.'
new = '  عند100/61/120. أُغلق نقص نطاق الثلاث لاحقًا في PR11 بنتائج10000لكل خاصية، دون إعفاء أو تضخيم للعدد.'
assert text.count(old) == 1
roadmap.write_text(text.replace(old, new, 1), encoding='utf-8', newline='\n')
print(json.dumps(record), flush=True)
