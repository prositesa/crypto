from pathlib import Path
import hashlib
import json
import runpy
import subprocess

R=Path('C:/Users/NSDAA/CRYPTO');W=R/'.claude/worktrees/p6-attestd-runkinds'
P=R/'.cache/p6-full-closure/p6-account-control-H2-20261105/logout-producer'
T=P/'implementation/root/lookup29-integrated-v4'
api=runpy.run_path(str(R/'.cache/continuation-20261024/record_terminal_20261105.py'))
def sha(b):return hashlib.sha256(b).hexdigest()
assert api['checked'](W,'git','rev-parse','HEAD')=='60abde459d105332a07ff2518aa62757930e41db'
pins=json.loads((T/'ACTUAL32_SOURCE_PINS.json').read_text(encoding='utf-8'))
assert all(sha((W/n).read_bytes())==h for n,h in pins.items())
assert set(api['checked'](W,'git','diff','--name-only').splitlines())==set(pins)
assert [v['exit'] for v in json.loads((T/'COMBINED_AFTER_EOL_REPAIR_STATICS.json').read_text(encoding='utf-8'))]==[0,0]
assert sha((T/'INDEPENDENT_COMPANION_REVIEW_PARENT.json').read_bytes())=='c7165111eba939ebd0219c28c6a56b39117c5e66c773f5e088c1de5dd768b562'
B=R/'.cache/p6-full-closure/p5-financial-async-owner-20261104/split-goals/financial-facade-v1'
A=B/'native-preparation/B7-PR95-5d9315-PR92-86e948'
result=json.loads((A/'P5-FINANCIAL-OWNER-B7-PR95-X86-result.json').read_text(encoding='utf-8'))
manifest=json.loads((A/'manifest.json').read_text(encoding='utf-8'))
assert result['exit']==1 and result['qualified'] is False and result['before']==result['after']==[]
assert result['image_before']==result['image_after']
assert all(sha((A/'source'/n).read_bytes())==h for n,h in manifest['files'].items())
assert sha((A/'frozen.zip').read_bytes())==manifest['archive_sha256']
producer=(
 'CURRENT THISSOURCECOMMIT adopts29 frozenmetadata files +2Scopecompanions +10FILEsha manifestrefresh (32sourcefiles), SAMEPR48 DRAFT notmainmerged. '
 'CoreV3 READY35c6e205/FREEZE4ef283/IR9286867b, UIDV3 READY126ffa81/FREEZE8eb164/IRd3805d73, Root3V3 READYab470/FREEZEacf997/IR425f30fe: SOURCEreviewCLOSED0, newnativecasesALL_UNRUN. '
 'RootserializedcompanionIRc7165111 CLOSED0; same295manifestrows/kinds/PIN/INVAR/deps, allGrantidentity/count/order/packages/PINNED/functions held, nativeSocketimport615 retained. Conditionalimage unchanged; Claude29released3paths untouched. '
 'ActualcombinedRuff31GREEN; firstformat1RED CRLFwholelifecycle fixture preserved, ONLYCRLF→LF/allmoduleASTexact FIXTURE_EOL_NORMALIZATION; failedformat1nowGREEN, strictmypy29GREEN. Other31candidate bytes exact; finalACTUAL32_SOURCE_PINS.json bindsactualadoption. '
 'ProtectedONEClockdeadline coversCore BEFOREsettings/fullprefix/nativeAccountBook/digest/reply andUID history/Root/complete; historicalBoot/ns/expiryDATA separatefreshnativeClock; exactProfileTable/nativeCoreoriginalaccount/nativeUID+pid+birth+FD required. Durablelookup onlylateUNKNOWN metadata/CAS/fsyncACK, neverRUNretry/APPLIED/activation/pendingrestore/TERMINALpromotion/physicaldebtclear. '
 'ExistingCore retained_action/claim/lateACK/UIDlocalretention reused. ExistingclaimedUNKNOWN/NOT_STARTED producer/codec mismatch staysHELD/OPEN aa791d, recoverREVOKEDfieldcopy remainsseparatesourceobservation; no schemawaiver/cleanupfabrication. '
 'SQL6+Scope615 earlieractualARM89=87PASS2FAIL520952 fixedsourcec188; frozenofficialaffectedtest60ab/2309ZIP20cab nowwaits sharedrouterlock onimmutableGitreviewcopy .claude/worktrees/p6-arch-review-60ab session50147. Oldqueue67828 stoppedONLYwhilewaiting/nochildren/noofficiallaunch, allwaitreceipts kept. No repeatedtests; originalnativecommandrunsONCEwhenfree, sourcebranchnowfreeforintegration. '
 'Original344=320P24F4776/affected41=32P9F201d retained; last9ALLPASS3315e89 closesoriginalfailuresacrossfocusedruns, notfresh344/fullgateGREEN. Imagefixture4ARM e366/no replay. Rootpublisher7nativeX86FS PASS6aa3694/retained7a7; Rootmanual4offlinequalb793/c088 independentlyreviewed7be5, originalfalse receipts preserved, warningb6ac callbackdiagnosednotprovenresourceloss. NoARMRoot/factory/CLI/clock/topologyapproval. '
 'Claudeexclusive repairs121/122 source+localreviewclosed/nativelegsnotyetaccepted;125supervisorRootKERNEL_SHA/entrypoint/PIDresidualsOPEN;29pinlease5b986cf released60ab;31sourcestackingreleased303493 reacknowledged, do notwaitparentacceptance. Rootsoleparentadopter. '
 'NEXT frozenmetadata newordinary+RootFS cases, affectedarchitecture+combinedfullTools/A/B/mutations/currentinputqualification/finalintegratedreview/verifiedmerges. ActualeligibleCLIcaptures/CoreRW-RootROmounts/nativeClock/Rootfactory/SI9/realclassifier+bundle/SIZE/release/deploy/full5/6OPEN. P0formallyaccepted8638579/cleanupb4b separately, finalproductimagesNOTdeployed. '
 'SI12primarypreflightc7b238+reusef303: no retainedexecutableclassifier; SI11candidate17unadopted/historicalRED. No numericdevPRcap; finalSAFEBOX200/CORE400/800/40caps remain, no unsupportedlinecount/exclusionassumption.')
