from pathlib import Path
import hashlib,json,runpy,subprocess
R=Path('C:/Users/NSDAA/CRYPTO')
E=R/'.cache/p6-full-closure/p5-native-order-machine-20261106'
I=R/'.cache/p6-full-closure/p6-safebox-vault-production-binding-20261105/sbox-import-legacy-source-20261106/final-source-packet-20261106'
assert hashlib.sha256((E/'source-ready-v1/SOURCE_READY.json').read_bytes()).hexdigest()=='8396fd604ae2b2502bff475af458a3481587af48f445c9bab1e5a1a9c9c115c8'
assert hashlib.sha256((I/'SOURCE_READY.json').read_bytes()).hexdigest()=='c8d5f92e6e933f34c728d9a9848d82e081f5492f42efeb0d5eb32181c778d0a6'
claim={'status':'ONE_NONAUTHOR_INTEGRATED_E2_BATCH_REVIEW_CLAIM','owner':'Root01a187fc coordinator / UID successor nonauthor / win-naji','source_ready_sha256':'8396fd604ae2b2502bff475af458a3481587af48f445c9bab1e5a1a9c9c115c8','source_head':'6d2ef5fdc7fc788187ed49c5d1d665aa7bf0212e','base':'f3d3cf546adf0de8e0ccb6924ab2282951a4ada3','phase_plan_sha256':'a370c67987028d9a8b2e08a17c580e2bc5d9d95d45710ef2bfa88b895616f85d','scope':'Read actual24wholefile pins plus originals/changed dependencies. SQL/TX1/TX2/audit, signDATA SAMEACK-fill-O2, nativeasync physicalownership, sameWriterretired/missingrow nofallback, foreignbootCREATED-onlyO2/noresend, oldoracles, actualpackage/grant/plan inputs. No source edits/tests/native/gate replay or inventeddevPRlinecap.','known_open':'E2-SIGN-CELL-01 queue pop into staged unpersisted_sign permits differentPRIMARY; E11 repairs v2. Baseline6d2 historicalNOTmergeReady; finalbatchclosure includes actualv2delta only aftersource freeze.','excluded':'Root separately reviews closedprivilegedpeer5 PURPOSE/driver. Do not duplicate that review or reproduce qualified boundedtests.','output':'Canonical E2 cache source-pinned findings/disposition with severity/reachablecause/spec/evidence/meaningfulnecessaryoracle. No externalreviewpostuntilRootcoordinates.','author_import':'UIDimportPR135d33b/c8d/f783 frozen/readonly; thisclaim grants no edits to it.'}
p=E/'ROOT_INTEGRATED_REVIEW_CLAIM.json'
assert not p.exists()
p.write_text(json.dumps(claim,indent=2)+'\n',encoding='utf-8')
pin=hashlib.sha256(p.read_bytes()).hexdigest()
helper=runpy.run_path(str(R/'.cache/continuation-20261024/record_terminal_20261105.py'),run_name='helpers')
s=(R/'docs/HANDOFF.md').read_text(encoding='utf-8');changes=[]
e2=(' ActualE2PR134DRAFT frozen24source6d2/SOURCE_READY8396/FREEZE15ae/currentdoc7e5a6; Storefirst10=2P8F3858(twoClockfixture), then8F5b5f slotsvars/source4c11→failed8PASSb8ca; original2NOTreplayed. Servicefirst10=1P9Fe0ba, sourcefreshstore.journalfacade vsnative._journal identity cause; exactnewfactoryfixture77f916→failed9PASS46b9/allsource-index-imageheld/source2121ZIP64b29; originalwrongboot1notreplayed/no fresh10. PRIMARY/LIVEownedclaimfence newnegative1+affected2 actual3PASSe022e00e on08db/source2121ZIP6190/sourceheld. SourceP2 E2-SIGN-CELL-01 OPEN: queuepopstaged_sign mayadmitdifferentPRIMARYbeforestampdurable; E11repairs v2within24/no newTX-fsync/guardwaiver. Baseline6d2 NOTmergeReady, privilegedpeer839c nativeUNRUN. ONEintegratedbatchsource review nowCLAIMED UIDnonauthor/Rootcoordinator, claim'+pin+'; all24/originals/effectiveP5a370/dependencyinputs, canonicalfindings only/no code/test/gate replay. Knowncellfindingfinalv2delta includedbeforebatchclosure. Rootclosedpeer5purpose/driver review separate/notduplicated. Parents/currentarchitecture/wholegates/ARM/genuineClock-PlanInputs-SystemALGO/deploy/full5/6OPEN.')
for prefix in ['- **P5 native E2 persisted order machine CURRENT','| P5 native E2 persisted order machine |']:
    line=next(x for x in s.splitlines() if x.startswith(prefix))
    start=line.find(' ActualWIPcheckpoint7b451')
    if start!=-1:line=line[:start]+(' |' if line.endswith(' |') else '')
    changes.append((prefix,line[:-2]+e2+' |' if line.endswith(' |') else line+e2))
