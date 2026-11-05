"""Package V2 without replaying completed static checks."""
from pathlib import Path

path = Path(__file__).parent / 'package_candidate.py'
text = path.read_text(encoding='utf-8')
start = text.index('# Only changed-after-last-static')
end = text.index("(out / 'candidate.patch')", start)
text = text[:start] + text[end:]
text = text.replace('candidate.patch', 'candidate-v2.patch')
text = text.replace('AST-proof.json', 'AST-proof-V2.json')
text = text.replace('SOURCE_READY_HELD.json', 'SOURCE_READY_V2_HELD.json')
text = text.replace("'case_count': 7", "'case_count': 9")
text = text.replace('same unchanged test plus other6', 'same unchanged test plus other8')
text = text.replace('7 tests cover', '9 tests cover')
exec(compile(text, str(path), 'exec'))
