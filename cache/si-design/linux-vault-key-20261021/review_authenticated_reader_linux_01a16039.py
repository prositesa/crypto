"""Independent read-only authenticated-reader design assessment, stdlib only."""
from pathlib import Path
import ast
import hashlib
import json

here = Path(__file__).resolve().parent
project = here.parents[2]
sha = lambda p: hashlib.sha256(p.read_bytes()).hexdigest()
proposal = here / "authenticated-reader-next-scope-root.json"
assert sha(proposal) == "7dc1878d02fcdf1d68dad76d9260c1c4dd8e2d772d94ad1c3a26040bba4b8358"
peer = here / "authenticated-reader-independent-design-peer-r11-v1.json"
assert sha(peer) == "0b74051884ee4ce12693105c951e61d141b234f73f7817f6d9a5939c3fd4edb5"
anchors = {}
for filename, wanted in {
    "composition.py": {"_held_keys", "_refuse", "open_index_file"},
    "envelope.py": {"_valid_subkeys", "open_payload"},
    "fileformat.py": {"read_header"},
    "index_codec.py": {"_namespace", "decode_index"},
    "subkeys.py": {"Subkeys"},
    "errors.py": {"VaultFileCorruptError", "VaultFormatError", "VaultKeyMissingError", "VaultKeyWrongError"},
}.items():
    path = here / "composition-v1/source/src/trader_safebox/vault" / filename
    tree = ast.parse(path.read_bytes())
    found = {n.name: {"line": n.lineno, "last_line": n.end_lineno, "ast_sha256": hashlib.sha256(ast.dump(n, include_attributes=False).encode()).hexdigest()} for n in tree.body if isinstance(n, (ast.ClassDef, ast.FunctionDef)) and n.name in wanted}
    assert set(found) == wanted
    anchors[path.relative_to(project).as_posix()] = {"sha256": sha(path), "bytes": path.stat().st_size, "definitions": found}
