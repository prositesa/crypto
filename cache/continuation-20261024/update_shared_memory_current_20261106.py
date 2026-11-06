from pathlib import Path
import hashlib
import json

R=Path('C:/Users/NSDAA/CRYPTO')
P=Path('C:/Users/NSDAA/.claude/projects/C--Users-NSDAA-CRYPTO/memory/project_pr-workflow.md')
before=P.read_bytes(); lines=before.decode('utf-8').splitlines()
updates={
 '- Genuine HUMAN LOGOUT/REMOVE': '- Genuine HUMAN LOGOUT/REMOVE current SAME PR48 SOURCE ADOPTED b71544paths+hoststatic41GREEN; checkpoint896d addsjournal/currentRPCfixture+9publiccases (lease46), branchdocse390. FirstactualARM344=320P24F4776 preserved. Correctedcheckpoint+JSONfixture29c1/7a307 actual8962284ZIP3193 failed+affected41 now32P9F201dfc, sourceprepostheld/native2283/bootstraponlyoriginalrefusal/removedtrue. Checkpoint17affected+originalpublicationoracle PASS; UIDsecondrun/shutdownPASS. RemainingCore4 provedpublicBrainAdmin/ownercontexts mismatch beforetarget; UID5 provedcancelJSONdict passedPythonstrictenum beforedispatch. Cacheminimalfixturefixes underowners; no production/assert/budgetwaiver/32or320replay. Full5/6OPEN, notready/noautoMerge.',
 '- CurrentLOGOUT frozenreviewedsource:': '- CurrentLOGOUT frozenreviewedsource: adopted CoreV2dfc/peer e5470,UIDV3058/peer0ebbe0,p6V3b37/peer ee6080,Rootpublisher5a606/peerda5480,Scope2f531/1563 peer1a8970. OriginalfirstARM boundedhelper51/p6Root51/publisher15 passed within320; twohelper+twostorageRootnative manualsUNRUN. Rootpublisheroldb185/c6 correcteddata59b129 causal3x86jobs queued; oldinvalid15FAIL4e4f/c6Root4fa7 BEFOREtarget retained. ImageWHOLEc652/f0fc exact20router26output old1FAIL657e thenaffected4 actualARM4P e366/sourceheld/removedtrue; no repeat4/image-wheels/Rootfactoryapproval. Driverextension74c/cacheIR701ba sourceonly, oldqueueddriver036unchanged. Currentactualarchitecture/fullgates/mutations/oneintegratedreview/verifiedmerge/release/deploy remainOPEN.',
 '- PR106 ledger guard': '- PR106 ledger guard originalcb1FULL-R1 REDff7/causeCP3UNKNOWN retained. Singlewriter097a/7b5 ROobserver2fix43EACH+7mutants; ordinarymain3dff sourceguard4unchanged, changedarch+whole43+CP3 affected1443PASS EACH ARM6ac/x8615cf. FullR2 actual0a7/2061ZIP6722 controller76879; pytest-B running whileTools/A queue onsharedmax6Docker (notcompleted/no inventedmissingToolsfailure). Branchdocse48ef; currentnewmainpowerqualification stillneeded beforemerge. SI9root.sock-onlySTUCK/UNRESTOREDinit/genesisbinding/review/verifiedmerge/fullP6OPEN.',
}
for prefix,value in updates.items():
    found=[i for i,x in enumerate(lines) if x.startswith(prefix)]
    assert len(found)==1,(prefix,found)
    lines[found[0]]=value
extras={
 '- PR92 actual current integration': '- PR92 actual current integration16dd (ownaa965/testb5bc held), branchdocs86e948; currentmain1d23 ordinarymerged and postmerge0c2f/input8df qualified. Frozen2071ZIP6c0 actual24literalarchselectors=>62PASSARM log6df4/summary244f, nativepack2071ALLtracked (bootstrapnottrackedon16dd), sourceheld/removedtrue/lockFREE. Exactreceipt a77d savedqualificationdir; original8EACH/review74a reused. Oldwhole1a8 RED1e168/causeUNKNOWN, isolated1PASS7bf nonreproonly. Nextcurrentaffectedx86+qualifiedfullgate, no8/reviewrepeat. AsyncRiskCore/NativeOmszeroarg/FinancialB7/report-key95/Engine/Stack genuinewiring/fullE17OPEN.',
 '- Root durable terminal lookup': '- Root durable terminal lookup current896audit3730: existingCore retained_action/retainedclaim/closed-prefixlateACK andUIDowner-local exactresult retention ALREADYreal; do notrelabeleveryretainedproducer missing. Actualgap is durableRoot terminal ACK-loss/restart read-onlylookup/closedABI/nativeprovenance/consumerrehydration. RepeatedRUN correctlyUNKNOWNUNCONFIRMEDREQUEST_REPLAYED, NEVER resendRUN/reinterpretCOMMITTEDorDTO asproof. Historical readonlyretainedreader draft UNADOPTED; frozencontract/producer/tests stillOPEN. ActualCoreRW/RootROoperationscategorymount/nativeClock/Rootfactory/eligibleCLIcaptures alsoOPEN. Noactualcredential/CLI/paid/RouterOSactions.',
}
for prefix,value in extras.items():
    found=[i for i,x in enumerate(lines) if x.startswith(prefix)]
    assert len(found)<=1
    if found:lines[found[0]]=value
    else:
        marker=next(i for i,x in enumerate(lines) if x.startswith('- CurrentLOGOUT frozenreviewedsource:'))
        lines.insert(marker+1,value)
data=('\n'.join(lines)+'\n').encode('utf-8')
assert P.read_bytes()==before
backup=R/'.cache/continuation-20261024/project-pr-workflow-before-20261106.bin'
assert not backup.exists();backup.write_bytes(before)
P.write_bytes(data)
record={'existing_shared_memory_path':str(P),'before_sha256':hashlib.sha256(before).hexdigest(),
 'after_sha256':hashlib.sha256(data).hexdigest(),'historical_checkpoint_preserved':'CURRENT 2026-11-01 Phase17' in data.decode('utf-8'),
 'sync_state_mirror':'UNCONFIRMED; respect existing watcher lock'}
(R/'.cache/continuation-20261024/SHARED_MEMORY_CURRENT_20261106.json').write_text(json.dumps(record,indent=2)+'\n',encoding='utf-8')
print(json.dumps(record),flush=True)
