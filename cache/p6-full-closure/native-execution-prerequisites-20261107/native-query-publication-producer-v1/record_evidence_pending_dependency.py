from pathlib import Path
import subprocess

root = Path('C:/Users/NSDAA/CRYPTO/.claude/worktrees/p5-native-query-publication')
p = root / 'docs/HANDOFF.md'
text = p.read_text(encoding='utf-8')
old = 'E11 claims the remedy in the same two files before source edits. P6 owns the approved original comparator evidence sink companion.'
new = ('E11 claimed the remedy before source edits and has authored the full selected-evidence check and new average-price-only refusal control. '
       'The new helper also consumes original selected evidence and the actual captured fill result hash. Ruff passes. '
       'This is WIP pending the exact P6 comparator-sink dependency; combined strict mypy and the new 18 cases are not yet qualified. '
       'Root chose an ordinary coherent merge of P6 after preserving this WIP, not a source transplant. '
       'P6 owns the approved original comparator evidence sink companion.')
assert text.count(old) == 2
text = text.replace(old, new)
old = 'Next is complete original selected-evidence binding and its same-after/different-price negative before review and any native release.'
new = ('The complete selected-evidence check and same-after/different-price negative are authored WIP pending the P6 comparator dependency. '
       'Ruff passes; combined mypy and native18 remain unqualified. Next is the ordinary exact P6 merge, changed-input/static qualification and review before any native release.')
assert text.count(old) == 1
text = text.replace(old, new)
p.write_text(text, encoding='utf-8', newline='\n')
for args in (['add', '--', 'src/trader/execution/oms.py', 'tests/unit/execution/test_native_query_reconciliation.py', 'docs/HANDOFF.md'], ['commit', '-m', 'Preserve QUERY evidence remedy pending comparator dependency'], ['push', 'origin', 'codex/p5-native-query-publication']):
    subprocess.run(['git', '-C', str(root), *args], check=True)
