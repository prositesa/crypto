from pathlib import Path
import json
import runpy

R=Path('C:/Users/NSDAA/CRYPTO');W=R/'.claude/worktrees/p6-attestd-runkinds'
P=R/'.cache/p6-full-closure/p6-account-control-H2-20261105/logout-producer'
api=runpy.run_path(str(R/'.cache/continuation-20261024/record_terminal_20261105.py'))
assert api['checked'](W,'git','rev-parse','HEAD')=='c188074a4897459c47e576c9b9e78fe1052758f9'
status=('CURRENT SAME PR48 sourcec188074a4: exactSQL6 ed316/independentIR e688 +ScopeBrain615515 import-only nativecaller row adopted as WIP; no mainmerge/deploy/phaseacceptance. '
 'Basef3242309/ZIPfc0426 actualaffected36selectors→89cases=87PASS2FAIL/log520952, sourceheld/pack2308 bootstraponly/removedtrue. SQLboundary+nativecallerimport failures nowrepairedsource; NEXT onlyfailed2+changedStore/boot whole3tests+newgrantchecks, not87replay. '
 'Originalb715344=320P24F4776 and89641=32P9F201d retainedhistoricalRED; finalfailed9-only76ee ALL9PASS3315e89, alloriginal24 remedy-qualified acrossfocusedruns, neverfresh344/fullgateGREEN. Imagefixture4ARM PASS e366 retainedbounded20router/26output; completeimage/wheel/aliasbindingstillOPEN. '
 'Rootmanualhelper2(dbcc0,896) andstorage2(54a284,f324) ranexit0; originalstrictreceipts remainUNQUALIFIED, offlineofficialRUNschema rejudge b793/c088 qualifiesONLYthosefourboundedassertions withoutreplay. Correcteddriver75bfe; helper shielded-future warning retainedforlifecycleaudit, notwholefindingclosure. Rootpublisheroldb185/c6 genuineRootfailures d1c505/0c3eff +DATA2F13P84421 retained; actualremedy7 job77887 queued. OldRootPolicyV2 ordering2F1Pb4e6 isvalidcausal; reviewedV3current51ordinary passedinfirst320, no replay. '
 'EFFECTIVE metadata lease33: E11Core14/UID12/p6Root3/Rootserialized4 conditionalimage; nativeKernel-caller/RootIO/grants/image/manifest serializedbyRoot, no Claude10 edits. E11completefrontierV2 READY54608564/14files50newcases, UIDcrossbootV2 READY829b0337/12files(new6; originald2dd preserved), Root3V2 READYc686fc99 stillPREFIX01 residualSTART findingOPEN perIRb55b, CLAIM02 source-remediedpendingnative; authorv3 fixing. AllmetadataUNRUN/CACHEONLY/notadopted; finaloneintegratedreview+dependencyrepin/sourcefreeze/nativeordinary+RootFS required. '
 'Root33claim4f682 plus31addendumce77 preserveactualoneCoreframe BEFOREsettings/prefix/freshBookdigest/reply, sameprotectedUID/RootIOdeadline; currentnativeClock separatehistoricalrequest, no RUNretry/oldexpiryrenewal/activation/pendingrestore/clean-debt authority. ExistingCore retained_action/claim/lateACK/localUID retention ALREADYreal; newdurableRoot ACK-loss route historicalUNKNOWN+result only, existingknownresultreturnsmetadatawithoutnewLOOKUP. '
 'Claude exclusive4repairs: PR1219e9516884 local174+reviewclosed, PR12298c21e3b2 local112+reviewclosed; routerlegsRUNNING (notreadyuntilactualreceipt), Rootmustrefresh2signinMANIFEST hashesatadoption. Supervisor26/27 needs exactnewKernelSHA andentrypoint/PIDwrite residualdisposition; renewal29 pinchainrelease coordinationOPEN. Image31 RELEASED_SOURCE_STACKING onpublishedoperator/context parentdefa/b715 (303493RootACK), no parentacceptance; newerClaude rowreservation mustbereconciled explicitly. '
 'Remainingfull5/6: actualeligibleLOGOUTcapture/registration(allNoneaudit064043), genuineCoreRW/RootRO operationscategory/mounts/nativeClock/Rootfactory/SI9; currentfullTools+A+B/mutations/finalintegratedreview/verifiedmerges/realreleaseclassifier+bundle/SIZE/nativeacceptance/deploy. SI12classifier absentCURRENTsource per2ab0, reusefinderpending; no numericdevcap orunsupportedproduction-onlydenominator waiver. P0formallyGREEN8638579 separatelyaccepted/cleanupb4b; finalproductimagesnotdeployed. No LIVE/paid/signin/RouterOS delegation inferred.')
records={}
for work in (W,R):
 records[str(work)]=api['update'](work,api['checked'](work,'git','rev-parse','HEAD'),
  'docs: align one current P6 state with latest source ownership and evidence',[
   ('- **P6 genuine HUMAN account LOGOUT/REMOVE producer CURRENT','- **P6 genuine HUMAN account LOGOUT/REMOVE producer CURRENT (Root01a187fc / win-naji; PR48DRAFT):** '+status),
   ('| P6 genuine HUMAN LOGOUT/REMOVE producer |','| P6 genuine HUMAN LOGOUT/REMOVE producer | Root01a187fc / E11Core14 / UID12 / p6Root3 / Rootserialized4 / win-naji | '+status+' |')],
  '- ROOT حالة التسليم موحّدة: إصلاحا المعمارية محفوظان، وتوزيع الاسترجاع33 ملفًا بأصحاب منفصلين. إصلاحا كلاودي121/122 اجتازا الفحص المحلي ومراجعتهما، وفحص الراوتر مستمر. المسودات لا تُعتمد قبل إغلاق الملاحظات والفحص الفعلي؛ بوابات٥/٦ والنشر النهائي ما زالت مفتوحة.',cleanup_root_summaries=True)
(P/'CURRENT_COMPACT_STATE_HANDOFF_PROOF.json').write_text(json.dumps(records,indent=2)+'\n',encoding='utf-8')
print(json.dumps(records),flush=True)
