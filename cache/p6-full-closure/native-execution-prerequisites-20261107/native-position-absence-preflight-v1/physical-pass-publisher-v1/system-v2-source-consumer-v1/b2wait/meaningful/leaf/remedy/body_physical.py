from __future__ import annotations
import json,subprocess
from pathlib import Path
Q=Path(__file__).parent
body=(Q/'PR_COST_BODY.md').read_text(encoding='utf-8')
start=body.index('Eleven pure-L0 host controls pass:')
end=body.index('\nEvidence stays')
replacement=('The genuine PRIMARY → Source → SYSTEM → B2 `[none]` path now passes on native ARM: ROOT-SOURCE-COST7F-ARM, CLEAN/complete, 119.12 seconds for the whole test, with every original per-publication 30-second budget and physical-custody assertion unchanged. Root\'s integrated source and narrow cost-delta reviews are CLOSED0_SOURCE. Default pregate on product 7f08ec0b0 was STATIC GREEN159 with identical before/after inputs. This is bounded actual receiver evidence.\n\n'
             'The subsequent original physical controls plus the new schema file finished CLEAN/complete with 11 schema tests passing and two physical tests failing. All eleven schema controls are now actual native evidence. The rollback test incorrectly expected the raw injected RuntimeError, although the original publisher wraps it as AuditWriteError and quiescence retains that same failure. The cancellation test observed real COMMIT and completed the original close before incorrectly requiring the retained physical lease to disappear despite sticky observer debt. Neither failure authorizes clearing debt or changing product behavior.\n\n'
             'Current d916e8da6 changes only those test expectations: authenticate the exact injected cause and sole identical quiescence failure; retain the same pre-cancel lease and authenticate its receipt, final financial root, installed completion task, physical retirement and READ_UNCONFIRMED refusal. All 100 original assertions remain (123 total), and the entire successful `[none]` executable-path AST inverse is exact. Every product source blob and the passing schema file are unchanged. Ruff, format and mypy1 pass; current pregate and Root\'s test-delta review precede rerunning only the failed two. Neither `[none]` nor the eleven passing schema controls will be replayed.\n\n'
             'Sixteen separate Store B2 protocol controls, historical-prior-FULL fill membership, unknown STREAM reception boot and unresolved SYSTEM/ALGO effects remain open. Historical work is paused while the two physical controls are corrected. Whole Source/default factory acceptance, authoritative full gates, main merge, deployment and Phase5/6 closure remain open.\n')
body=body[:start]+replacement+body[end:]
(Q/'PR_PHYSICAL_BODY.md').write_text(body,encoding='utf-8')
gh='C:/Program Files/GitHub CLI/gh.exe'
argv=[gh,'pr','view','156','--repo','prositesa/crypto','--json','headRefOid,isDraft,state,body']
before=json.loads(subprocess.check_output(argv))
assert before['headRefOid']=='d916e8da688431c41d6c3944e9f5c0abd18e7fc3' and before['isDraft'] and before['state']=='OPEN'
subprocess.run([gh,'pr','edit','156','--repo','prositesa/crypto','--body-file',str(Q/'PR_PHYSICAL_BODY.md')],check=True)
after=json.loads(subprocess.check_output(argv))
assert after['headRefOid']==before['headRefOid'] and after['isDraft'] and after['state']=='OPEN'
assert after['body'].replace('\r\n','\n').strip()==body.strip()
(Q/'PR_PHYSICAL_OK.json').write_text(json.dumps({'head':after['headRefOid'],'body_exact':True,'draft_open':True,'native':'NONE1+SCHEMA11PASS retained, physical2 retrypending, no fullSource/phaseclaim'},indent=2)+'\n',encoding='utf-8')
print('PR156 exact same frozen d916 draft/open body current; no source HEAD move.')
