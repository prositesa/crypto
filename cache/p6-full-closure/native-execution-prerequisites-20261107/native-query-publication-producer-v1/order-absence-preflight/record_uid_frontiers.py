from pathlib import Path
import hashlib
import subprocess

root = Path('C:/Users/NSDAA/CRYPTO/.claude/worktrees/p5-native-query-publication')
q = Path(__file__).parent
report = q / 'UID_CURRENT_READER_CURSOR_AND_ORIGIN_V2_PREFLIGHT.json'
assert hashlib.sha256(report.read_bytes()).hexdigest() == 'acf1ecbffcab4f74d365d2b403b5d41e9b898b9e76ea55472cae4a00b0bb1a57'
p = root / 'docs/HANDOFF.md'
text = p.read_text(encoding='utf-8')
old = 'Next: Root freezes the native pre-context contract and coordinates UID/P6 ownership before any source edit.'
new = ('Current UID graph follow-up acf1ecbf pins clean b626 and the actual native reader chain. Plans have no injected private reader yet. '
       'UID released the exact plans constructor/inputs/origin and execution_inputs injection callsite for a future Root claim; projection/staged/factory nodes stay unchanged. '
       'The aggregate minimum cursor is not per-order requested coverage. A genuine later collector must retain exact requested windows and issue exact stored-cursor reads, or remain held. '
       'Prefer explicit closed plan-origin v2 with original six fields plus read_context_json; v1 remains exact. Existing origin lookup still scans its verified namespace; no direct-index or bounded-read claim is made. '
       'Next: Root freezes the reader/window/v2 ABI and precise source lease. Prior candidate path counts remain proposals, with the actual recon collector companion still to claim.')
assert text.count(old) == 2
text = text.replace(old, new)
old = 'Root contract/ownership disposition is next; P6 keeps Source/full publisher custody.'
new = ('Current UID reader/cursor/v2 preflight acf1ecbf confirms the missing plans injection and aggregate-window ambiguity. '
       'Exact scoped owner availability is released, but Root must freeze the ABI/source claim before edits. P6 keeps Source/full publisher custody.')
assert text.count(old) == 1
text = text.replace(old, new)
p.write_text(text, encoding='utf-8', newline='\n')
for args in (['add', '--', 'docs/HANDOFF.md'], ['commit', '-m', 'Pin native reader and exact order absence window contracts'], ['push', 'origin', 'codex/p5-native-query-publication']):
    subprocess.run(['git', '-C', str(root), *args], check=True)
print(subprocess.check_output(['git', '-C', str(root), 'rev-parse', 'HEAD']).decode().strip())
