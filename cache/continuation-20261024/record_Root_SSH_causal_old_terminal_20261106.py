from pathlib import Path
import json
import runpy
import shutil
R=Path('C:/Users/NSDAA/CRYPTO');W=R/'.claude/worktrees/p6-attestd-runkinds';C=R/'.claude/worktrees/p6-arch-review-60ab'
A=R/'.cache/continuation-20261024/linux-archives/P6-SSH-PUBLIC-CAUSAL-OLD-20261106'
api=runpy.run_path(str(R/'.cache/continuation-20261024/record_terminal_20261105.py'))
r=json.loads((A/'P6-SSH-PUBLIC-CAUSAL-OLD-ARM-result.json').read_text(encoding='utf-8'))
assert r['exit']==1 and r['source_archive_identity_held_before_after'] and r['log_sha256']=='aab443bd3f9e241d9f46ae4155e8fea4ad20b3bf66a3ab13bff420a64b836cdb'
raw=C/'.cache/linux-gate/P6-SSH-PUBLIC-CAUSAL-OLD-ARM/run-0001';s=json.loads((raw/'summary.json').read_text(encoding='utf-8'))
assert s['router']['removed'] and s['complete'] and s['steps']['pytest-B']['report']['outcomes']=={'failed':7,'passed':1}
dest=A/'router-receipts';dest.mkdir(exist_ok=True)
for f in raw.iterdir():
    if f.is_file():
        out=dest/f.name
        if out.exists():assert out.read_bytes()==f.read_bytes()
        else:shutil.copyfile(f,out)
lines=(R/'docs/HANDOFF.md').read_text(encoding='utf-8').splitlines();prefix='- **P6 Root SSH management continuity residual CURRENT'
state=next(x for x in lines if x.startswith(prefix)).split(':** ',1)[1]
state=state.replace('pending onactualGitfullsource.','ACTUAL7FAIL1PASS/logaab443bd3f9e241d9f46ae4155e8fea4ad20b3bf66a3ab13bff420a64b836cdb onactuale96abe13c/full2309GitZIP92219f66 source+archivebeforeAFTERheld/nativeaarch64Py3.14.8/complete/removedtrue; pack2308/bootstraponly1/0skips. PublicsixDATAfaultcases failoldrealIMAGE asintended; livenessDATAcase alsofailsbecauseoldconsumerignoresnewUNCONFIRMEDreceiptmarker. Thisisnewproducer-consumerdenialcontract/DATAONLY, NOTactualoldhealth/authbypassproof. OwnedPIDprobe actual1PASS withrealPID/parent/ticks/childreturn0/5s budgets held =>boundedoldprobe-fixturefaultCLOSED; no freshold4GREENclaim.')
assert 'ACTUAL7FAIL1PASS' in state
state+=' NEXTactualV3sourceIRpostreplacePIDfix andsameaffected7remedy FIRST, nativeRootFS/dash/currentfullgates/actualSSHfactory/integratedreview/verifiedmerge/deploy/full5/6OPEN. CurrentWproductionstill163bab/125df4448; no productionV2/V3adopted.'
repls=[(prefix,prefix+' (Root01a187fc / e11_integrated_review / win-naji):** '+state),
 ('| P6 Root SSH management continuity residual |','| P6 Root SSH management continuity residual | Root01a187fc / e11_integrated_review / win-naji | '+state+' |')]
summary='- ROOT اجتازفحصالهويةبعدإصلاحسياقاستيرادالاختبار، معPID والأبوّةوعلامةالبدءالفعليةعلىالراوتر. وفحصالمصدرالقديمأثبتفشلحالاتIMAGE السبعالمحددة؛ هذهأدلةسببيةلمنافذDATA وليستإثباتتجاوزصلاحيات. إصلاحالإنتاجبانتظارإغلاقتعديلPID الأخيرومراجعته.'
branch=api['update'](W,api['checked'](W,'git','rev-parse','HEAD'),'docs: preserve seven public counterfactual failures and qualified PID probe remedy',repls,summary,cleanup_root_summaries=True)
main=api['update'](R,api['checked'](R,'git','rev-parse','HEAD'),'docs: bind SSH causal evidence and close bounded legacy PID probe fixture',repls,summary,cleanup_root_summaries=True)
(A/'ROOT_CAUSAL_TERMINAL_RECORD.json').write_text(json.dumps({'source':r['head'],'branch':branch,'main':main,'outcomes':{'failed':7,'passed':1},'pid_probe_fixture_closed':True,'production_repair_pending':True,'phase_closed':False},indent=2)+'\n',encoding='utf-8')
print(json.dumps({'branch':branch,'main':main}),flush=True)
