from pathlib import Path
import subprocess

root = Path('C:/Users/NSDAA/CRYPTO/.claude/worktrees/p5-native-query-publication')
p = root / 'docs/HANDOFF.md'
text = p.read_text(encoding='utf-8')
old = 'Next: implement the coherent OMS producer and whole tests, then source/statics only while Claude TRAIN6E runs.'
new = ('The two owned files now contain the native preparation and SAME FULL pending producer, plus 17 new literal cases. '
       'Whole two-file Ruff, format and strict mypy pass. All original named OMS methods are exact except the documented '
       'QUERY-origin duplicate-fill branch. Source pins are OMS 93ccc483 and test 4f40f294. '
       'SOURCE_CHECKPOINT_PROOF.json records the exact selectors and inverse. All 17 new cases remain UNRUN. '
       'Next: finish the consumed P6 binding and independent source review, then qualify the first affected native scope after the quiet-turn release.')
assert text.count(old) == 2
text = text.replace(old, new)
old_summary = 'Next is the actual owned source or failure repair. New native work is held for Claude TRAIN6E; source and static work continue.'
new_summary = ('The QUERY OMS producer source checkpoint now has whole two-file statics PASS and 17 new literal cases UNRUN. '
               'The original named-method inverse and selectors are saved in SOURCE_CHECKPOINT_PROOF.json. '
               'Next is actual P6 binding and independent review before a released first affected native scope. '
               'New native work remains held for Claude TRAIN6E; no full Source, SYSTEM/ALGO, PAPER or absence acceptance is claimed.')
assert text.count(old_summary) == 1
text = text.replace(old_summary, new_summary)
p.write_text(text, encoding='utf-8', newline='\n')
for args in (
    ['add', '--', 'src/trader/execution/oms.py', 'tests/unit/execution/test_native_query_reconciliation.py', 'docs/HANDOFF.md'],
    ['commit', '-m', 'Add native QUERY OMS pending publication checkpoint'],
    ['push', 'origin', 'codex/p5-native-query-publication'],
):
    subprocess.run(['git', '-C', str(root), *args], check=True)
