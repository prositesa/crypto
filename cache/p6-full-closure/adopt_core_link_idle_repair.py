from pathlib import Path
import hashlib
import json
import subprocess

root=Path("C:/Users/NSDAA/CRYPTO")
repo=root/".claude/worktrees/wf_9d669769-6a3-9"
source=repo/"src/trader_harness/supervisor/link.py"
test=repo/"tests/unit/brain/test_link_client.py"
assert hashlib.sha256(source.read_bytes()).hexdigest()=="f75ed58a50b850b68ad7ea9233b7b68bd16c590ae4885ec102358269dda63106"
assert hashlib.sha256(test.read_bytes()).hexdigest()=="36ba9bce3dea673a5e8c97b21f60b23c86fca6e34610faef37d88915ab258395"
packet=root/".cache/p6-full-closure/core-link-idle-v1/repair-selectors.json"
assert hashlib.sha256(packet.read_bytes()).hexdigest()=="8d95703852ec55a6cb71ccf600bc328b131e64c1908ffa4ef96b501c6503631e"
selectors=json.loads(packet.read_text(encoding="utf-8"))["selectors"]
assert len(selectors)==8
path=repo/"docs/HANDOFF.md"
lines=path.read_text(encoding="utf-8").splitlines()
ix=next(i for i,line in enumerate(lines) if line.startswith("- **P6 integrated startup CURRENT CLAIM"))
lines[ix]+=" ADOPTEDIR08production-onlylink f75ed58a/test36baFROZEN: firstbyteawaitoutsideinner thenONEsameprefix+bodydeadline; emptyEOFexpected4andaggregatepartialprefixbytespreserved, bodypartial/cancelunchanged. AllothermoduleASTnodes inclconnectouterHELLO/receive/nonce/peer/rate/sourcebudgetsidentical; staticRuff/mypyGREEN. Original1FAIL/rawadf92c09 retained; ROOTnextfailed1+affectedframing/EOF/length/cancel8literalnodesfromrepair-selectors8d957038(no collectedcount yet). PublicactualUID1001silentHELLOUNRUNexplicit, no fakeACK/ready orSAMEreviewclosingbeforeactualproof. HelperImagepolicy3 andCoreSBreader2active disjoint/newfiles excludedfromthissourcecommit; genuinefactory/ports/phaseOpen."
first=next(i for i,line in enumerate(lines) if line.startswith("- 2026-10-30:"))
lines[first]="- 2026-10-30: حُفظ إصلاح خمول الاتصال:المهلة تبدأ بعد أول بايت وتبقى مهلةHELLOمحدودة، مع حفظ تفاصيل رفضالإطارات المبتورة. فحوص المصدر ناجحة؛ يليها الشاهد الفاشل وضوابط التأطير والإلغاء المتأثرة."
ix=next(i for i,line in enumerate(lines) if line.startswith("| P6 Core link idle and frame deadline semantics |"))
lines[ix]="| P6 Core link idle and frame deadline semantics | ROOT01a187fc / win-naji; integratedPR48 | IR08actualbaseline1FAILadf92c09preserved; production-onlyf75ed58a/test36babyteexact/staticGREEN. Firstbyteoutsideinnerdeadline/remainingprefix+bodyonebudget, aggregateEOFpartial/expected preserved. Allothernodes inclconnectouterHELLOASTheld. Native8nodesUNRUNnext; actualUID1001silentHELLOUNRUN, SAMEreview/wholephaseOPEN. |"
path.write_text("\n".join(lines)+"\n",encoding="utf-8",newline="\n")
for argv in (["git","add","src/trader_harness/supervisor/link.py","docs/HANDOFF.md"],["git","commit","-m","fix(p6): keep authenticated Core links open between frames"],["git","push","origin","claude/p6-attestd-runkinds"]):
    subprocess.run(argv,cwd=repo,check=True)
