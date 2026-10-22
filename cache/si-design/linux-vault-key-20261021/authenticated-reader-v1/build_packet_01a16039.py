"""Pin this standalone read-only cache delta and raw evidence, stdlib only."""
from pathlib import Path
import ast
import base64
import copy
import hashlib
import json

here = Path(__file__).resolve().parent
si = here.parent
project = here.parents[3]
parent = si / "composition-v1"
source = here / "source"
name = "src/trader_safebox/vault/filevault.py"
errors = "src/trader_safebox/vault/errors.py"
tests = "tests/safebox/vault/test_file_vault_read.py"
sha = lambda p: hashlib.sha256(p.read_bytes()).hexdigest()
dump = lambda n: ast.dump(n, include_attributes=False)
pins = {p.relative_to(source).as_posix(): sha(p) for p in sorted(source.rglob("*")) if p.is_file()}
base = json.loads((here / "base-pins.json").read_bytes())
assert len(base) == 18 and len(pins) == 20 and set(pins) - set(base) == {name, tests}
assert pins[name] == "6f565b048f1b230664037a5da646942ec02ceefb5a970b60236b0486229302de"
assert pins[errors] == "b7f36e8d516d179ec3d2e9e04be57cbf04649102acf3170946c0653b7f1c75b7"
assert pins[tests] == "4cecca266135c118dfa614163cca2b6c08ed6d081f905d5916e8d1b1a4f5e2de"
for relative, digest in base.items():
    assert digest == sha(parent / "source" / relative)
    if relative != errors:
        assert pins[relative] == digest
assert not any("conftest" in r or Path(r).name.startswith("test_") for r in base)
oldbytes, newbytes = (parent / "source" / errors).read_bytes(), (source / errors).read_bytes()
assert newbytes.startswith(oldbytes)
olderrors, newerrors = ast.parse(oldbytes), ast.parse(newbytes)
assert [dump(n) for n in newerrors.body[:len(olderrors.body)]] == [dump(n) for n in olderrors.body]
newclasses = newerrors.body[len(olderrors.body):]
assert [n.name for n in newclasses] == ["VaultFileAbsentError", "VaultPermissionError", "VaultStorageError"]
for node, message in zip(newclasses, ["ABSENT", "PERMISSIONS", "STORAGE_UNAVAILABLE"], strict=True):
    assert isinstance(node, ast.ClassDef) and [dump(n) for n in node.bases] == [dump(ast.Name(id="VaultUnavailableError", ctx=ast.Load()))]
    method = node.body[1]
    assert isinstance(method, ast.FunctionDef) and method.name == "__init__"
    assert len(method.body) == 1 and message in ast.unparse(method)

draft = ast.parse((here / "history/draft-440423e4/filevault.py").read_bytes())
initial = ast.parse((here / "runs/run0001/source" / name).read_bytes())
draftperform = next(n for n in draft.body if isinstance(n, ast.FunctionDef) and n.name == "_perform")
initial.body = [copy.deepcopy(draftperform) if isinstance(n, ast.FunctionDef) and n.name == "_perform" else n for n in initial.body if not (isinstance(n, ast.FunctionDef) and n.name == "_acquire")]
assert dump(draft) == dump(initial)
staticold = ast.parse((here / "runs/run0001/source" / name).read_bytes())
final = ast.parse((source / name).read_bytes())
changed = {"_components", "_fs_reason", "_directory_ok", "_file_ok", "_perform", "_close_once", "_io_closed"}
oldfuncs = {n.name: n for n in staticold.body if isinstance(n, ast.FunctionDef)}
final.body = [copy.deepcopy(oldfuncs[n.name]) if isinstance(n, ast.FunctionDef) and n.name in changed else n for n in final.body if not (isinstance(n, ast.Assign) and any(isinstance(t, ast.Tuple) and any(isinstance(x, ast.Name) and x.id == "_DIRECTORY_MODE" for x in t.elts) for t in n.targets))]
assert dump(staticold) == dump(final)

