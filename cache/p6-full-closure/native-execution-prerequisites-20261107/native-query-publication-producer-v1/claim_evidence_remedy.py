import json
from pathlib import Path
import subprocess

root = Path('C:/Users/NSDAA/CRYPTO/.claude/worktrees/p5-native-query-publication')
q = Path(__file__).parent
p = root / 'docs/HANDOFF.md'
text = p.read_text(encoding='utf-8')
old = 'Next: finish the consumed P6 binding and independent source review, then qualify the first affected native scope after the quiet-turn release.'
new = ('Root independent review found a full QUERY evidence binding gap before native execution: changing only average price can preserve the reduced OrderRecord but change the SQL row. '
       'E11 claims the remedy in the same two files before source edits. P6 owns the approved original comparator evidence sink companion. '
       'Preserve facd and its first17 caller as historical UNRUN. Next: bind complete supplied evidence to the actual original comparator selection and add an average-price-only refusal control. No native release applies to old17.')
assert text.count(old) == 2
text = text.replace(old, new)
old = 'Next is actual P6 binding and independent review before a released first affected native scope.'
new = ('Root found the complete-evidence consistency gap in frozen facd before native. E11 owns the same two-file remedy; P6 owns the original comparison sink. '
       'Next is complete original selected-evidence binding and its same-after/different-price negative before review and any native release.')
assert text.count(old) == 1
text = text.replace(old, new)
p.write_text(text, encoding='utf-8', newline='\n')
claim = {'base': 'facd48c5de2951c92dd6a4a835c0df3ad2056482', 'owner': 'E11',
         'paths': ['src/trader/execution/oms.py', 'tests/unit/execution/test_native_query_reconciliation.py'],
         'scope': 'Bind complete QUERY evidence to the actual original comparator selected evidence; same-after/different-average-price refusal test.',
         'companion': 'P6 ONLY original _Comparison.__init__/_compare_order/compare and whole recon test optional empty built-in list sink',
         'preserved': 'facd source/freeze/17 caller UNRUN; no native during TRAIN6E quiet'}
(q / 'FULL_QUERY_EVIDENCE_REMEDY_CLAIM.json').write_text(json.dumps(claim, indent=2) + '\n', encoding='utf-8')
for args in (['add', '--', 'docs/HANDOFF.md'], ['commit', '-m', 'Claim full QUERY evidence consistency remedy before source'], ['push', 'origin', 'codex/p5-native-query-publication']):
    subprocess.run(['git', '-C', str(root), *args], check=True)
