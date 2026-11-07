import hashlib
from pathlib import Path
import subprocess

q = Path(__file__).parent
root = Path('C:/Users/NSDAA/CRYPTO/.claude/worktrees/p5-native-query-publication')
report = q / 'ABSENT_ORDER_PRODUCER_PREFLIGHT.json'
assert hashlib.sha256(report.read_bytes()).hexdigest() == '9702c2a768f1fad41a83c7295e87da8335984921841f694eb73d286861998640'
p = root / 'docs/HANDOFF.md'
text = p.read_text(encoding='utf-8')
old = 'Trace original absence proof, previous-read lifetime, native journal/machine and missing pending consumer; propose a minimum scope before any product edit.'
new = ('Read-only preflight is saved at order-absence-preflight/ABSENT_ORDER_PRODUCER_PREFLIGHT.json, SHA 9702c2a7. '
       'No production AbsenceFacts constructor or start_quarantine consumer exists. Current native TX1 stores immutable None pre-position/cursor, so real ABSENT first needs genuine pre-dispatch context. '
       'The smallest first consumed goal proposes six existing source/test paths. Full initial O17 also needs original facts selection, typed absence pending, quarantine and native intent FAILED; the combined16-path proposal is not a lease. '
       'Next: Root freezes the native pre-context contract and coordinates UID/P6 ownership before any source edit. No fake zero, post-send retrofill, QUERY/STREAM substitution or POSITION_ABSENT conflation is allowed.')
assert text.count(old) == 2
text = text.replace(old, new)
old = 'E11 claims the next READ-ONLY order ABSENT producer preflight; P6 keeps Source/full publisher custody.'
new = ('E11 completed read-only order ABSENT producer preflight 9702c2a7: no original producer exists, and immutable missing pre-dispatch context is the first blocker. '
       'A consumed six-path prerequisite and full initial16-path candidate are proposals only. Root contract/ownership disposition is next; P6 keeps Source/full publisher custody.')
assert text.count(old) == 1
text = text.replace(old, new)
p.write_text(text, encoding='utf-8', newline='\n')
for args in (['add', '--', 'docs/HANDOFF.md'], ['commit', '-m', 'Record genuine order absence producer prerequisites'], ['push', 'origin', 'codex/p5-native-query-publication']):
    subprocess.run(['git', '-C', str(root), *args], check=True)
print(subprocess.check_output(['git', '-C', str(root), 'rev-parse', 'HEAD']).decode().strip())
