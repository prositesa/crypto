from pathlib import Path
import hashlib
import json
import subprocess

root=Path("C:/Users/NSDAA/CRYPTO")
repo=root/".claude/worktrees/wf_9d669769-6a3-9"
base=root/".cache/p6-full-closure/account-custody-v1/core-startup-recovery"
result=json.loads((base/"temporary-collision/native-baseline-dd7/P6-TEMP-COLLISION-BASELINE-dd7-result.json").read_text(encoding="utf-8"))
assert result["exit"]==1 and not result["qualified"] and not result["after"] and result["log_sha256"]=="35f0cc3fd826edc9f2dea5b4a0285bae349171207e1ef6b6d38c77676a80fac4"
ready=base/"source-repair/ready-static.json"
assert hashlib.sha256(ready.read_bytes()).hexdigest()=="cc0b13c2e0ba79c6bead76d03564a7e7b72a94d5d2bc0fb96847f5540ccf5b91"
source="src/trader/sys/service/brain_account_context.py"
assert hashlib.sha256((repo/source).read_bytes()).hexdigest()=="e1db1d5c04fb4f1e3914c109d250db1c9214f9b2ba32aa60fba0cd1294ab035d"
claim={"owner":"ROOT01a187fc / coreworker nonce-only / win-naji","source":source,
       "before_recovery_ready":"e1db1d5c04fb4f1e3914c109d250db1c9214f9b2ba32aa60fba0cd1294ab035d",
       "scope":"Afteractualdd7/2017/ZIP2c5bfdd9 firstB1FAIL1PASS35f0: existingunknown0600currentPID.seq1 preserved/no successfulread-write-unlink butfreshvalidpublishheld atO_EXCL; nativeNOREPLACEdirectcollisionPASS. ONLY_private_publish temporaryname gainsfresh128bitos.urandom(16).hex suffix +privatebytesconstant16, retainpid/seq andO_EXCL/no-follow/ownedtemp cleanup/nativeNOREPLACE/CAS/custody/atomichelper/sourcefields. Unknownoldtempneverread/deleted/adopted; randomnessfailureorcollisionHELD/no fallback. No test/private/publicprotocol/HUMAN/cap/budget change, no actualPIDreuseclaim. Preserveallrecoverycodee1db separatelyqualified. All tests5bcand3a7byteheld; nextfailedtemporary1+IR15seven+genuinelyaffected22 only, do not replay nativeNoReplace1success.",
       "original_red":"35f0cc3fd826edc9f2dea5b4a0285bae349171207e1ef6b6d38c77676a80fac4"}
(base/"temporary-collision/nonce-source-ownership.json").write_text(json.dumps(claim,indent=2)+"\n",encoding="utf-8",newline="\n")
path=repo/"docs/HANDOFF.md"
original=path.read_bytes()
lines=original.decode("utf-8").splitlines()
i=next(i for i,line in enumerate(lines) if line.startswith("- **P6 integrated startup CURRENT CLAIM"))
lines[i]+=" ActualprivateTEMPdd7/2017/ZIP2c5bfdd9 B1FAIL1PASS35f0cc3f: unknownlegacyinode/data untouched/no successfulaccess, freshpublicationheld atdeterministicO_EXCL; nativeNOREPLACEdirectcollisionPASS. CoreworkerSOURCE2recoverye551/e1db/staticREADYcc0b now frozenWIPnotaccepted; RELEASEnonce-only _publishtempfresh128bitos.urandom16suffix+constant, oldunknownfileuntouched/nativehelperheld/ alltestsheld. CausalREDpreserved, no PIDreuseclaim/no failedNoReplacecase. NativefailedTEMP1+IR15seven+affected22 next afterfinalsourceadoption."
i=next(i for i,line in enumerate(lines) if line.startswith("| P6 Core private temporary collision |"))
lines[i]="| P6 Core private temporary collision | ROOT01a187fc / coreworker nonce-only / win-naji | Actualdd7/2017/ZIP2c5bfdd9 B1FAIL1PASS35f0cc3f: legacycurrentPID.seq1unknowninode preserved/noread-adopt-delete, freshvalidpublishfailsO_EXCL; directnativeNOREPLACEtargetcollisionPASS(no callerprecheck). CausalREDpreserved/DATAonly/notactualPIDreuse. RELEASEnonce-source-ownership _publishONEtemporarynamefresh128bit+privateconstant16, existingcustody/atomichelper/failurecleanup unchanged/alltestsbyteheld. Recoverye1dbWIPready cc0b separatelypreserved. NEXTfailed1nativeonly/nopassedNoReplace1replay. |"
i=next(i for i,line in enumerate(lines) if line.startswith("- 2026-10-30 (ROOT الحالي):"))
lines[i]+=" ثبت تعارض الاسم المؤقت مع بقايا مجهولة؛ يُعالج باسم جديد عشوائي دون حذف البقايا، وضابط عدم الاستبدال الفعلي ناجح ومحفوظ."
assert path.read_bytes()==original
path.write_text("\n".join(lines)+"\n",encoding="utf-8",newline="\n")
for command in (["git","add","docs/HANDOFF.md"],["git","commit","-m","docs(p6): preserve actual temporary collision and release narrow nonce repair"],["git","push","origin","claude/p6-attestd-runkinds"]):
    subprocess.run(command,cwd=repo,check=True)