bstatus=(
 'ACTUAL firstB7 nativeX86B TERMINAL RED6PASS1FAIL/logfc2a0e1a2c55c077911e9719c993602f0b5ffd2f52f30061079b7e27fb74a10f; '
 'full2050source/ZIP66e4d3d5/imageheld/ownCIDbeforeafterempty, strictfailure preserved. Nativeconflict-fill fixturebad.quantity+1 but event.original_quantityold triggersactualValueErrorE2_QUANTITY_MISMATCH BEFOREOMS storedsnapshot conflict; no producer/environmentcause inferred. '
 'Root/E11 author CLAIMED existingGoalB WHOLEfixture-only siblingv2: validnativeevidence matchingbadorder, keepexpectedOmsConflictError andalloldassertions/budgets/noeffect/ownership; NOexceptioninjection/sourceguardweakening. RootnonauthorreviewthenFAILED1only, no6replay. '
 'ProductionB54ff remainsEXACT/IR74a reusable. PR95exact5d9315 full2047+PR92 aa965+twoBfiles=3declared overlays, all_git_blobs_match=false/originalmappingretained, no bootstrapomission; staticinput71c2c9/manifestda4910f6. '
 'ActualEngine/appAsyncExitStack composition +retainedphysicalpoolreapBEFOREStoredisposal/OMS10/nativecurrentgates/review/merges/fullE17/full5/6remainOPEN; preservewholefinancialtransaction/zeroargpostcommitfence/lockorder/noLIVE authority.')