old65 = ast.parse((here / "runs/run0003/source" / tests).read_bytes())
old70 = ast.parse((here / "runs/run0005/source" / tests).read_bytes())
new70 = ast.parse((source / tests).read_bytes())
target = "test_nonempty_native_authenticated_index_does_not_decrypt_entry"
oldtest = next(n for n in old70.body if isinstance(n, ast.FunctionDef) and n.name == target)
newtest = next(n for n in new70.body if isinstance(n, ast.FunctionDef) and n.name == target)
at = next(i for i, n in enumerate(oldtest.body) if isinstance(n, ast.Assert) and "result[1].entries == index.entries" in ast.unparse(n))
assert isinstance(newtest.body[at], ast.Assert) and "len(" in ast.unparse(newtest.body[at])
assert "is not record" in ast.unparse(newtest.body[at + 1])
assert '"sealed"' in ast.unparse(newtest.body[at + 2]) or "'sealed'" in ast.unparse(newtest.body[at + 2])
newtest.body[at:at + 3] = [copy.deepcopy(oldtest.body[at])]
assert dump(old70) == dump(new70)
old65functions = {n.name: n for n in old65.body if isinstance(n, ast.FunctionDef)}
newfuncs = {n.name: n for n in old70.body if isinstance(n, ast.FunctionDef)}
additions = set(newfuncs) - set(old65functions)
assert additions == {"test_nonempty_native_authenticated_index_does_not_decrypt_entry", "test_reader_ignores_umask_and_uses_later_matching_detached_key", "test_real_inplace_mutation_between_read_and_poststat_is_corrupt"}
assert {n for n in old65functions if dump(old65functions[n]) != dump(newfuncs[n])} == {"test_close_once_reverse_order_failure_precedence_and_process_control"}
reuse = {
    "closure": "AST-selected18parentfiles includingerrors, no oldtests/conftest;17basebytesunchanged+errorsoldcompletebyteprefix+3fixedclasses+newfilevault/newtest=20total. Existingcomposition/envelope/indexcodec/entry/subkeys/Secret/key source rawexact, no actual source dependency or docs/memoryfreeze inrunner.",
    "source_registration_fix": "Peer sourceonly review found draft440 open->fds.append gap underMemoryError. Preserved440bytes. Beforefirsttest, added_acquire toclose unregisteredFD onceonregistrationfailure andreraisefirstfailure;all3opensdelegate. Remove_acquire/restore_perform reconstructs WHOLEdraftASTexact. No old440runtimeclaim. NativeFD+controlledFailAppend regression andfreshR09functional mutant verifycleanup branch; no rawkeychange.",
    "static_source": "run0001 staticRED; finalsource only normalizesnativepartcomparison to tuplemembership, adds documented0700/0600constants, makes3privateboolargs keyword-only/calls explicit, andnarrow noqa forfixedstage/refusal andpreservedcontrol cleanup. Restoringexact7namedfunctionnodes/removingmodeconstantassignment reconstructs WHOLErun1sourceAST. Allruntime65/70 usesexact6f565 source. No productpolicy/threshold change.",
    "test65_to70": "Allold65 functions/helpers exact exceptcloseprecedence function adds2control-flow cases whilekeepingoldsuccess/format/controlpaths/assertions. Threeadditionalfunctions prove nonemptyactualnativeentryindexwithoutentrydecrypt, umask+latermatchingkey, realinplacemutation. Originalnative Secret wipedaftersealing; no realkeyfiles.",
    "test70_oracle_correction": "run0005 70A/B each69PASS+1functionalRED: original_EntryRecord dataclass has eq=False, so successfuldecode deliberatelyreturnsdifferentrecordobjects. Finalnewtest replacesoneidentity-basedtupleequalityassert withlen1/detachedidentity/all5fieldsexact assertions. Restoringjust3assertnodes tooldone reconstructs ENTIREold70moduleAST. No source/data/originaldomain/entryauth relaxed. Freshfinal70x4/statics3 executednewasserts.",
    "harness": "Onlynewtest_file_vault_read collected. ExistingHypothesisprofile configured500 butnewtests use noHypothesis strategies; no500example/fuzz claim. Two harmless pytestalreadyimportedHypothesis rewritewarnings remainliteralraw; serializationwarning refusaltests separatelyexpectzeroemission. Private /vault-test tmpfs supplied0700uid1000/noexec; no/tmp ancestorpolicyrelaxation, noaccount/rootrepo/networkmounts.",
}
(here / "reuse-proof.json").write_bytes((json.dumps(reuse, indent=2) + "\n").encode())

