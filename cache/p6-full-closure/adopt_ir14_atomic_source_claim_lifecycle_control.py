from pathlib import Path
import ast
import copy
import hashlib
import json
import subprocess

root=Path("C:/Users/NSDAA/CRYPTO")
repo=root/".claude/worktrees/wf_9d669769-6a3-9"
base=root/".cache/p6-full-closure/account-custody-v1/core-context-crash"
source="src/trader/sys/service/brain_account_context.py"
test="tests/unit/service/test_brain_context_crash.py"
old_source=subprocess.check_output(["git","show","HEAD:"+source],cwd=repo)
assert hashlib.sha256(old_source).hexdigest()=="0edda17722319716a16241e1cbc83e88def0c8fb7fbee3248406ee3282120442"
old_test=subprocess.check_output(["git","show","HEAD:"+test],cwd=repo)
assert hashlib.sha256(old_test).hexdigest()=="7730c5adbaf025eb7290f52d2b83c4b07884183c094b1466a3e40ffc0d3c4407"
new_source=(repo/source).read_bytes()
new_test=(repo/test).read_bytes()
def without_new(tree):
    tree.body=[n for n in tree.body if not (
        isinstance(n,ast.Import) and any(a.name=="ctypes" for a in n.names)
        or isinstance(n,ast.FunctionDef) and n.name=="_rename_new"
        or isinstance(n,ast.AnnAssign) and isinstance(n.target,ast.Name) and n.target.id=="_RENAME_NOREPLACE"
    )]
    return tree
before=ast.parse(old_source.decode("utf-8"))
after=without_new(ast.parse(new_source.decode("utf-8")))
for tree in (before,after):
    cls=next(n for n in tree.body if isinstance(n,ast.ClassDef) and n.name=="AccountContextPublisher")
    method=next(n for n in cls.body if isinstance(n,ast.FunctionDef) and n.name=="_publish")
    if tree is after:
        old_cls=next(n for n in before.body if isinstance(n,ast.ClassDef) and n.name=="AccountContextPublisher")
        old_method=next(n for n in old_cls.body if isinstance(n,ast.FunctionDef) and n.name=="_publish")
        cls.body[cls.body.index(method)]=copy.deepcopy(old_method)
assert ast.dump(before)==ast.dump(after),"Unexpected sourceAST change outside only_publish/nativehelper/import+constant"
before,after=ast.parse(old_test.decode("utf-8")),ast.parse(new_test.decode("utf-8"))
old_hook=next(n for n in before.body if isinstance(n,ast.FunctionDef) and n.name=="_child_publish")
new_hook=next(n for n in after.body if isinstance(n,ast.FunctionDef) and n.name=="_child_publish")
after.body[after.body.index(new_hook)]=copy.deepcopy(old_hook)
assert ast.dump(before)==ast.dump(after),"Test payload/assert/kill/restart changed outside hook"
python=root/".venv/Scripts/python.exe"
for label,args in (("ruff",["ruff","check","--no-cache",source,test]),("format",["ruff","format","--check",source,test]),("mypy",["mypy","--strict",source,test])):
    done=subprocess.run([str(python),"-I","-m",*args],cwd=repo,stdout=subprocess.PIPE,stderr=subprocess.STDOUT)
    (base/("repair-static-"+label+".log")).write_bytes(done.stdout)
    print(done.stdout.decode("utf-8","replace"),flush=True)
    assert done.returncode==0,label
receipt={"state":"SOURCE_STATIC_ONLY_FIRST_REPAIR_NATIVE_UNRUN","owner":"ROOT01a187fc / win-naji",
         "source_before":hashlib.sha256(old_source).hexdigest(),"source_after":hashlib.sha256(new_source).hexdigest(),
         "only_source_method":"AccountContextPublisher._publish + _rename_new/importctypes/flag1",
         "other_module_ast_held":True,"test_hook_only":"_child_publish actualrename+fsync+Sbarrier; allothermoduleASTexact",
         "test_after":hashlib.sha256(new_test).hexdigest(),"causal_original_red":"86f27c9b738b6bcb7b5c8f6b8c4d3bc069a17a7e2ceb94b05b1453f0562d838f",
         "legacy_aliases":"Never remove/adopt unknownexistinghardlinks, allcustody/nlink1 checksheld",
         "whole6":"OPEN; separateactualCorestartup recovery caller gapnot solved here"}
