"""Shadow-only one-line report-counter fix from the frozen87 source."""
import hashlib
from pathlib import Path

HERE=Path(__file__).resolve().parent
SOURCE=HERE.parent/'binance-yield-work/xv_tops.py'
raw=SOURCE.read_bytes()
assert hashlib.sha256(raw).hexdigest()=='87ed3190102123f274ac01da09b30b684f5547de73307fc0ddb9d8e6055e4d03'
text=raw.decode()
old='    COUNTS[venue] = [0, 0]\n'
assert text.count(old)==1
text=text.replace(old,'    COUNTS.setdefault(venue, [0, 0])[:] = [0, 0]\n')
path=HERE/'xv_tops.py'
path.write_text(text,encoding='utf-8',newline='')
print(hashlib.sha256(path.read_bytes()).hexdigest())
