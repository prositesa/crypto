from pathlib import Path
import ast
import hashlib
import json
import subprocess

root=Path("C:/Users/NSDAA/CRYPTO")
repo=root/".claude/worktrees/wf_9d669769-6a3-9"
base=root/".cache/p6-full-closure/account-custody-v1/core-startup-recovery/temporary-collision"
ready=base/"READY.json"
assert hashlib.sha256(ready.read_bytes()).hexdigest()=="28282d0dd9c8d92c8836a92cd959c96ec847415a8feb75e6b6dffa3c183c9d9c"
packet=json.loads(ready.read_text(encoding="utf-8"))
test=packet["new_source"]["path"]
assert hashlib.sha256((repo/test).read_bytes()).hexdigest()==packet["new_source"]["sha256"]
context="src/trader/sys/service/brain_account_context.py"
tracked=subprocess.check_output(["git","show","HEAD:"+context],cwd=repo).decode("utf-8")
current=(repo/context).read_text(encoding="utf-8")
def methods(text):
    tree=ast.parse(text)
    return {node.name:ast.dump(node) for node in ast.walk(tree) if isinstance(node,ast.FunctionDef) and node.name in {"_publish","_rename_new","publish_login"}}
assert methods(tracked)==methods(current),"Critical temp/native/API source changed before baseline"
for name,pin in packet["initial_input_pins"].items():
    if name!=context:
        assert hashlib.sha256((repo/name).read_bytes()).hexdigest()==pin,name
path=repo/"docs/HANDOFF.md"
original=path.read_bytes()
lines=original.decode("utf-8").splitlines()
i=next(i for i,line in enumerate(lines) if line.startswith("- **P6 integrated startup CURRENT CLAIM"))
lines[i]+=" PrivateTEMPnewtest5bc103b7 SOURCE/staticREADY28282d0d adopted2cases: explicitlegacyfilenamecollisionDATA preservesunknowninode/bytes/no read-or-adopt; independentactualnativeNOREPLACEtargetcollisionguard. _publish/_rename_new/publish_login AST matchcommitted07b8 despitelegitimateCoreRecovery2WIP. Firstnativebaseline2UNRUN oncommittedsource only; coreworkerWIP excludedandpreserved, no sourcepermissionyetfornonce."
i=next(i for i,line in enumerate(lines) if line.startswith("| P6 Core private temporary collision |"))
lines[i]="| P6 Core private temporary collision | ROOT01a187fc / helperworker test-only / win-naji | SOURCEnewtest5bc103b7/staticREADY28282d0d/2functions2cases: LEGACY_TEMP_COLLISION_DATA actualunknown0600 .account.<currentPID>.1 preserved/no read-adopt-delete, genuinejournal/currentpublisherdesiredfreshstage; directrealnativeNOREPLACEcollision keepsbothinodes/bytes/metadata. Critical_publish/native/APIASTexactcommitted07b8; recovery2WIPdeclarednotbaselineaccepted. FirstnativebaselineUNRUN/no PIDreuse/pastcrash/Core1001/P0 claim. |"
i=next(i for i,line in enumerate(lines) if line.startswith("- 2026-10-30 (ROOT الحالي):"))
lines[i]+=" حُفظ شاهد يمنع تعارض الملف المؤقت مع بقايا مجهولة دون حذفها، وضابط فعلي لعدم استبدال هدف موجود؛ فحصهما الأول تالٍ."
assert path.read_bytes()==original
path.write_text("\n".join(lines)+"\n",encoding="utf-8",newline="\n")
for command in (["git","add",test,"docs/HANDOFF.md"],["git","commit","-m","test(p6): freeze private temporary collision and native no-replace controls"],["git","push","origin","claude/p6-attestd-runkinds"]):
    subprocess.run(command,cwd=repo,check=True)