evidencepaths = [proposal, peer, here / "file-io-next-scope-r11-01a16039-v1.json", here / "composition-v1/packet.json", here / "composition-v1/root-review-01a16039.json", Path(__file__).resolve()]
pins = {p.relative_to(project).as_posix(): {"sha256": sha(p), "bytes": p.stat().st_size} for p in evidencepaths}
report = {
    "status": "CLEAR_BOUNDED_READ_ONLY_DESIGN_WITH_ROOT_VR01_VR03_AND_EXPLICIT_CLEANUP_DEFAULT_PENDING_ROOT_GRANT",
    "proposal_sha256": sha(proposal), "peer_sha256": sha(peer),
    "implementation_or_IO_or_product_execution_or_actual_adoption_grant": False,
    "conclusion": "Authenticated read_index only is useful as a descriptor-bound filesystem foundation above accepted open_index_file. Root choices resolve the real keycapture/precedence and conservative statwindow questions. No further confirmed blocker found. Exactly3delta remains enough: newfilevault reader,3fixedIO errorclasses appended to copiederrors, newfocusedtest. Writer/lock/create/durability/serviceauthority remain absent.",
    "required_clauses": [
        {
            "id": "LR01-deferred-native-key-context",
            "requirement": "BeforeI/O, exactnative tuple shape and every composition._held_keys(item) capture a new validated Subkeys holder around nativeimmutablekey_id and existingopaque AESGCM index/entry references. No rawkey copy/derive/masterview. Preservevalidemptytuple as(); anyinvaliditem/tuple/holderconstructorException makes ENTIRE capturedcandidatevalue None, nevertruncate/keepvalidprefix/convert toemptytuple. Existing _namespace can capture validnative namespace orNone sentinel without raisingNAMEyet. Remove originalcaller candidates/invalidnamespace/foreigncaptureerror refs BEFORE firstfilesystemcall, notjustbeforefinalraise.",
            "precedence": "Aftervalidatedfilesystem/boundedcompletebytes, call accepted open_index_file exactlyonce using typedcast of heldtuple|None and heldnamespace|None. Originalread_header framing/fixedIDs precedes malformedkeyshape/emptyKEY_MISSING/unmatchedKEY_WRONG/authentication andonlythen index/namespace. Invalidnamesentinel remains distinct from a validemptytuple. No earlykey/namespace refusal may replace ABSENT/PERMISSIONS/STORAGE or header/auth error.",
            "selected_identity": "Return selected DETACHED capturedholder actuallyused bycomposition, never reread or return donatedcallercontainer afterI/O. Its opaqueAEAD references are the validated originals; no rawkey extraction. Existing open_index_file tuple shape staysunchanged, while inputcontainer identity is notpromised.",
        },
        {
            "id": "LR02-held-descriptor-path",
            "requirement": "Exactnative absolute str path/noNUL/emptyinterior-ortrailing/dot/dotdot components and plainnative nonbool expecteduid; noPathLike/env/getuid/defaultpath. Open slash then eachcomponent relativehelddirfd with DIRECTORY|NOFOLLOW|CLOEXEC. Validate everyacquiredFD beforedescending. Root/nonfinal dir uid0orexpecteduid/nogroupotherwrite; final expecteduid/exact0700 includingspecialbits. Do notadd stricter ancestor specialbit policy beyondreviewedrules orrelax/tmp1777.",
            "primary": "Onlyfixed vault.tv1 relativefinalFD, RDONLY|NOFOLLOW|CLOEXEC|NONBLOCK, then fstat regular expecteduid/exact0600 beforeanyread. Ciphertext hardlinks permitted. No directory/file/lockcreation, glob, fallback, unlink/write, or later ancestor re-resolution. Native I/O test root can be /vault-test private tmpfs0700uid1000 undertrusted slash; source/account/rootrepo mounts remainabsent.",
            "closed_shape_default": "Aroot-only '/' path has nofinalcomponent under the stated noemptycomponent contract; reject as PERMISSIONS rather than invent a defaultvault root. Nativeuid bound must be a documented Linuxuid-domain shape, not a productnumericpolicy or inferredruntimeuid. Invalidpath/uidshape is fixedPERMISSIONS beforeI/O; key/namespace malformedshapes deferseparately.",
        },
        {
            "id": "LR03-physical-read-and-auth-once",
            "requirement": "Useonlyoriginal MAX_FILE_BYTES=1048576 andHEADER_BYTES; pre-fstat oversize refuses beforebigallocation, readrepeatedshortreads requesting atmostremainingcap+1, checkcumulative bytes beforejoin/allocation, EOF/declaredstatlength exact. Rejectgrowth/truncation/oversize/changeddev,ino,size,mtime_ns,ctime_ns,uid,gid,mode,nlink as CORRUPT. No unboundedread()/streambuffer ornewchunkthreshold/default.",
            "parser_owner": "Everycompleteboundedstat-stable physicalbytefile, includingshort/badheader, canpass unchangedtoexistingopen_index_file exactlyonce soexistingparser ownsframing/FORMAT precedence. Oversize/readfault/statmismatch arephysicalrefusals beforecomposition. Do notpreparsekeyID/JSON, decryptentries, reencodepayload orcopyoldcodec rules.",
            "race_limit": "Exactmeasured statcomparison is conservative andMAYrefuse legitimateatomicreplacement/backup-linkactivity insidewindow. Itdoesnot detecteveryrename orprovlatency/latest. Historicalauthenticatedoldgeneration mayreturn afterpoststat-before-return, orafterrenamebeforeprestat whenoldFD thenstaysstable. No retry/latest/current-signing/rollbackresistance/durability inference.",
        },
        {
            "id": "LR04-safe-reason-boundary",
            "requirement": "Primary ENOENT onlyafterfullyvalidateddirectory ->ABSENT; ancestor/mountENOENT/unavailable ->STORAGE_UNAVAILABLE. Unsafe/type/uid/mode/anchor/symlink andcontext ELOOP/ENOTDIR ->PERMISSIONS; EACCES/EPERM shouldlikewise fixedPERMISSIONS. OtherOSopen/read/fstat failure ->STORAGE_UNAVAILABLE, noOSError filename/args/text emission. Physicalshape/stat mismatch ->CORRUPT. Afterfilesystemsuccess preserve exactoriginal cryptoCORRUPT/FORMAT/MISSING/WRONG/NAME/UNAVAILABLE andusecomposition._refuse onlyaftercleanup.",
            "mapping_note": "open_index_file canreturnInvalidNameError fromINDEX_OPEN aswellasFILE_OPEN cryptoerrors. Anewreaderclosedmap must includeNAME; blindly calling composition._failure('FILE_OPEN',error) wouldloseit. Reuse exactexistingerrorclasses/reasons, noforeigntext orclass-name-basedmapping. 3newIOclasses fixed constructor messages only; olderrorsAST exactprefix.",
            "lifetime": "Privatecapture/read/auth helpers returnnormalclosedoutcomes. Topfixedraisingframe clearsdirectory/components/capture/candidates/namespace/FDlists/stat/chunks/blob/header/index/selected/resultaliases and anyexception before fresh IOclass orcomposition._refuse. No privateclosure/self/boundmethod trap. Noauthplaintext/cache escapes exceptsuccessreturnindex, noBaseException/caller/introspection/immutableerasure guarantee.",
        },
        {
            "id": "LR05-single-close-attempt",
            "requirement": "Track eachacquired FD immediatelybeforevalidation andattemptclose exactlyonce inreverse acquisitionorder onnormal/refusal/processcontrolflow paths. Do notblindly retryfdnumber aftercloseerror: itsownership mayalreadybeambiguous. Cleanup nevermasks activeBaseException. No unlinking arbitrary/borrowed FDs.",
            "recommended_closed_default": "Onnominalsuccess, anyordinaryclosefailure cancels success intofixedSTORAGE_UNAVAILABLE. Ifa specificclosedrefusal wasalreadychosen, preserveit whileattemptingremainingcloses; activeBaseException alwayswins. This is a proposed explicitcleanup precedence default forrootgrant, notnewproductionpolicy. Aninjectedcloseerrorwithoutactuallyclosingcannot supportanunconditionalnoleakclaim; testcloseattemptcounts andrealFDstability separately.",
        },
    ],
    "focused_future_checks": [
        "Newmoduleonly: realvalidsealedindex/namespace/keyroutes; absentprimary/missingancestor distinct; nofilescreated/noprevfallback, fixedpathname/dirfd pinning. Symlink/FIFO/type/mode/specialbits/owner independentcases; statewhichowner/devicechecks useactualprivilegedfixture versuscontrolledfstatfault, ratherthanclaimnativeoraclefromearlierEACCES.",
        "Realboundedfilesandcontrolledos.read wrappers: repeatedshortreads, EOFdeclaredlengthmismatch, growthcap+1 beforejoin, inplacepoststat change. Atomicrename insidewindow mayrefuse; controlledrenameafterpoststat yieldsoldercompleteauthenticatedgeneration, no automaticretry. Hardlinksallowedwhilestatwindowchanges remainconservative.",
        "Spyactualopen_index_file exactlyonce afterboundedcompletion, zeroonphysicalIOrefusal. Crossbadheader withinvalidkeys/emptykeys/namespace sentinel toproveoldparserprecedence; validheader+malformedkeysUNAVAILABLE, validemptyKEY_MISSING, wrongIDKEY_WRONG, matchingauthfailureCORRUPT thenINDEX/NAME onlyafterauth. No fabricatedauthenticatedmalformedpayloadclaim.",
        "I/Owrapper mutatesoriginalSubkeys key_id/index/entry aftercapture; originalopaqueholdersstillauthenticateandselectedreturnedholderisdetachedactualused. Capturesallcandidatevariants beforefirstI/O anddropsentireinvalidshape, norawkeybuffers/intake/Secretread.",
        "EveryacquiredFD closeattempt count/allordinaryrefusals/controlflow andrealFDcounts undernormalclose. Nominalclosefailure/specificrefusal+closefailure/activeBaseException precedence explicit. Ownedfixederrortraceframes/attrs/cause/context freeofpathcanary/blob/index/key/capture refs.",
        "Freshsmallfunctionalmutants fornofollow/mode/cap/auth-once/no-fallback/cleanup only; statics3/newfocusedA/Bx64ARM/privateDocker tmpfs. No old133/171/82 orpreviousfoundation suites rerun; noactualkeyfiles/router/network/accounts.",
    ],
    "remaining": "Root exact3delta grant afterreview/defaultclosure. ActualSI3/P4-V/grants/importplacement/uidmount/keydelivery/no-swap/platformcontainment, writer/create/flock/atomicreplace/prev/backups/recovery/rotation/monotonicrollbackanchor/realpowerloss, fullVaultProtocol/mail/heartbeat/signing/runtime remainunimplemented. ReadsuccessisnotserviceOPEN orREADY.",
    "source_anchors": anchors,
    "evidence_pins": pins,
}
out = here / "authenticated-reader-independent-design-review-linux-01a16039.json"
assert not out.exists()
out.write_bytes((json.dumps(report, indent=2, ensure_ascii=False) + "\n").encode())
print(out, sha(out))
