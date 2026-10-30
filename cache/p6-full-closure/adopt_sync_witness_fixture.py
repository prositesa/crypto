from pathlib import Path
import hashlib
import json
import subprocess

root=Path("C:/Users/NSDAA/CRYPTO")
repo=root/".claude/worktrees/wf_9d669769-6a3-9"
base=root/".cache/p6-full-closure/account-custody-v1"
ready=base/"production-core-tests/fixture-sync-repair/ready-static.json"
assert hashlib.sha256(ready.read_bytes()).hexdigest()=="6337e70aebf912a858ef2c35070a0b0bd0cb35fbadef2d734ccc888fff9ef1bf"
name="tests/unit/service/test_brain_account_production.py"
assert hashlib.sha256((repo/name).read_bytes()).hexdigest()=="21fd41e3222d20d00992c2828343e2ffbaecf1ca28b80e53556e75a9a4e7e103"
result=json.loads((base/"production-native-first-a61/P6-SBOX-CLOCK-AFFECTED-a61-result.json").read_text(encoding="utf-8"))
assert result["qualified"] and result["exit"]==0 and not result["after"]
assert result["log_sha256"]=="fb89c4a61ad8baa43405a90374003b6d87471282eb86ca0cd82602de5fc223bd"
path=repo/"docs/HANDOFF.md"
original=path.read_bytes()
lines=original.decode("utf-8").splitlines()
i=next(i for i,line in enumerate(lines) if line.startswith("- **P6 integrated startup CURRENT CLAIM"))
lines[i]+=" FixtureONLYtest21fd41e3 SOURCE/staticGREEN: onejournalmoduleimport+actual_syncbinding, all69assertions/moduleASTotherwiseheld/realfsynconce. Originalproduction41P2F2f829cpreserved; failed2repairUNRUN. Alsoa61affectedSBoxclock B35PASSfb89c4a6/sourceZIPimageheld; no replayof30/52."
i=next(i for i,line in enumerate(lines) if line.startswith("| P6 Core actual account production wiring |"))
lines[i]="| P6 Core actual account production wiring | ROOT01a187fc source2; coreworker fixture-only test1 / win-naji | Originalpremergea61productionB41PASS2FAIL2f829c preserved/wholebatchRED. TESTONLY21fd41e3 actualjournal._syncwitnessbinding+import; all69assertions/moduleASTotherwiseheld/realfsynconce/staticGREEN; proof6337e70a. Production97cf+2c46byteheld. NEXTfailed2onlynative; 41passingcontrolsnotreplayed. ActualCore1001/mount/P0/whole6OPEN. |"
i=next(i for i,line in enumerate(lines) if line.startswith("| P6 native peer CLOCK and Frozen boundary |"))
lines[i]+=" Premergea61actuallyaffectedoldclockB35PASSfb89c4a6/sourceZIPimageheld, separatefromnew30."
i=next(i for i,line in enumerate(lines) if line.startswith("- 2026-10-30 (ROOT الحالي):"))
lines[i]+=" نجحت ٣٠ حالة CLOCK جديدة و٣٥ متأثرة و٥٢ لسياق الصورة؛ شواهد صلاحيات الإنتاج والراوتر والقبول الكامل باقية."
assert path.read_bytes()==original
path.write_text("\n".join(lines)+"\n",encoding="utf-8",newline="\n")
for command in (["git","add",name,"docs/HANDOFF.md"],["git","commit","-m","test(p6): witness the journal's actual captured fsync owner"],["git","push","origin","claude/p6-attestd-runkinds"]):
    subprocess.run(command,cwd=repo,check=True)
