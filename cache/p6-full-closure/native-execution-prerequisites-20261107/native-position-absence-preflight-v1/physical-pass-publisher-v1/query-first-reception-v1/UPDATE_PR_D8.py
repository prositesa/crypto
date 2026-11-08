import json
import subprocess
from pathlib import Path
Q=Path(__file__).parent;gh='C:/Program Files/GitHub CLI/gh.exe'
r=json.loads(subprocess.check_output([gh,'pr','view','156','--repo','prositesa/crypto','--json','body,headRefOid']).decode('utf-8'))
assert r['headRefOid']=='d8a8e56a667c3c2a37e539f5a10adb89903d694c'
body=r['body'].replace('\r\n','\n')
body=body.replace('Current source: `84afc1a41e21d5a0c55ccf8dbf716ba1ff6a70a1`','Current source: `d8a8e56a667c3c2a37e539f5a10adb89903d694c`')
start=body.index('The current `84afc1a41` checkpoint')
end=body.index('\n\nCurrent evidence remains',start)
replacement='''The current `d8a8e56a6` checkpoint is **test-only / SOURCE_WIP** for the eight original causal-negative controls. Their fixture proves/restores the original `fill_no_update` protection, retains a finite exact composed-error set and separately exercises the original primitive on the actual Writer/FULL with genuine physical DispatchRecord/FillRow inputs and exact causal errors. All product bytes remain `536511c8c`. After Docker Desktop recovery, the first official run `SOURCE-QUERY-OLD8-84af` is **RED: 1 failed, 0 passed in 9.87 seconds**: the first case correctly completed its composed refusal, then its new primitive-owner assertion looked up `runtime.core_writer`, whose actual property performs a bounded Writer call. The original guard refused that getter on its own Writer before the primitive was reached. The other seven cases remain **UNRUN**; this is a fixture cause and no downstream product defect is inferred. The narrow correction captures the same genuine Writer before callbacks and uses that original reference at four call sites. Whole-module inverse proof is exact and every original defect, trigger-restoration, refusal and financial assertion remains intact.

Ruff, formatting and strict mypy pass for the corrected test. The previous exact `84afc1a41` default pre-gate was **STATIC GREEN** with all 159 affected-owner paths printed; a fresh current `d8a8e56a6` default pre-gate is running. No new Docker leg starts until Root's isolated UID diagnostic releases its slot. The next scope is the failed one plus seven unrun controls only, with no five-, 20- or 28-case replay. The earlier Docker HTTP500 incident occurred before this actual first pytest run and is retained as separate infrastructure evidence.'''
body=body[:start]+replacement+body[end:]
p=Q/'PR_BODY_d8.md';p.write_text(body,encoding='utf-8')
subprocess.run([gh,'pr','edit','156','--repo','prositesa/crypto','--body-file',str(p)],check=True)
print('Updated actualold8RED1/0+7UNRUN/getterfix/currentd8 pendingPG, noHEADmove')
