from __future__ import annotations

import hashlib
import json
import subprocess
from pathlib import Path

Q = Path(__file__).parent
GH = 'C:/Program Files/GitHub CLI/gh.exe'
HEAD = 'd36a25aae14cc81960b0450bdd8f75679f730cf1'


def view() -> dict[str, object]:
    return json.loads(subprocess.check_output([GH, 'pr', 'view', '156', '--repo', 'prositesa/crypto', '--json', 'body,headRefOid,isDraft,state']).decode('utf-8'))


before = view()
assert before['headRefOid'] == HEAD and before['isDraft'] is True and before['state'] == 'OPEN'
(Q / 'PR_BODY_BEFORE_HISTORICAL_RED.json').write_text(json.dumps(before, indent=2) + '\n', encoding='utf-8')
body = before['body'].replace('\r\n', '\n')
old = next(p for p in body.split('\n\n') if p.startswith('Product source remains 7f08ec0b0'))
new = '''Product source remains 7f08ec0b0 and the qualified physical correction remains d916e8da6. Test source 014b8459e appends one genuine partial SYSTEM fill in an earlier financial FULL followed by a complete current flat packet containing old and new fills. The entire previous test module AST and all product source remain exact; focused Ruff/format/mypy, current default pregate (static159/CLEAN) and the independent test-source review qualified that exact control.

The new historical case now has an actual RED1/CLEAN/complete result: ROOT-HISTORICAL-2FULL-014B-ARM, 121.42 seconds. It reached original `PROTECTION_NATIVE_CLOSE_LEDGER_CHANGED` after the genuine partial FULL and its native row/snapshot/financial checks. Source excludes the already stored earlier reducing fill, so the original Cover reducer receives only the later part and retains a nonzero open quantity. The unchanged protection guard correctly refuses the zero-ledger close. Quiescence retains that same failure. Historical adoption is a missing Source/Store producer; no Protection, money, freshness or 30-second guard has been weakened. Final closure and final financial assertions did not pass. Current head d36a25aae records this result in HANDOFF only; product and test source are unchanged.'''
assert body.count(old) == 1
body = body.replace(old, new, 1)
body = body.replace('the new prior-FULL causal case and its producer if required', 'the measured prior-FULL producer gap and its causal case')
path = Q / 'PR_HISTORICAL_RED_BODY.md'
path.write_text(body, encoding='utf-8', newline='\n')
subprocess.run([GH, 'pr', 'edit', '156', '--repo', 'prositesa/crypto', '--body-file', str(path)], check=True)
after = view()
assert after['headRefOid'] == HEAD and after['isDraft'] is True and after['state'] == 'OPEN'
assert after['body'].replace('\r\n', '\n') == body
out = {'head': HEAD, 'body_sha256': hashlib.sha256(body.encode('utf-8')).hexdigest(), 'draft': True, 'state': 'OPEN', 'source_or_test_changed': False}
(Q / 'PR_HISTORICAL_RED_BODY_OK.json').write_text(json.dumps(out, indent=2) + '\n', encoding='utf-8')
print(json.dumps(out, indent=2))
