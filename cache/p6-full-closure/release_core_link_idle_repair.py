from pathlib import Path
import json
import subprocess

root=Path("C:/Users/NSDAA/CRYPTO")
repo=root/".claude/worktrees/wf_9d669769-6a3-9"
receipt=root/".cache/p6-full-closure/core-link-idle-v1/native-before/P6-CORE-LINK-IDLE-BASELINE-39b-result.json"
result=json.loads(receipt.read_text(encoding="utf-8"))
assert result["exit"]==1 and not result["qualified"]
assert result["summary"]["steps"]["pytest-B"]["report"]["outcomes"]=={"failed":1}
path=repo/"docs/HANDOFF.md"
lines=path.read_text(encoding="utf-8").splitlines()
ix=next(i for i,line in enumerate(lines) if line.startswith("- **P6 integrated startup CURRENT CLAIM"))
lines[ix]+=" IR08actualnativeBASELINECONFIRMED39b/1891/ZIP2905b191 ONEFAILTimeoutError/rawadf92c0986b1707ec5c7c9ea07c698029b302a1889679890c4bd77fd62624b52, source/ZIP/image/Pythonheld; zeroPASStrulyRED, notacceptance. IndependentSAMEreviewerconfirmedMAJORsource113-118/receive269/InvocationSession305/321; separateCore_next_frameidle-safe. BEFORECODEexplicitSIGNEDownerRELEASE ONLY src/trader_harness/supervisor/link.py _read_frame minimalfirstbyteawaitoutsideinnerdeadline, thenONEunchangedremainingprefix+bodydeadline; connectouterwholeHELLO232-244ASTheld, allotherfunctions/rate/custody/nonce/cancel/EOF/length/defaultbudgets unchanged. Test36ba9bceFROZENnoedits; preserveold23nodes+newrawUnixpositiveoracle. ROOTnextfailed1+genuinelyaffectedexistingpartialheader/body/cancel/lengthcontrols, actualUID1001silentHELLOexplicitUNRUNunlessrealfixturequalified. No newflag/protocol/HOME/default/permission/schema orbigtimeout."
first=next(i for i,line in enumerate(lines) if line.startswith("- 2026-10-30:"))
lines[first]="- 2026-10-30: أكد فحصUnixالفعلي خلل خمول اتصال العقول:الإطار الصحيح يُرفض لأن المهلة تبدأ قبل أول بايت. النتيجة الفاشلة محفوظة؛ يبدأ إصلاح ضيق يحفظ مهلةHELLOوالإطار الجزئي والإلغاء، دون إطالة المهلة."
ix=next(i for i,line in enumerate(lines) if line.startswith("| P6 Core link idle and frame deadline semantics |"))
lines[ix]="| P6 Core link idle and frame deadline semantics | ROOT01a187fc / win-naji; signedownerproduction-onlyrepair | Actual39b/1891/ZIP2905 ONEFAILTimeoutError/rawadf92c09sourceheld, independentIR08MAJOROPEN. Minimal_read_framefirstbyteawaitoutsideinner/remainingprefix+bodyonebudgetRELEASED; connectouterHELLO/allotherfunctionsASTheld, test36baFROZEN. Nextfailed+affectedguardsnative; no timeoutinflation/wire/rate/custody/permissionchange, actualUID1001silentHELLOUNRUN. |"
path.write_text("\n".join(lines)+"\n",encoding="utf-8",newline="\n")
for argv in (["git","add","docs/HANDOFF.md"],["git","commit","-m","docs(p6): preserve actual idle link failure and release minimal repair"],["git","push","origin","claude/p6-attestd-runkinds"]):
    subprocess.run(argv,cwd=repo,check=True)
