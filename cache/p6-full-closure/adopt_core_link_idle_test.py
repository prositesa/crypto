from pathlib import Path
import hashlib
import subprocess

root=Path("C:/Users/NSDAA/CRYPTO")
repo=root/".claude/worktrees/wf_9d669769-6a3-9"
test=repo/"tests/unit/brain/test_link_client.py"
source=repo/"src/trader_harness/supervisor/link.py"
assert hashlib.sha256(test.read_bytes()).hexdigest()=="36ba9bce3dea673a5e8c97b21f60b23c86fca6e34610faef37d88915ab258395"
assert hashlib.sha256(source.read_bytes()).hexdigest()=="1f9d89c4e4887eef06389583bebfaade58d7d275cb92393f257302a61b0e12e8"
path=repo/"docs/HANDOFF.md"
lines=path.read_text(encoding="utf-8").splitlines()
ix=next(i for i,line in enumerate(lines) if line.startswith("- **P6 integrated startup CURRENT CLAIM"))
lines[ix]+=" ADOPTEDlinkidleTESTONLY36ba9bce/production1f9d89c4held; oldmodule23nodes/assertions/payloads/casesASTheld, strictstaticGREEN. NewactualAF_UNIX1.0sidle/frame0.25sthenCALL_REQUESTbyte+decodeexactsuccessoracle, no fakepeer/ACK/ready/retiming/retry/stdwrappermirror. ActualbaselineONEtestUNRUNnext, expectsoldTimeoutError. ConnectouterHELLOdeadlineASTheld; actualUID1001silentHELLOstillUNRUNexplicit. Existingactualpartialheader/body/nativecanceltestsretainedforthenaffectedfixscope, no productionchangebeforeproof/release."
first=next(i for i,line in enumerate(lines) if line.startswith("- 2026-10-30:"))
lines[first]="- 2026-10-30: حُفظ شاهد سببي واحد لخمول اتصال العقول باستخدامUnixفعلي، دون تعديل العميل. فحوص المصدر ناجحة؛ يُشغّل الآن لإثبات الخلل قبل إصلاحه. نجاحات تحديث الملف وسياق الصورة وربطmainمحفوظة؛ السادسة مفتوحة."
ix=next(i for i,line in enumerate(lines) if line.startswith("| P6 Core link idle and frame deadline semantics |"))
lines[ix]="| P6 Core link idle and frame deadline semantics | ROOT01a187fc / win-naji; signedowner test-first | Exactnewtest36ba9bce/staticGREEN, production1f9d89c4byteexactheld. OneactualUnixidle1s/frame0.25sthenvalidCALL_REQUESTsuccessoracle/nativeUNRUN. Allold23nodesASTheld/no fakepeer/ACK/ready. Afterproofminimalfirstbyte+onebodydeadlinefixmustpreserveconnectouterHELLO/cancel/rate/custody; actualUID1001silentHELLOUNRUN. |"
path.write_text("\n".join(lines)+"\n",encoding="utf-8",newline="\n")
for argv in (["git","add","tests/unit/brain/test_link_client.py","docs/HANDOFF.md"],["git","commit","-m","test(p6): expose idle link timeout with an actual Unix stream"],["git","push","origin","claude/p6-attestd-runkinds"]):
    subprocess.run(argv,cwd=repo,check=True)
