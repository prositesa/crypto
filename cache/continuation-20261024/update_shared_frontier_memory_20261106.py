from pathlib import Path
import hashlib
import json

root=Path('C:/Users/NSDAA/CRYPTO')
path=Path('C:/Users/NSDAA/.claude/projects/C--Users-NSDAA-CRYPTO/memory/project_pr-workflow.md')
old=path.read_bytes()
text=old.decode('utf-8')
marker='Historical checkpoint follows; newer HANDOFF/source wins.'
assert text.count(marker)==1
front,tail=text.split(marker,1)
lines=front.splitlines()
replacements={
    '- CurrentclaimedUNKNOWN': None,
    '- Current LOGOUT source': None,
    '- PR95 previous': '- PR95 originalb890/full2107ZIP3a6f wholeRED38c743 and PR1271356/full2111ZIPc451 wholeRED8a15 stayRED/causeUNKNOWN. MonitoringV3 coref6cf326+adapter8c259949 IRfe0be87e CLOSED0SOURCE; source-full127+EXACT2overlays2113/ZIP57311254/allGitfalse. ActualfailedscopeA2PASS c24d4f7a/B1PASS546cc6a9, observedactual3.14.8/source-image-CIDheld/allreportsnonrepro/events[] intentionally suppressed. WrapperinitialINFRA duequietprogressdot preserved; offlineexactdotqualification75bc0b38 no replay upgradesONLYbounded NONREPRODUCTION_CONTEXT_UNKNOWN / DIAGNOSTIC_UNQUALIFIED. OriginalfullREDunchanged/no loadcauseproved. Future genuinelyrequiredwhole/currentcontextrun mayretainreviewedobserver; no repeatedisolatedGREEN.',
}
for i,line in enumerate(lines):
    for prefix,new in replacements.items():
        if new is not None and line.startswith(prefix):
            lines[i]=new
    if line.startswith('- Rootterminal lookup33'):
        lines[i]=line.replace('Earlierprefix10 lacks ownterminalreceipt (unqualified, notGREEN); nofresh12 claim.','Earlierprefix10 unqualified retained; FIRSTqualifiedprefix10 actuald7bb/2345GitZIP7003 ROOT10PASSd27bbc62/source-image-CIDheld, terminalc02a2429/sourceIRd4c12d33. Priorqualified2notreplayed/no fresh12claim.')
