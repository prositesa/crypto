from pathlib import Path
import json

HERE = Path(__file__).resolve().parent
out = HERE / 'repair-anchor-v16-stop.json'
assert not out.exists()
out.write_text(json.dumps({'schema': 'v16-cache-helper-stop-before-bundle', 'reason': 'All-six-byte equality assertion caught text newline conversion in copy loop. Original v14/v15 and actual sources untouched. No runtime.'}, indent=2) + '\n')
source = (HERE / 'repair_anchor_fixture_v16.py').read_text()
source = source.replace('v16', 'v17')
old = "    target.write_text(body, encoding='utf-8')"
assert source.count(old) == 1
source = source.replace(old, "    if name == test_name:\n        target.write_text(body, encoding='utf-8')\n    else:\n        target.write_bytes(source.read_bytes())")
target = HERE / 'repair_anchor_fixture_v17.py'
assert not target.exists()
target.write_text(source, encoding='utf-8')
