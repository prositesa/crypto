from pathlib import Path
import hashlib
import runpy
R=Path('C:/Users/NSDAA/CRYPTO');api=runpy.run_path(str(R/'.cache/continuation-20261024/record_terminal_20261105.py'))
P=R/'.cache/p6-full-closure/claude-integrated-review-pr48-20261105/root-ssh-continuity-v2'
assert hashlib.sha256((P/'INDEPENDENT_CRITICAL_REVIEW_PARENT.json').read_bytes()).hexdigest()=='6658338ee342ae15c4e9994b8d9fa364b9a648e0d1d08f6607cce23d7b23b763'
lines=(R/'docs/HANDOFF.md').read_text(encoding='utf-8').splitlines();prefix='- **P6 Root SSH management continuity residual CURRENT'
state=next(x for x in lines if x.startswith(prefix)).split(':** ',1)[1]
state+=' V2sourceREADY16482251/FREEZE800599/317oldasserts/statics6GREEN preservedNOTADOPTED. IndependentcriticalSourceIR6658338e OPEN1P2 ROOTSSH-PID-POSTCOMMIT-01: SafeDirectory.write canos.replace PID thenfaildirectoryfsync; currentcatchsetsmaintenance/UNCONFIRMED butnewPIDleafremains, violatingexplicitabsent-receiptcontract. No claimactualhealth/authbypass (existingSSHparentguard mayrefuse). RootACCEPTS; E11same7sourcelease resumesV3. NarrowIMAGEfailedPIDwrite mustretireanyactualpostreplacePID withvalidatedfixedmetadata/fsync orfailclosedINFRA_HELD ifcannotconfirmretirement; no genericwrite-rollback redesign. RequireactualRootFS postreplace/dirfsyncfault andfailedretirementnegative plusprewritecontrol; allold317/newV2oracles/redaction/closedgraph/guards held. Actualsourcekernelpinsremain125df4448untilclosedIR/adoption; no declaredcurrentV2kernelacceptance.'
api['update'](R,api['checked'](R,'git','rev-parse','HEAD'),'docs: accept post-replace PID receipt review finding before SSH source adoption',[
 (prefix,prefix+' (Root01a187fc / e11_integrated_review / win-naji):** '+state),
 ('| P6 Root SSH management continuity residual |','| P6 Root SSH management continuity residual | Root01a187fc / e11_integrated_review / win-naji | '+state+' |')],
 '- ROOT مراجعةحزمةSSH كشفتحالةكتابةجزئية: قدينشرملفPID ثميفشلfsync. المقترحلميعتمدبعد؛ أُسندلصاحبهتأكيدإزالةالإيصالغيرالمؤكدأوالرفضالآمنعندتعذرذلك، معفحصRootFS فعليلنقطةالفشل. لا ادعاءبتجاوزصلاحياتأوقبولللمرحلة.',cleanup_root_summaries=True)