lines.extend([
    '- ActualRolePR131cf30 actualproduct9d6: failed3+actuallyaffected24 firstX86PASS8ebf6d53/full2354GitZIP9e52, SAME24ARM55532e09 on487f/2354GitZIP0445, strictcomplete/removed/sourceheld. Existingnativepack2353 excludesonlyfixedbootstrap.toml NOTconsumedbyselectedfunctions, no manualRoleclaim. Other23ARCH X86ONLY, old178/57/195notreplayed. RootTimerb164IR1f4d8/source/mechanicalARM1ae1f33+X868 qualifybounded, no factory/Clockclaim.',
    '- ActualinstalledRoleX86 V1REDd318 missingbrain_runtime_policy inCACHEsetup, fixed11actualDockerLIBCOPY only. V2REDe088dec1 stillstartupfailure/no timeout/source-image-ownCIDheld; retainedtar73b045 sbox-local1010:700 proves_sbox_program sourcecensusPASSED. Rootfalse64KiB readerdiagnosis RETRACTED BEFORE Role sourcechanges: actual_regular MAX_ENV1MiB notMAX_META64KiB. Actualfrontieraudit19e6cc21 preserved. Root ordinaryUID1000native3.14.8 FDprobe3df81dff PROVESsameFD dup2(3,3,True)retainsCLOEXEC, explicitset_inheritable curesactualexecFIFO; actualoriginalRole readernumberUNKNOWN. p6resumed exactONEWHOLERolefixture onORIGINALPR131 forinheritance+validcanonicalinit(oldbodyrejectedasmalformed), UIDholdsimportsamefile/WIP0cb91preserved; mainclaimfbcf1afc. No privilegedRole/ARM/image acceptanceyet.',
    '- ActualimportUID branchcodex/p6-sbox-import-legacy basecf30 current0cb91 explicitlyINCOMPLETE/staticfixes/testsUNRUN. SAMEACK ROOT_IMPORT_LEGACY_SOURCE_ACK.json actual2ce8ae1c at.cache/p6-full-closure/p6-safebox-vault-production-binding-20261105/authenticated-init-producer-audit-20261106 (old20a353 preserved). Rootmainfbcf claims21st src/trader_safebox/gate/server.py BEFOREsource: start_root_maintenance overwriteshandler today, mustbindoptionalexactnativeImportOwner/defaultempty/originalnativeRootguards, no privatehandlerbypass/arbitrarycallback. Literalcontract source/mount/3readonlySCM/fullFileVault.open+checkALL/idempotentciphertext/Rootdurableintent+currentattempt honestUNKNOWN retained. ActualAEADinit/pins/genesis/state_id/slot/normalserve/coherentrestore remainNEXT notimportapproval.',
    '- E2 realnativeorder24path authorE11 activebranchcodex/p5-native-order-machine WIP2ac26da9d thenedits, notREADY/nativeUNRUN. GenuineSAMETX1 CREATED→sameTX2SENTclaim→actualSignedVenueClient sign_ts→sameACK/fill/O2; no DTOproof/newpre-sendfsync/resend/oldClockbudgetchange. RegistrysameWriterstrongowner+retiredtombstone/PRIMARYonly/systemunblocked. RootACK Store→sys→Store architecturecycle repairedwithinStore fixedparameterlessnativebootobserver samebounded128/ASCII/UUIDcontract; serviceexistingread_boot_idBYTEEXACT/no callbackpath/Clockauthority/grantwaiver. Testhistoricalboot overrideDATAonly/restoredbeforestartup, neverlaptoppower.',
    '- H5Claudeexisting12b3d1caf stillownsactualsource; RootONEbatchreviewotherregionssourceclosed but actualM5-34UNKNOWNtraceabilityfindingOPEN perPLAN1170. CACHEONLYoneassembly.json remedyReady309463+independentIR0e5b5455 CLOSED0SOURCE: originalM5-34UNKNOWN; actualcurrentE12fault separatelyNEW-E12-CF-01, sameproducer/anchor/replacement/twokilloracles exact/same406/220RUN/78INSUITE/108UNKNOWN; numberedUNKNOWN46/NEW51. ClaudeadoptsSAMEbranch/updatesactualtable, no729replay/originaldefinitionrecovery. Originalraw729EACH c4ea/83d5 boundedonly/source2156vsGit2154 identityproofOPEN. INSUITEcollect!=actualkill; ARM/currentfullgates/E19/V/verifiedmerge stillOPEN.',
    '- Canonicalmainfbcf1afc actualpushed/remoteverified; latestmanualsync10475stillrunningnooutput (previousLOCK_BUSY respected). Do notkillwatcher/breaklock/allowdeletions; directGitverifications are notcache/sharedmemorymirrorproof. Cache/memorysync remainsUNCONFIRMED untilsuccessfulsync. Continuework/no status-onlyfinal; laptopmuststayON/no restart/sleep/shutdown.'
])
updated='\n'.join(lines)+'\n\n'+marker+tail
backupdir=root/'.cache/continuation-20261024/shared-memory-current-20261106'
backupdir.mkdir(parents=True,exist_ok=True)
digest=hashlib.sha256(old).hexdigest()
backup=backupdir/(digest+'.before-frontier.md')
assert not backup.exists() or backup.read_bytes()==old
backup.write_bytes(old)
assert path.read_bytes()==old
path.write_bytes(updated.encode('utf-8'))
print(json.dumps({'memory_sha256':hashlib.sha256(path.read_bytes()).hexdigest(),'prior_sha256':digest,'tail_preserved':True}))
