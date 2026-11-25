import json
import subprocess
from pathlib import Path

area = Path(__file__).resolve().parent
before = area / 'PR204_BEFORE_NATIVE_FAILURE.json'
body_path = area / 'PR204_NATIVE_FAILURE_BODY.md'
assert not before.exists() and not body_path.exists()
raw = subprocess.check_output(['gh', 'pr', 'view', '204', '--repo', 'prositesa/crypto', '--json', 'body,headRefOid'])
value = json.loads(raw)
assert value['headRefOid'] == '4f10179bff' or value['headRefOid'].startswith('4f10179bff')
body = value['body']
needle = '- Genuine approved gzip materialized'
assert body.count(needle) == 1
addition = '- Current receiver CODE33136/docs737 ordinarily joins exact journal2 plus DefaultCA setup5; scoped composition review91529f24 closes0, original bounded PG0 selects B32/A2. Original source-bound A1 evidence is retained without promoting it to complete current B+A. The independent original native real-TTL case on737/test2 was actually attempted: INFRA/UNQUALIFIED, receipt3/source clean unchanged, archive9e6b1bfa/resultd02689b0. Attestd did not deliver required L after its R handshake; runner/TTL900 never started and the internal cause is unrecorded. Cleanup is UNCONFIRMED, so test2 namespace/staging/frozen remain held. Source3 bounded diagnostic repair and case-specific public-metadata preparation are authorized; no retry, next composed case or manual cleanup.\n'
body = body.replace(needle, addition + needle)
body = body.replace('no Phase7 native job remains.', 'test2 is held after the native startup failure, with no retry until verified disposition.')
before.write_bytes(raw)
body_path.write_text(body, encoding='utf-8', newline='\n')
print(body_path)
