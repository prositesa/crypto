from pathlib import Path
import hashlib
import json
import runpy
import shutil
R=Path('C:/Users/NSDAA/CRYPTO');W=R/'.claude/worktrees/p6-attestd-runkinds';C=R/'.claude/worktrees/p6-arch-review-60ab'
A=R/'.cache/continuation-20261024/linux-archives/P6-SQL-FIXTURE-ARCHIVE-REMEDY-20261106'
api=runpy.run_path(str(R/'.cache/continuation-20261024/record_terminal_20261105.py'))
result=json.loads((A/'P6-SQL-FIXTURE-AFFECTED2-ARM-result.json').read_text(encoding='utf-8'))
assert result['exit']==0 and result['source_archive_identity_held_before_after'] and result['head']=='4342703575595f54511f04a97112390771c9d8b2'
assert result['log_sha256']=='36488211e60fda7e2e1ba9f34140d89131a53410531e88143af0cc3f81057af4'
raw=C/'.cache/linux-gate/P6-SQL-FIXTURE-AFFECTED2-ARM/run-0001';s=json.loads((raw/'summary.json').read_text(encoding='utf-8'))
assert s['router']['removed'] and s['verdict']=='GREEN' and s['steps']['pytest-B']['report']['outcomes']=={'passed':2}
dest=A/'router-receipts';dest.mkdir(exist_ok=True)
for f in raw.iterdir():
    if f.is_file():
        out=dest/f.name
        if out.exists():assert out.read_bytes()==f.read_bytes()
        else:shutil.copyfile(f,out)
lines=(R/'docs/HANDOFF.md').read_text(encoding='utf-8').splitlines()
diag=next(x for x in lines if x.startswith('- **P6 Safety SQL open pretarget diagnostic CURRENT')).split(':** ',1)[1]
diag=diag.replace('FIRSTchangedsharedhelper2phase officialARM next; passingtargetSQLmustexecuteactualSQLite beforeHELD/noheal/noIPC assertions. Nativepack/source/ZIPbeforeAFTER+removedtrue required.',
 'FIRSTchangedsharedhelper2phase officialARM ACTUAL2PASS/0other/log36488211e60fda7e2e1ba9f34140d89131a53410531e88143af0cc3f81057af4 on434270357/realGit2309ZIP5191b821 source+archivebeforeAFTERheld/nativeaarch64Py3.14.8/strictGREEN/complete/removedtrue; pack2308/bootstraponly1/0skips. ActualmalformedSQLite executedinBOTHprepare/open beforeHELD/noheal/noIPC assertions. Original51notreplayed, no fresh52GREENclaim. BoundedSQLfixturefailureCLOSED, fullphaseacceptanceOPEN.')
assert 'officialARM ACTUAL2PASS' in diag
state=next(x for x in lines if x.startswith('- **P6 genuine HUMAN account LOGOUT/REMOVE producer CURRENT')).split(':** ',1)[1]
state=state.replace('FIRSTaffected2phaseARMpending, no51replay.','FIRSTaffected2phaseARMactual2PASS36488211/source2309ZIP5191/sourceheld/strictremovedtrue; boundedSQLfixturefailureCLOSED, no51replay/no fresh52wholeGREEN.')
repls=[('- **P6 Safety SQL open pretarget diagnostic CURRENT','- **P6 Safety SQL open pretarget diagnostic CURRENT (Root01a187fc / UID author / win-naji):** '+diag),
 ('| P6 Safety SQL open pretarget diagnostic |','| P6 Safety SQL open pretarget diagnostic | Root01a187fc / UID author / win-naji | '+diag+' |'),
 ('- **P6 genuine HUMAN account LOGOUT/REMOVE producer CURRENT','- **P6 genuine HUMAN account LOGOUT/REMOVE producer CURRENT (Root01a187fc / win-naji; PR48DRAFT):** '+state),
 ('| P6 genuine HUMAN LOGOUT/REMOVE producer |','| P6 genuine HUMAN LOGOUT/REMOVE producer | Root01a187fc / win-naji | '+state+' |')]
arabic='- ROOT إصلاحfixture الخاص بـSQL اجتاز الحالتين رسميًا على الراوتر؛ نُفذ خطأSQLite الحقيقي ثم ثبت بقاءHELD ومنعالتعديل وIPC. أُغلق هذا العطل المحدد مع حفظ إخفاقاته، دون إعادة٥١اختبارًا ناجحًا أو اعتبار المرحلة كاملة. PR95 وإصلاح بدءSSH يعملان بالتوازي.'
branch=api['update'](W,api['checked'](W,'git','rev-parse','HEAD'),'docs: close bounded SQL fixture fault with both native SQLite witnesses',repls,arabic,cleanup_root_summaries=True)
ledger=next(x for x in lines if x.startswith('- **P6 existing ledger startup precondition CURRENT')).split(':** ',1)[1]
ledger+=' NEWPRECLAIM Root01a187fc / UID passive-diagnostic / win-naji: reuseEXACTexistingtest-onlyplugin198cda68aad6905b2c08cdea512a8e28a79def595b0dd97840a5e5f66576476e first, no newworkertrace/sourcebehavior. Freezeexplicitoverlay actual0a7/2061Git+ONEunchangedplugin, all_git_blobs_match=false/baseHEAD+overlay recorded. Next FIRSTisolatedoriginalfailedMARGIN_TYPE only onx86A officiallinux_gate pytest withplugin -p; ifnonrepro NONREPRO_CONTEXT_UNKNOWN only/no fullGREEN. Source/ZIP/nativeimageprepostguard, literalID/reservedrequestpreflight andstrictcleanup required. No workerhooks/wrappers/callbacks/locals/messages/SQL/schedules/budgetchanges; stage/causeUNKNOWNuntilactualsafeclassreceipt. Preclaimda5581 proposedworkertraceDEFERREDasnotminimal.'
repls+= [('- **P6 existing ledger startup precondition CURRENT','- **P6 existing ledger startup precondition CURRENT (Root01a187fc / UID passive-diagnostic / win-naji; PR106DRAFT):** '+ledger),
 ('| P6 existing ledger startup precondition |','| P6 existing ledger startup precondition | Root01a187fc / UID passive-diagnostic / win-naji; PR106DRAFT | '+ledger+' |')]
main=api['update'](R,api['checked'](R,'git','rev-parse','HEAD'),'docs: record native SQL2 closure and claim unchanged passive ledger diagnostic',repls,arabic,cleanup_root_summaries=True)
(A/'NATIVE2_TERMINAL_RECORD.json').write_text(json.dumps({'branch':branch,'main':main,'source':'4342703575595f54511f04a97112390771c9d8b2','outcomes':{'passed':2},'bounded_fault_closed':True,'phase_closed':False},indent=2)+'\n',encoding='utf-8')
print(json.dumps({'branch':branch,'main':main,'ledger_passive_released':True}),flush=True)