def read_run(number):
    folder = here / "runs" / ("run" + str(number).zfill(4))
    r = json.loads((folder / "receipt.json").read_bytes())
    snapshot = {p.relative_to(folder / "source").as_posix(): sha(p) for p in sorted((folder / "source").rglob("*")) if p.is_file()}
    assert snapshot == r["source_before"] == r["source_after"] and len(snapshot) == 20
    assert r["network"] == "none" and not r["account_mounts"] and not r["root_repo_mount"]
    inner = (folder / "run_inner.py").read_bytes().decode()
    assert "'tests/safebox/vault/test_file_vault_read.py'" in inner
    assert "hashlib.sha256(path.read_bytes()).hexdigest()==expected[path.relative_to(root).as_posix()]" in inner
    for row in r["results"]:
        assert "/vault-test:rw,noexec,mode=0700,uid=1000,gid=1000,size=16777216" in row["command"]
        for stream in ("stdout", "stderr"):
            assert sha(folder / (row["label"] + "." + stream + ".txt")) == row[stream + "_sha256"]
        p = row["proof"]
        assert p["source_pins"] == snapshot and p["uid"] == 1000 and p["home"] == "/home/tester"
    return folder, r

runtime = []
for number in [6, 7, 8]:
    folder, r = read_run(number)
    assert r["source_before"] == pins
    for row in r["results"]:
        p = row["proof"]
        assert row["exit"] == 0
        if p["kind"] == "pytest":
            assert p["cases"] == len(p["collected"]) == 70
            assert p["failures"] == p["errors"] == p["skips"] == 0
            assert p["cases_by_file"] == {"test_file_vault_read.py": 70}
            assert p["utf8_mode"] == (0 if p["leg"] == "A" else 1)
        else:
            assert len(p["tools"]) == 3 and all(t["exit"] == 0 for t in p["tools"])
    runtime.append({"path": (folder / "receipt.json").relative_to(here).as_posix(), "sha256": sha(folder / "receipt.json"), "platform": r["platform_requested"], "results": [{"label": row["label"], "exit": row["exit"], "cases": row["proof"].get("cases")} for row in r["results"]]})
history = []
for number in [1, 2, 3, 4, 5]:
    folder, r = read_run(number)
    if number == 5:
        assert r["source_before"][name] == pins[name]
        assert all(row["proof"]["cases"] == 70 and row["proof"]["failures"] == 1 and row["proof"]["errors"] == row["proof"]["skips"] == 0 for row in r["results"])
    history.append({"path": (folder / "receipt.json").relative_to(here).as_posix(), "sha256": sha(folder / "receipt.json"), "source": r["source_before"][name], "test": r["source_before"][tests], "exits": [row["exit"] for row in r["results"]], "note": {1: "initialstaticRED", 2: "statics3GREEN65", 3: "65A/Bx64GREENhistoricaltest", 4: "statics3GREENold70", 5: "70A/B69PASS+1testoracleREDrecordeqFalse"}[number]})

mf = here / "mutation-run0001"
m = json.loads((mf / "receipt.json").read_bytes())
plan = json.loads((mf / "plan.json").read_bytes())
assert m["exit"] == 0 and m["source_before"] == m["source_after"] == pins
assert m["network"] == "none" and not m["account_mounts"] and not m["root_repo_mount"] and m["proof"]["original_source_exact"]
assert "/vault-test:rw,noexec,mode=0700,uid=1000,gid=1000,size=16777216" in m["command"]
rows = m["proof"]["rows"]
assert len(rows) == 13 and len(plan["mutants"]) == 12
textsource = (source / name).read_bytes().decode()
byid = {row["id"]: row for row in plan["mutants"]}
for row in rows:
    assert row["errors"] == row["skips"] == 0
    if row["id"] == "BASELINE":
        assert row["cases"] == len(plan["baseline_tests"]) and row["failures"] == row["exit"] == 0
        assert row["source_sha256"] == pins[name]
    else:
        assert row["cases"] == row["failures"] == row["exit"] == 1
        mutant = byid[row["id"]]
        assert textsource.count(mutant["before"]) == 1
        expected = hashlib.sha256(textsource.replace(mutant["before"], mutant["after"]).encode()).hexdigest()
        assert expected == row["source_sha256"] != pins[name]
    for stream in ("stdout", "stderr"):
        raw = base64.b64decode(row[stream + "_b64"], validate=True)
        assert hashlib.sha256(raw).hexdigest() == row[stream + "_sha256"] == sha(mf / (row["id"] + "." + stream + ".txt"))
for stream in ("stdout", "stderr"):
    assert sha(mf / (stream + ".txt")) == m[stream + "_sha256"]
