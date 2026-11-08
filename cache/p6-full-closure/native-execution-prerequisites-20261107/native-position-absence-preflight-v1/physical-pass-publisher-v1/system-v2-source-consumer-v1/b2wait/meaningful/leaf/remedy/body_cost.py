from __future__ import annotations
import json,subprocess
from pathlib import Path
Q=Path(__file__).parent
body=(Q/'PR_BODY.md').read_text(encoding='utf-8')
start=body.index('Current source 9f6168409')
end=body.index('\nRoot dispatches genuine B2')
replacement=('Current source 7f08ec0b0 retains the fixed ReconPublicationData schema with its 109 Domain declarations plus the actual compiled stdlib Fraction dependency. Changed or unknown field/configuration, model rebuild objects, MRO hook/function/code, factory or adapter metadata still falls back to the original fresh compiler without registration. Every dump, strict validation, reencoding, byte/hash/seal/owner check and the 30-second budget stays per call; no values or validation results are cached.\n\n'
             'The native 9f6168409 schema trial failed earlier, during the first PRIMARY query/fill publication, before entering the SYSTEM/B2 close or its diagnostic context. It therefore produced no phase/leaf measurements. Its 30-second timeout and subsequent retirement/Writer AuditWriteError remain preserved; the cleanup error does not establish the original timeout cause.\n\n'
             'Pure-L0 host measurement found the initial metadata guard itself slower than a fresh compiler: 55–57ms versus 24–26ms, with 1,411 repeated metadata layout inspections per lookup. The bounded follow-up now checks each original metadata class layout before all field getters and again before returning the fixed adapter. Layout inspections fall to 22 while all 23,026 definition checks and 110 class checks remain unchanged. Host guard samples fell to 19.8–29.6ms; this is local metadata evidence, not native timing acceptance. A bounded deepcopy(Fraction(1,2)) cofactor check found no namespace change, so no speculative priming was added.\n\n'
             'Eleven pure-L0 host controls pass: the original ten byte/refusal/copy/value/rebuild/hook/metadata/factory tests are unchanged, and a real original-code late-layout mutation control proves that drift after the last declaration still forces a fresh compiler. The original five-construction before-control RED remains preserved. Ruff, format and mypy2 pass. The original 9f source review is CLOSED0_SOURCE; the same batch\'s narrow cost-delta review and current default pregate are pending on frozen 7f08ec0b0. The original service fixture, payload, assertions and budget are byte-identical.\n')
body=body[:start]+replacement+body[end:]
(Q/'PR_COST_BODY.md').write_text(body,encoding='utf-8')
gh='C:/Program Files/GitHub CLI/gh.exe'
argv=[gh,'pr','view','156','--repo','prositesa/crypto','--json','headRefOid,isDraft,state,body']
before=json.loads(subprocess.check_output(argv))
assert before['headRefOid']=='7f08ec0b009b7b2c4f02d80a7cce7e3b94af3beb' and before['isDraft'] and before['state']=='OPEN'
subprocess.run([gh,'pr','edit','156','--repo','prositesa/crypto','--body-file',str(Q/'PR_COST_BODY.md')],check=True)
after=json.loads(subprocess.check_output(argv))
assert after['headRefOid']==before['headRefOid'] and after['isDraft'] and after['state']=='OPEN'
assert after['body'].replace('\r\n','\n').strip()==body.strip()
(Q/'PR_COST_OK.json').write_text(json.dumps({'head':after['headRefOid'],'body_exact':True,'draft_open':True,'native':'7f retryUNRUN; 9f earlierPRIMARYRED retained; physical2HOLD'},indent=2)+'\n',encoding='utf-8')
print('PR156 exact same7f DRAFT/OPEN updated; no source HEAD move.')
