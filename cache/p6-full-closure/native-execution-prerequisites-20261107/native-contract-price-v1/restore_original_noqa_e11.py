from __future__ import annotations

import ast
import difflib
import hashlib
import io
import json
from pathlib import Path
import subprocess
import tokenize

R = Path('C:/Users/NSDAA/CRYPTO')
W = R / '.claude/worktrees/p5-native-contract-price'
Q = Path(__file__).parent / 'ruff-selection-preparation-recovery-v1'
Q.mkdir(exist_ok=True)
BASE = '773b8c329743dedbcea861eb483c9149f09c4fe3'
paths = (
    'src/trader_domain/market_source.py', 'src/trader/marketdata/candle_store.py',
    'src/trader/marketdata/ingest.py', 'src/trader/admin/ctl/market_source.py',
    'src/trader/risk/market_source.py', 'src/trader/sys/service/paper_contract_prices.py',
)
ignored = {tokenize.ENCODING, tokenize.NL, tokenize.NEWLINE, tokenize.INDENT, tokenize.DEDENT, tokenize.COMMENT, tokenize.ENDMARKER}
proof = {'cause': 'Ruff --fix --select included RUF100 while suppressions target codes outside --select, so Ruff removed original comments as unused. This was preparation only, never native/ready.', 'baseline': BASE, 'files': []}
for relative in paths:
    p = W / relative
    raw = p.read_bytes()
    save = Q / relative
    save.parent.mkdir(parents=True, exist_ok=True)
    if not save.exists():
        save.write_bytes(raw)
    if relative.endswith('paper_contract_prices.py'):
        continue
    original = subprocess.run(['git', 'show', f'{BASE}:{relative}'], cwd=R, check=True, capture_output=True).stdout.decode('utf-8')
    current = raw.decode('utf-8')
    old_tokens = list(tokenize.generate_tokens(io.StringIO(original).readline))
    new_tokens = list(tokenize.generate_tokens(io.StringIO(current).readline))
    old_code = [t for t in old_tokens if t.type not in ignored]
    new_code = [t for t in new_tokens if t.type not in ignored]
    matcher = difflib.SequenceMatcher(None, [(t.type, t.string) for t in old_code], [(t.type, t.string) for t in new_code], autojunk=False)
    mapping = {old+i: new+i for old, new, length in matcher.get_matching_blocks() for i in range(length)}
    edits: dict[int, str] = {}
    recovered = []
    for comment in (t for t in old_tokens if t.type == tokenize.COMMENT and 'noqa' in t.string):
        index = max((i for i, token in enumerate(old_code) if token.end <= comment.start), default=-1)
        if index not in mapping:
            # A formatter may remove a redundant surrounding parenthesis. Keep
            # the comment on the SAME original code expression's mapped line.
            index = max((i for i, token in enumerate(old_code) if token.start[0] == comment.start[0] and token.end <= comment.start and i in mapping), default=-1)
            if index < 0:
                raise ValueError(('original comment code anchor not mapped', relative, comment.start, comment.string))
        token = new_code[mapping[index]]
        line_no = token.end[0]
        existing = current.splitlines()[line_no-1]
        if comment.string in existing:
            recovered.append({'original_line': comment.start[0], 'current_line': line_no, 'text': comment.string, 'already_restored': True})
            continue
        if '#' in existing[token.end[1]:]:
            raise ValueError(('would replace a preserved comment', relative, line_no, existing))
        if line_no in edits and edits[line_no] != comment.string:
            raise ValueError(('ambiguous comment mapping', relative, line_no))
        edits[line_no] = comment.string
        recovered.append({'original_line': comment.start[0], 'current_line': line_no, 'text': comment.string})
    lines = current.splitlines(keepends=True)
    for line_no, comment in edits.items():
        original_line = lines[line_no-1]
        lines[line_no-1] = original_line.rstrip('\r\n').rstrip() + '  ' + comment + '\n'
    restored = ''.join(lines)
    assert ast.dump(ast.parse(restored), include_attributes=False) == ast.dump(ast.parse(current), include_attributes=False)
    p.write_text(restored, encoding='utf-8', newline='')
    proof['files'].append({'path': relative, 'before_sha256': hashlib.sha256(raw).hexdigest(), 'after_sha256': hashlib.sha256(p.read_bytes()).hexdigest(), 'recovered_original_comments': recovered, 'code_ast_unchanged': True})
(Q / 'RECOVERY_PROOF.json').write_text(json.dumps(proof, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
print(json.dumps({'restored': {p['path']: len(p['recovered_original_comments']) for p in proof['files']}, 'proof': str(Q / 'RECOVERY_PROOF.json')}))