scope = si / "authenticated-reader-root-cache-scope.json"
assert sha(scope) == "2e837dd41fb1f9308a8a42b89457bfe82fdbac4e1e09dd7ed3ed29c36b632a67"
externalpaths = [scope, si / "authenticated-reader-next-scope-root.json", si / "authenticated-reader-independent-design-review-linux-01a16039.json", si / "authenticated-reader-independent-design-peer-r11-v1.json", si / "file-io-next-scope-r11-01a16039-v1.json", si / "prepare_authenticated_reader_linux_01a16039.py", parent / "packet.json", parent / "root-review-01a16039.json"]
external = {p.relative_to(project).as_posix(): {"sha256": sha(p), "bytes": p.stat().st_size} for p in externalpaths}
evidence = {p.relative_to(here).as_posix(): {"sha256": sha(p), "bytes": p.stat().st_size} for p in sorted(here.rglob("*")) if p.is_file() and p.name != "packet.json"}
packet = {
    "status": "CACHE_ONLY_AUTHENTICATED_READER_70X4_GREEN_PENDING_ROOT_AND_PEER_REVIEW",
    "source": name, "errors": errors, "tests": tests, "source_pins": pins, "runtime": runtime, "history": history,
    "api": "read_index(directory:str,candidates:tuple[Subkeys,...],*,expected_uid:int,expected_namespace:str)->same(header,index,selectedSubkeys) as acceptedcomposition.open_index_file",
    "scope": "Exactly3delta: newfilevault.py, olderrorscompletebyteprefix+3fixedIOclasses, newfocusedtest.17basefilesrawexact/errorsprefixretained/20total. Readonly/no create/write/lock/unlink/fallback/cache/defaultpath/uid/keyintake/entryplaintext or service state. Noactualsource/docs/memory/grants/git/MANIFEST/router/network/model/account/realkeys or old133/171/82suites. Standalonecachepins only, noHF/SAME2/globalfreezeguard.",
    "duties": {
        "capture": "BeforeI/O exactnativetuple+allcomposition._held_keys captures freshvalidatedholders aroundnativekey_id/opaqueAEADreferences, no rawcopy/derive/masterview. Anyinvalidtuple/item/constructorException ->wholeNone, nevervalidprefix/emptytuple; validemptytuple remains(). _namespace capturesvalidnativeimmutableorNone. Public deletes originalcandidates/expected_namespace beforefirstfilesystemcall, then finallydropsheldrefs beforeownraise. Selectedreturned isdetachedactualusedholder, notinputidentity.",
        "anchors": "Explicitnativeabsolute lexicalpath; rejectNUL/empty/dot/dotdot/trailing/rootonly/PathLike. Plainnativeuid0..4294967294,no sentinel. Slash/componenthelddirfd DIRECTORY|NOFOLLOW|CLOEXEC, directoryuid0orexpected/no022, finalexactexpected0700. FixedprimaryrelativeRDONLY|NOFOLLOW|CLOEXEC|NONBLOCK thenregular/uid/exact0600 fstat before read. Ciphertexthardlinksallowed. No filesystemfallbackorancestor stringre-resolution.",
        "bounded_auth": "Original1MiBprestat/cap+1 repeatedshortreads/cumulativecapbeforejoin/exactEOFdeclaredlength/prepostdevino size/nstimes uidgid mode nlink. Physicalcap/length/snapshotrefuseCORRUPT beforeauth. Everycompleteboundedstablefile includingshort/badheader passesacceptedcompositionexactlyonce; parser/key/auth/index/namespaceprecedence unchanged withNone typedcasts. Exactnativeclassidentity map includesInvalidNameError->NAME; originalcrypto_refuseaftercleanup, newIOclassesfixedABSENT/PERMISSIONS/STORAGE_UNAVAILABLE.",
        "fd_cleanup": "Acquirehelper registersimmediately andattemptsunregisteredFDcloseonceonappendfailure beforereraisingfirstfailure. OwnedFDlist drainsreverseonce acrosssuccess/refusal/processcontrol, noblindFDretry. Ordinaryclosefailure cancelsnominalsuccess->STORAGE whilepreservingspecificclosedrefusal; activeBaseException wins overcleanupcontrol; cleanupcontrolonotherwisenormaloperationpropagatesafterremainingattempts. Testsinjectclose-after-actualclose; no promiseagainstunknownfailedclose leakage.",
        "privacy": "Closedhelpers returnnormally, outerdeletespaths/originalinputs/heldkeys/namespace/parts thenfreshIOclassorcomposition._refuse outsideexcept; fixedownframes noOSError path/text/blob/index/key/Secretrefs/cause/context. No cache ofindex/plaintext/metadata. Typedgraphownertrust/opaqueAEADimmutablecopylimits preserved; asyncBaseException/caller/introspection erasure excluded.",
    },
    "verification": "Final70focusedcases eachA/Bx64+A/BARM64 0fail/error/skip; statics3all0. ExistingimmutablePython3.14.8 images,networknone/sourceRO/privatecopy/user1000/defaultHOME,noaccount/rootrepomounts, privateDocker/vault-test0700uid1000tmpfs. Genuineencryptednonemptyindex+realSecretsealedthenwiped, noentrydecrypt; realnofollow/FIFO/dirs/specialmodes/hardlinks/shortreads/inplacemutation/atomicrename, realFDstability/closecounts. Controlledowner/device/stat/growth/OSError faults explicitlydistinguishedfromprivilegednativeoracles.",
    "causal": {"path": "mutation-run0001/receipt.json", "sha256": sha(mf / "receipt.json"), "baseline_cases": rows[0]["cases"], "mutants": 12, "ids": [r["id"] for r in rows[1:]], "result": "FreshfocusedbaselinePASS;12sourcecontrols each1functionalFAIL/0error/skip, allmutantsourcehashes reconstructedfromcurrent6f565 andliteralrawbytehashesverified. No oldmutantssuites reused.", "limits": "R06 substitutesprev asprimary inabsencefixture, notanimplementedfallbackalgorithm. R04 dropsgrowthguard andfailsboundedrequest/refusal oracle. R09 omitsunregisteredFDclose undercontrolledFailAppend/nativeFD. Controls cover actualpublicoracles exceptexplicitprivateacquire registrationbranch; notexhaustivemutationcoverage."},
    "limits": [
        "Readfoundation only, notfullFileVault/VaultProtocol orSI3/P4-V/importgrant/deployment/serviceOPEN/READY/signingpermission. Writer/create/flock/atomicreplace/prevbackup/recovery/rotation/antirollback andplatformpowerloss/disk/no-swap/keydelivery remainfutureowners.",
        "Exactstatcomparison conservative: legitimate rename/linkactivityinsidewindow mayrefuse. StableoldFDcanreturn historicalgeneration ifrenamebeforeprestat orafterpoststat; no everyrename-detection/newest-at-return/retry/currentness/durability/rollbackresistance claim.",
        "SameUID/rootadversarialmutation/metadataforgery/arbitraryPythonintrospection/concurrentprivategraphmutation outsideisolation. Originalcandidatesdetachedcontaineronly; opaqueAESGCM objects/library/callerimmutablekeycopies notwiped. No rawkeyintake/realkeyfiles used.",
        "Owner/device metadata refusals testedthroughcontrolledfstatstubs explicitly; genuineprivilegeddifferentuid/device-node platformproof notclaimed. Actualmode/FIFO/symlink/hardlink/tmpfs/nativeencryptedbyte tests are real isolatedLinux operations.",
        "Cleanupinjections closeFDfirstthenraise; actualunconfirmedcloseerror couldleaveanunrecoverableresource andisnotretried. Oneattempt/remainingcleanup/activeprocesscontrol precedence isproved, notunconditionalnoleakunderarbitraryfailedclose. AsyncBaseException tracebacksecret-erasure/callerframes/immutablememory wiping notclaimed.",
        "Hypothesis500profileisharnessconfigurationonly; newtestsarefixed/parametrized, nofuzz/performance/economic/model/account/market/READY evidence. Parentcacheacceptance unaffected; standaloneclosure excludesactualdocs/memory/globalfreeze inputs.",
    ],
    "external_pins": external, "evidence_pins": evidence,
    "next": "Root/peer independentcomplete6f565/b7f36/4cecca/source20/base17+errorsprefix/70x4/statics3/historical69+1RED/correctionAST/fresh12controls review. Noactualadoption or furtherimplementation inferred.",
}
out = here / "packet.json"
assert not out.exists()
out.write_bytes((json.dumps(packet, indent=2, ensure_ascii=False) + "\n").encode())
print(out, sha(out), len(evidence), len(external))
