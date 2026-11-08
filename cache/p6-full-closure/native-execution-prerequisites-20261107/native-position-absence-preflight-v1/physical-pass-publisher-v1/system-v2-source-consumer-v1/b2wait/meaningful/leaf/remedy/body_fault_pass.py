from __future__ import annotations
import json,subprocess
from pathlib import Path
Q=Path(__file__).parent
body=(Q/'PR_PHYSICAL_BODY.md').read_text(encoding='utf-8')
start=body.index('Current d916e8da6 changes only')
end=body.index('\nSixteen separate Store')
replacement=('The test-only correction at d916e8da6 authenticates the exact injected cause and sole identical quiescence failure, and retains the same pre-cancel lease/real receipt/final financial root/installed completion task plus sticky READ_UNCONFIRMED. All 100 original assertions remain (123 total), the successful `[none]` executable-path AST inverse is exact, and every product source blob and schema test byte is unchanged. Root\'s test-delta review is CLOSED0_SOURCE, with current default pregate STATIC GREEN159/CLEAN.\n\n'
             'Both corrected physical cases now pass on native ARM: ROOT-RECON-FAULT2-D916-ARM, PASS2/CLEAN/complete in 200.88 seconds with zero skips/deselections. Their original failures remain preserved. This qualifies 14 distinct cases across preserved runs: genuine `[none]` 1, schema 11, physical faults 2. It is not a new fourteen-case run or whole-Source acceptance. The current branch head is only a HANDOFF result carrier above the tested source.\n')
body=body[:start]+replacement+body[end:]
body=body.replace('Historical work is paused while the two physical controls are corrected. ','')
(Q/'PR_FAULT_PASS_BODY.md').write_text(body,encoding='utf-8')
gh='C:/Program Files/GitHub CLI/gh.exe'
argv=[gh,'pr','view','156','--repo','prositesa/crypto','--json','headRefOid,isDraft,state,body']
before=json.loads(subprocess.check_output(argv))
assert before['headRefOid']=='da0d8563a3167a91bfbedb4452e861314f64fc58' and before['isDraft'] and before['state']=='OPEN'
subprocess.run([gh,'pr','edit','156','--repo','prositesa/crypto','--body-file',str(Q/'PR_FAULT_PASS_BODY.md')],check=True)
after=json.loads(subprocess.check_output(argv))
assert after['headRefOid']==before['headRefOid'] and after['isDraft'] and after['state']=='OPEN'
assert after['body'].replace('\r\n','\n').strip()==body.strip()
(Q/'PR_FAULT_PASS_OK.json').write_text(json.dumps({'head':after['headRefOid'],'body_exact':True,'draft_open':True,'distinct_native_cases':14,'not_a_new14run':True,'fullSource_phase_acceptance':False},indent=2)+'\n',encoding='utf-8')
print('Same da0 draft/open PR156 body current; native14 distinct preserved, no whole-Source acceptance.')
