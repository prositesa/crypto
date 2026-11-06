from pathlib import Path
import hashlib
import json
import runpy
import shutil

R=Path('C:/Users/NSDAA/CRYPTO'); W=R/'.claude/worktrees/p6-attestd-runkinds'
A=R/'.cache/continuation-20261024/linux-archives/P6-CHECKPOINT-896D-AFFECTED-20261106'
label='P6-CHECKPOINT-CONTROL-AFFECTED41-ARM'
raw=W/'.cache/linux-gate'/label/'run-0001'
result=json.loads((A/(label+'-result.json')).read_text(encoding='utf-8'))
summary=json.loads((raw/'summary.json').read_text(encoding='utf-8'))
assert result['head']=='896d459aa1c227ff41249963f71053e9616aa23c'
assert result['exit']==1 and result['source_archive_identity_held_before_after']
assert result['log_sha256']=='201dfc01b06df44bb00ccfd9614075451801e601794c358e812f406895f6736b'
assert summary['verdict']=='RED' and summary['router']['removed'] is True
assert summary['steps']['pytest-B']['report']['outcomes']=={'failed':9,'passed':32}
out=A/'native-terminal';out.mkdir()
for p in raw.iterdir():
    if p.is_file():shutil.copy2(p,out/p.name)
shutil.copy2(A/(label+'.log'),out/'wrapper.log')
status=('Actual SAME PR48 WIP b715 firstARM344=320PASS24FAIL/log4776 remains preserved. Reviewed checkpoint correction896d459a '
    '(journal6704/current_rpc3559/wholejournaltestaf005; IR8ee30/ready2ade) and strict JSON fixture29c1/7a307/IRd619 are adopted; '
    'Legacy18/schema/formats/oldasserts/budgets/corruption refusal unchanged. Frozen896d2284/ZIP3193c693 FIRST failed+affected41 ARM now32PASS9FAIL/log201dfc01, strictRED, source+archive held before-after, nativepack2283/bootstraponlyoriginalrefusal/removedtrue. '
    'Checkpoint public publication oracle and all17 affected checkpoint cases PASS; UID second-run/shutdown also nowPASS. '
    'Remaining actualRED: Core four provider-busy AdminVerb cases SettingsRefusedError (owner E11); UID already-received-cancel+foreign-cancel fourfields (owner UID). '
    'Owners diagnose minimal exact cause/cache proposal, no new feature expansion or unchanged32/320/image4 replay. Old7FAIL9347 after canonical-id-only correction remains historicalRED. '
    'Image affected4 actualARM PASS e366/f0fc retainedbounded20input26output only; helper51/p6Root51/publisher15 first320 boundedPASS. '
    'RootFS7 causal/remedy, helper2+storage2 nativeRoot supplements/current architecture/fullTools+A+B/mutations/integrated batch review/verified merge/release/deploy remain OPEN. '
    'Actual CoreRW/RootRO operation mounts/categories/nativeClock/Rootfactory/captured eligible CLI and durable Root ACK-loss metadata-only lookup remain OPEN (existing Core retained_action/claim/lateACK/UID owner-local retention already real; no stale missing-Core claim). '
    'Unknown staysheld/no repeatedRUN. Claude10 releasedpaths exclusive. Full5/6 OPEN; DRAFT/noautoMerge.')
api=runpy.run_path(str(R/'.cache/continuation-20261024/record_terminal_20261105.py'))
records={}
for work in (W,R):
    records[str(work)]=api['update'](work,api['checked'](work,'git','rev-parse','HEAD'),
        'docs: preserve checkpoint native progress and assign remaining nine failures',[
        ('- **P6 genuine HUMAN account LOGOUT/REMOVE producer CURRENT','- **P6 genuine HUMAN account LOGOUT/REMOVE producer CURRENT (Root01a187fc / win-naji; PR48DRAFT):** '+status),
        ('| P6 genuine HUMAN LOGOUT/REMOVE producer |','| P6 genuine HUMAN LOGOUT/REMOVE producer | Root01a187fc / E11Core4 / UID5 / p6Root / win-naji; PR48DRAFT | '+status+' |')],
        '- ROOT فحص896d اكتمل32 نجاحًا و9 إخفاقات محفوظة. فحوص checkpoint المتأثرة نجحت، والباقي4 عند صاحب Core و5 عند صاحب التحكم للتشخيص المحدد؛ لا إعادة للناجح أو إعلان إغلاق٥/٦.')
(out/'HANDOFF_RECORDS.json').write_text(json.dumps(records,indent=2)+'\n',encoding='utf-8')
print(json.dumps(records),flush=True)