imp=(' Actualimport21 sourceFROZEN d33b1098d5d18a409e8f5f1acfbaaade187c4a2e/SOURCE_READYc8d5f92e/FREEZEf78329ac; ownPR135DRAFT/currentdocsab5c13 source21exact. HostALL18PythonRuff-format-strictmypyGREEN/MF301allrows-kinds-pins-held/ASTf079; ordinary24functions/60literalcasesUNRUN. AuthorUIDSTOPPED/releasedreadonly, Rootintegratedsource review/nativeplan NEXT, actualRootpositive/import/AEADinit-binding/slot/ARMIMAGE/fullgates/merge/deployOPEN. Identicalprimary image no overwrite/reseal/generationchange; wholeRootretrydoeswritefreshimmutableattempt+temporaryciphertextverificationstage, cleanedbeforeACK ortruthfulUNKNOWN, no plaintextstage. Routercontextnow21/29, Root31mustqualifyactualdependencyafterreview ratherthancopyold20/28proof.')
for prefix in ['- **P6 SI9 authenticated initialization and recovery CURRENT','| P6 SI9 authenticated initialization and recovery |']:
    line=next(x for x in s.splitlines() if x.startswith(prefix))
    changes.append((prefix,line[:-2]+imp+' |' if line.endswith(' |') else line+imp))
capture=json.loads((R/'.cache/p6-full-closure/image-input-identity-20261106/SOURCE_CAPTURE_CHECKPOINT.json').read_text(encoding='utf-8'))
extra=(' Sourcecapturepartialcheckpoint'+capture['branch']+' proof'+capture['proof_sha256']+': actualHOSTknownGit+all2354ZIPblob/map verify+4refusals. AuditedB10nativeheldFD/WindowsChangeTime reader reused afterrecordedctime-semanticfailure; WindowsGitDOS metadata explicitformat afterrecordedUnix-onlyfailure; no guardfielddrop. OldallnamedASTheld/WHOLE2staticGREEN, new14unitcasesUNRUN. HelpersNOTwired; typedcontext/4lockedARMwheels/SBwheel-census/nativeCOPYartifactcensus/V2receipts-next. Stillunready/no IMAGEapproval.')
for prefix in ['- **P6 full image input identity CURRENT','| P6 full image input identity |']:
    line=next(x for x in s.splitlines() if x.startswith(prefix))
    changes.append((prefix,line[:-2]+extra+' |' if line.endswith(' |') else line+extra))
prefix='- **ROOT priority merge queue CURRENT'
line=next(x for x in s.splitlines() if x.startswith(prefix))
sync=' Latestmanualsync60421 COMPLETEDexit0 boundedround: main3c367atcapture/up4860/down0/conflicts0/WIP7/backup256; refused18444localdeletions/skipped49257 bysafetyfilters/size/case. NOallow-deletions/lockoverride; routerreachable/drift5 unchangedbyRoot/noautodeploy. Notallcurrentcache/memorymirrorproof; newsource/doccommitsdirectpushverified.'
changes.append((prefix,line+sync))
head=subprocess.check_output(['git','rev-parse','HEAD'],cwd=R,encoding='utf-8').strip()
main=helper['update'](R,head,'docs: claim integrated E2 review and qualify frozen import and source work',changes,'- ROOT الاستيراد تجمد للمراجعة، وفحوص حفظ السجل وربط الخدمة المتأثرة اجتازت إصلاحاتها. مراجعة حالة التوقيع غير المثبتة مستمرة قبل الاعتماد؛ فحص الراوتر وهوية الصورة باقيان. ٥ و٦ مفتوحة ولا نشر للمنتج.',cleanup_root_summaries=True)
(E/'ROOT_REVIEW_CLAIM_RECORD.json').write_text(json.dumps({'main':main,'claim_sha256':pin})+'\n',encoding='utf-8')
print(main)