mainhead=api['checked'](R,'git','rev-parse','HEAD');canonical=(R/'docs/HANDOFF.md').read_bytes()
oldbranch=(W/'docs/HANDOFF.md').read_bytes()
(T/'BRANCH_HANDOFF_BEFORE_ACTUAL_ADOPTION.bin').write_bytes(oldbranch)
lines=canonical.decode('utf-8').splitlines()
replacements=[
 ('- **P6 genuine HUMAN account LOGOUT/REMOVE producer CURRENT','- **P6 genuine HUMAN account LOGOUT/REMOVE producer CURRENT (Root01a187fc / win-naji; PR48DRAFT):** '+producer),
 ('| P6 genuine HUMAN LOGOUT/REMOVE producer |','| P6 genuine HUMAN LOGOUT/REMOVE producer | Root01a187fc / E11Core14 / UID12 / p6Root3 / Rootserialized4 / win-naji | '+producer+' |'),
 ('- **P5 E17 async native-job / financial facade goals CLAIM','- **P5 E17 async native-job / financial facade goals CLAIM (Root01a187fc / E11 author / win-naji):** '+bstatus),
 ('| P5 E17 async financial publication ownership |','| P5 E17 async financial publication ownership | Root01a187fc / E11 author / win-naji | '+bstatus+' |')]
for prefix,value in replacements:
 indices=[i for i,x in enumerate(lines) if x.startswith(prefix)];assert len(indices)==1;lines[indices[0]]=value
mark=lines.index('## ملخص للمستخدم (Arabic summary for the user)')
end=next(i for i in range(mark+1,len(lines)) if lines[i].startswith('## '))
lines[mark+1:end]=[x for x in lines[mark+1:end] if not x.startswith('- ROOT ')]
summary='- ROOT دُمجت حزم الاسترجاع الثلاث مع بصماتها وصلاحياتها على PR48، واجتازت فحوص التجميع الساكنة بعد إصلاح نهايات أسطر ملف اختبار واحد فقط. اختبار FinancialOwnerB أعطى6 نجاحات وإخفاقًا بسبب بيانات حالة التعارض؛ أُسند تصحيح الحالة وحدها ثم إعادة الإخفاق وحده. اختبارات الاسترجاع الفعلية والبوابات الكاملة والنشر ما زالت مطلوبة.'
lines.insert(mark+2,summary);lines.insert(mark+3,'')
assert (R/'docs/HANDOFF.md').read_bytes()==canonical and api['checked'](R,'git','rev-parse','HEAD')==mainhead
assert (W/'docs/HANDOFF.md').read_bytes()==oldbranch
(W/'docs/HANDOFF.md').write_bytes(('\n'.join(lines)+'\n').encode('utf-8'))
subprocess.run(['git','diff','--check'],cwd=W,check=True)
subprocess.run(['git','add',*pins,'docs/HANDOFF.md'],cwd=W,check=True)
assert set(api['checked'](W,'git','diff','--cached','--name-only').splitlines())==set(pins)|{'docs/HANDOFF.md'}
subprocess.run(['git','commit','-m','feat: add bounded durable account-operation metadata lookup'],cwd=W,check=True)
source=api['checked'](W,'git','rev-parse','HEAD')
for name,h in pins.items():assert sha(subprocess.check_output(['git','show',source+':'+name],cwd=W))==h,(name,'committedGitbytes differ')
subprocess.run(['git','push','origin','claude/p6-attestd-runkinds'],cwd=W,check=True)
assert api['checked'](W,'git','ls-remote','origin','refs/heads/claude/p6-attestd-runkinds').split()[0]==source
latest=(R/'docs/HANDOFF.md').read_text(encoding='utf-8').splitlines()
main_replacements=[]
for prefix,value in replacements:
 main_replacements.append((prefix,value.replace('THISSOURCECOMMIT',source)))
main=api['update'](R,api['checked'](R,'git','rev-parse','HEAD'),
 'docs: record adopted lookup source and preserve FinancialOwner first native RED',main_replacements,summary,cleanup_root_summaries=True)
record={'source_commit':source,'main':main,'actual32_git_blob_pins_verified':True,
 'companion_review':'c7165111eba939ebd0219c28c6a56b39117c5e66c773f5e088c1de5dd768b562',
 'normalized_fixture_proof':sha((T/'FIXTURE_EOL_NORMALIZATION.json').read_bytes()),
 'B7_RED_recorded':True,'B7_E11_author_claim_published':True,'native_metadata_UNRUN':True,'phase_accepted':False}
(T/'ACTUAL_ADOPTION_COMMIT_PROOF.json').write_text(json.dumps(record,indent=2)+'\n',encoding='utf-8')
print(json.dumps(record),flush=True)
