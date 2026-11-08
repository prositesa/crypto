import hashlib
import json
import subprocess
from pathlib import Path

Q = Path(__file__).parent
GH = 'C:/Program Files/GitHub CLI/gh.exe'
view = json.loads(subprocess.check_output([GH, 'pr', 'view', '156', '--repo', 'prositesa/crypto', '--json', 'body,headRefOid,url']))
assert view['headRefOid'] == 'a6c0d5272aeb5b91b632ca48075d0736c842b041' if False else view['headRefOid'].startswith('a6c0d5272')
old = view['body'].replace('\r\n', '\n')
body = old.replace('Current source: `3f0ec615504b734d877527ae1a66c738dc488983` (result-only documentation; verified native test head `d8a8e56a6`)', 'Current source: `a6c0d5272` (result-only documentation; latest verified native test head `96538f3c0`)')
needle = 'The old-eight fixed-delta independent review is pending;'
assert body.count(needle) == 1
body = body.replace(needle, 'The old-eight independent fixed-delta review is **CLOSED0** (`INDEPENDENT_OLD8_FIXED_DELTA_REVIEW_E11.json`, SHA256 `8b238eddea2e4c0c1eacc8d4f813fbc0b781c4d447ec64ebf73894e3b729d908`);')
anchor = '\nCurrent evidence remains in canonical `query-first-reception-v1/`'
assert body.count(anchor) == 1
addition = '\nThe next existing absence frontier is **measured RED / SOURCE_WIP**. `SOURCE-ABSENCE6-91558` first failed before the consumer: a default PAPER fixture row met the genuine LIVE audit owner, producing `ROW_AUDIT_BOOK_REFUSED` (1 failed, 0 passed in 2.97 seconds). Its test-only correction keeps both strict position images, proof predecessor and final lookup in the same real LIVE book without changing original clock cuts, Count defects or oracles. The current clean default pre-gate is STATIC GREEN on `96538f3c0`, with all 159 affected-owner paths printed. Official `SOURCE-ABSENCE6B-96538` is **RED: 1 failed, 0 passed in 3.39 seconds**, with a clean unchanged source/tool/plan receipt: the actual owned corrected-clock positive passed its clock/type checks and reached the original `IntentRepository.position_absence_pending`, where comparison with fresh raw host time incorrectly refused the captured corrected cut (`OWNERSHIP_POSITION_ABSENCE_FUTURE_CLOCK_REFUSED`). The five remaining offset/Count/MAX cases are **UNRUN**. `ABSENCE_CAUSE.json` preserves the actual consumer cause separately from the earlier setup failure. The narrow consumer-only Count/range remedy is proposed in `ABSENCE_REMEDY_PROPOSAL.json`; no production correction has been applied. These are native Store/owned Clock controls with synthetic server/proof DATA, not a Source pass or readiness/financial authority. The isolated native slot was released; completed Query scopes were not replayed.\n'
body = body.replace(anchor, addition + anchor)
assert body != old
target = Q / 'PR_BODY_ABSENCE_CAUSE.md'
target.write_text(body, encoding='utf-8', newline='\n')
subprocess.run([GH, 'pr', 'edit', '156', '--repo', 'prositesa/crypto', '--body-file', str(target)], check=True)
(Q / 'PR_ABSENCE_CAUSE_UPDATE.json').write_text(json.dumps({'head': view['headRefOid'], 'url': view['url'], 'body_sha256': hashlib.sha256(target.read_bytes()).hexdigest(), 'result': 'ACTUAL_ABSENCE_CONSUMER_RED_REMEDY_PENDING_NO_PRODUCT_CHANGE'}, indent=2) + '\n', encoding='utf-8', newline='\n')