(base/"atomic-source-static.json").write_text(json.dumps(receipt,indent=2)+"\n",encoding="utf-8",newline="\n")
recovery=root/".cache/p6-full-closure/account-custody-v1/core-startup-recovery"
recovery.mkdir(exist_ok=True)
claim={"owner":"ROOT01a187fc / helperworker test-only / win-naji","new_test_only":"tests/unit/service/test_brain_context_startup_recovery.py",
       "source_readonly":["src/trader/sys/service/brain.py","src/trader/sys/service/brain_account_context.py","src/trader/agent/brain/runtime.py","src/trader/sys/service/brain_admin.py"],
       "scope":"Distinct provisional IR15. Actual production_brain after realCorechild fullypublishes/fsyncs nlink1LOGIN thenSIGKILL, newactualfactory/exclusiveJournalowner must safelyrevokeonlydurablyownedoldpermit beforeadmin/serveradmission soNEWexplicitHUMANsignin canpublish. NO directtest-onlyretire_login(oldSID) call. Preserve wrongjournal/SID/malformed/foreignalias bytes andtypedfixedstartupHELD. Actualfiles/syntheticdirectoryprofile/boot/installationleaf declaredDATA; no Core1001/RO/P0/oldCLIcleanup/signin-deliveryproof. Reuse existingactualfactoryfixtures inshortnativepaths and helpermodels, neveralteroldtestfiles. Need realjournalprovenance/admin/add/minttip+rollover andnewnonce. Sourceuntilcausalproof readonly, no automaticSIGNIN_START/CANCEL/activate/adoption/newcallerflag."}
(recovery/"ownership.json").write_text(json.dumps(claim,indent=2)+"\n",encoding="utf-8",newline="\n")
path=repo/"docs/HANDOFF.md"
original=path.read_bytes()
lines=original.decode("utf-8").splitlines()
i=next(i for i,line in enumerate(lines) if line.startswith("- **P6 integrated startup CURRENT CLAIM"))
lines[i]+=" IR14atomicSOURCE/staticGREEN source"+receipt["source_after"][:12]+" only_publish+nativeLinuxrenameat2NOREPLACE/testHOOK"+receipt["test_after"][:12]+"; allotherAST/custody/nonce/freshness/legacyaliasrefusalheld, original86fcausalREDretained; new4+affectedpublicationnativeUNRUN. NEWIR15provisional distinctactualstartupgap: factory97cf bindsnewpublisher/emptyvolatile_signins andhasno durableorphanrevocationcaller; helperworker TESTONLYnewtest_brain_context_startup_recovery.py claimedwithactualfactoryafterfullypublishednlink1+SIGKILL/exclusivejournal andnewexplicitHUMANstart, source readonlyuntilcausalproof."
i=next(i for i,line in enumerate(lines) if line.startswith("| P6 IR14 Core context crash publication |"))
lines[i]="| P6 IR14 Core context crash publication | ROOT01a187fc / win-naji source1+testhook | AtomicSOURCE/staticGREEN "+receipt["source_after"][:12]+" _publish->actualnativeLinuxrenameat2NOREPLACE withinheldsameFD, helper/import+flagonly; allothermoduleAST/custody/freshness/nonlink1refusalheld. TestHOOK"+receipt["test_after"][:12]+" onlyactualrename/fsync/Sbarrier, allotherkill/restart/payload/assertASTheld. Original83f1FAIL3PASS86fcausalREDpreserved; 3guardsrequirefreshqualification(newpredicateunmasked). NEXTnew4+affectedpublicationnativeFIRST; IR14/whole6OPEN. |"
row="| P6 IR15 actual Core startup orphan recovery | ROOT01a187fc / helperworker test-only / win-naji | CLAIM core-startup-recovery/ownership.json NEWtest_brain_context_startup_recovery.py only: actualfactory/exclusiveJournal afterchildfullypublishesnlink1+SIGKILL; safeownedorphanrevocationbeforeadmission thenNEWexplicitHUMANstart; no directretiretestcaller/autoactivate/CLIcleanupclaim. Wronglineage/SID/custodyheldbytes. Sourcefactory97cf/runtime7bff/currentpublisherreadonlyuntilcausalproof; test/static/nativeUNRUN/MAJORprovisionalOPEN. |"
assert not any(line.startswith("| P6 IR15 actual Core startup orphan recovery |") for line in lines)
i=next(i for i,line in enumerate(lines) if line.startswith("| Phase 6 full closure ("))
lines.insert(i+1,row)
i=next(i for i,line in enumerate(lines) if line.startswith("- 2026-10-30 (ROOT الحالي):"))
lines[i]+=" أُصلح مصدر النشر الذري ويليه فحص الانقطاع؛ تُفحص أيضًا استعادة أذونات الجلسات القديمة عبر مصنع التشغيل الفعلي بعد انهيار Core، وهي فجوة مستقلة ما زالت مفتوحة."
assert path.read_bytes()==original
path.write_text("\n".join(lines)+"\n",encoding="utf-8",newline="\n")
for command in (["git","add",source,test,"docs/HANDOFF.md"],["git","commit","-m","fix(p6): publish Core account permits with atomic no-replace rename"],["git","push","origin","claude/p6-attestd-runkinds"]):
    subprocess.run(command,cwd=repo,check=True)
