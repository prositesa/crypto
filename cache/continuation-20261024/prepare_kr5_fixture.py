import hashlib
import json
from decimal import Decimal
from pathlib import Path

root=Path('C:/Users/NSDAA/CRYPTO')
source=root/'.cache/kr-design/kraken-api/live/ws_errors_and_book_sol.json'
raw=json.loads(source.read_text(encoding='utf-8'),parse_float=Decimal)
frames=[row for row in raw if 'event' not in row and row.get('feed') in ('book_snapshot','book')]
assert frames and frames[0]['feed']=='book_snapshot'
assert all(row['product_id']=='PF_SOLUSD' for row in frames)
target=root/'.claude/worktrees/codex-kr5-book/tests/unit/domain/data/ws_book/kraken_sol_sample.json'
assert not target.exists()
document={'source':source.relative_to(root).as_posix(),
          'source_sha256':hashlib.sha256(source.read_bytes()).hexdigest(),
          'format_note':'Recorded public SOL frames only. Decimal JSON numbers converted directly to strings; seq and millisecond timestamps retained. Not the missing 46960-frame BTC/ETH capture.',
          'frames':frames}
target.write_text(json.dumps(document,default=str,indent=2)+'\n',encoding='utf-8')
readme=target.parent/'README.md'
before=readme.read_bytes()
note='''

KR5 (2026-10-24): kraken_sol_sample.json is the existing public PF_SOLUSD book
sequence selected from .cache/kr-design/kraken-api/live/ws_errors_and_book_sol.json
(2026-10-16). Its source SHA256 is in the fixture. Decimal JSON numbers were read
directly as Decimal and written as strings, never through binary floats. This is a
small recorded sequence, not the BTC/ETH 46,960-delta replay requested by KR5.
The original ws-probe.py kept only first samples and replay statistics for those
46,960 messages (14,025 ETH + 32,935 BTC); the raw sequence is not available.
Generated dict-oracle properties prove their own synthetic sequences and receive
no captured-replay credit. Full captured replay, full Linux gate and ARM stay open.
'''
assert readme.read_bytes()==before
readme.write_bytes(before+note.encode('utf-8'))
print('Preserved',len(frames),'recorded SOL frames; full snapshot levels',
      len(frames[0]['bids']),len(frames[0]['asks']))
