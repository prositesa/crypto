from pathlib import Path
import hashlib
import json
import re
import subprocess

root = Path('C:/Users/NSDAA/CRYPTO')
tree = root / '.claude/worktrees/codex-phase4-integration'
out = root / '.cache/continuation-20261024/h4-inventory'
assert subprocess.check_output(['git', '-c', 'core.fsmonitor=false', 'diff', '--name-only', '--diff-filter=U'], cwd=tree, text=True).strip() == 'docs/HANDOFF.md'
path = tree / 'docs/HANDOFF.md'
text = path.read_text(encoding='utf-8')
pattern = r'^<<<<<<< [^\n]*\n(.*?)^=======\n(.*?)^>>>>>>> [^\n]*\n'
blocks = re.findall(pattern, text, re.M | re.S)
assert len(blocks) == 2
left, right = blocks[0]
assert 'concrete parallel progress, PR11 OPEN/DRAFT/unmerged' in left
assert 'H3 saved hardening recovered and independently reviewed' in right
raw = text.encode('utf-8')
(out / 'H3-HANDOFF-conflict.txt').write_bytes(raw)
assert blocks[1][0].startswith('| R14 three finite property domains |')
assert blocks[1][1].startswith('| R14 three finite property domains |')
assert 'PR11' in blocks[1][0] and 'CLAIMED before edits' in blocks[1][1]
def resolve(match):
    if match[1].startswith('| R14 three finite property domains |'):
        return match[1]
    return match[2].rstrip() + '\n\n' + match[1]
text = re.sub(pattern, resolve, text, flags=re.M | re.S)
assert all(marker not in text for marker in ('<<<<<<< ', '\n=======\n', '>>>>>>> '))
assert left.rstrip() in text and right.rstrip() in text
path.write_text(text, encoding='utf-8', newline='\n')
subprocess.run(['git', '-c', 'core.fsmonitor=false', 'add', '--', 'docs/HANDOFF.md'], cwd=tree, check=True)
record = {'status': 'ONLY_HANDOFF_ADDITIVE_CONFLICT_RESOLVED', 'both_histories_preserved': True,
          'raw_conflict_sha256': hashlib.sha256(raw).hexdigest(), 'source_conflicts': 0,
          'handoff_conflicts': 2, 'newer_PR11_board_rows_kept': True, 'old_claim_rows_preserved_in_raw_and_Now_history': True}
(out / 'H3-HANDOFF-resolution.json').write_text(json.dumps(record, indent=2) + '\n', encoding='utf-8')
print(json.dumps(record), flush=True)
