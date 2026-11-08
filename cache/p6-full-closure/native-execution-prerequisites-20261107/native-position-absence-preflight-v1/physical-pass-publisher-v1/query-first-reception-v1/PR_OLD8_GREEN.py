import json
import subprocess
from pathlib import Path
Q=Path(__file__).parent;gh='C:/Program Files/GitHub CLI/gh.exe'
r=json.loads(subprocess.check_output([gh,'pr','view','156','--repo','prositesa/crypto','--json','body,headRefOid']).decode('utf-8'))
assert r['headRefOid']=='3f0ec615504b734d877527ae1a66c738dc488983'
body=r['body'].replace('\r\n','\n').replace('Current source: `d8a8e56a667c3c2a37e539f5a10adb89903d694c`','Current source: `3f0ec615504b734d877527ae1a66c738dc488983` (result-only documentation; verified native test head `d8a8e56a6`)')
start=body.index('Ruff, formatting and strict mypy pass for the corrected test.')
end=body.index('\n\nCurrent evidence remains',start)
replacement='''Ruff, formatting and strict mypy pass for the corrected test. Exact `d8a8e56a6` default pre-gate is **STATIC GREEN**, with clean unchanged HEAD/tree/index/tool/plan inputs and all 159 affected-owner paths printed. After Root released the isolated slot, official `SOURCE-QUERY-OLD8-d8a8` is **GREEN: 8 passed, 0 failed, 0 skipped in 44.37 seconds**, with a clean unchanged source/tool/plan receipt. The original trigger refusal/restoration, finite composed-boundary refusal, actual physical original primitive's exact eight causal errors and no-write/financial invariance all passed. The prior first failure is preserved; the five-, 20- and 28-case passing scopes were not replayed. `3f0ec6155` records the terminal result in the same branch's current Now/row/summary. The old-eight fixed-delta independent review is pending; no full 159-path, ARM, default service, whole Source or Phase 5/6 acceptance is claimed. The earlier Docker HTTP500 recovery is separate infrastructure evidence.'''
body=body[:start]+replacement+body[end:]
body=body.replace('`OLD8_PROOF.json` SHA256','`OLD8B_ACTUAL.json` and `OLD8_PROOF.json` SHA256')
p=Q/'PR_BODY_OLD8_GREEN.md';p.write_text(body,encoding='utf-8');subprocess.run([gh,'pr','edit','156','--repo','prositesa/crypto','--body-file',str(p)],check=True)
print('PR156 actual8GREEN/fullcounts/oldRED/boundedpendingreview correct; noSourceHEADmutation')
