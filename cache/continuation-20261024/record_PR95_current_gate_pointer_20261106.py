from pathlib import Path
import runpy
import subprocess
R=Path('C:/Users/NSDAA/CRYPTO');W=Path('C:/Users/NSDAA/.codex/worktrees/p6-status-intent/CRYPTO')
api=runpy.run_path(str(R/'.cache/continuation-20261024/record_terminal_20261105.py'))
head='fc356aa13bd4d2b8e8c4b98a9995ea15f3e28b12'
assert api['checked'](W,'git','rev-parse','HEAD')==head and not api['checked'](W,'git','status','--porcelain')
text=subprocess.check_output(['git','show',head+':docs/HANDOFF.md'],cwd=W).decode('utf-8')
pfx='- **P5 E11 execution configuration integration CURRENT';line=next(x for x in text.splitlines() if x.startswith(pfx));state=line.split(':** ',1)[1]
state=state.replace('No config replay/fullgate;','No config replay;')
state+=' ACTUALGATE_LAUNCHED source'+head+'/2071GitZIPde9a1af4fc9c2570ba15509296d96773fdc74dc98700493a859e435d3148c5f6; sourcephysical+ZIPBEFOREheld, officialhost-wideSLOT_COUNT6/acquire_slot queuesTools/A/B separatelywithoutoverbooking, no require3simultaneousslots blocker. Outerwrapper40407/actual-successor-20261106/full-raw.log andcurrent-full proof, no verdictyet. MainpointerONLY; no automaticmerge/phaseacceptance. ConfigsourceSOURCEreviewsd66a+retrySupplement reused15exact; old400-per-PRreviewmetric supersededactualgovernanceaudit2ab0/843d, finalbundleSOURCE/SIZElimits binding; backoffconsumerdebt outsideconfigurationregistration scope retainedE17.'
api['update'](R,api['checked'](R,'git','rev-parse','HEAD'),'docs: point to qualified PR95 architecture passes and first current full gate',[
 (pfx,pfx+' (Root01a187fc / p6_parent_failure_cleanup / win-naji; PR95DRAFT):** '+state),
 ('| P5 E11 execution configuration integration |','| P5 E11 execution configuration integration | Root01a187fc / p6_parent_failure_cleanup / win-naji; SAMEPR95 | '+state+' |')],
 '- ROOT فحوصمعماريةPR95 الثمانية اجتازت اللابتوب والراوتر ببصماتالمصدرالفعلية. بدأتبوابتهالكاملةTools+A+B علىمصدرمجمد، والانتظاربموزعالحاوياتالرسمي دونتجاوز٦. لا نتيجةنهائيةبعد، ولا إعادةلفحوصالإعداداتالناجحة أو قبولللخطوتين٥/٦.',cleanup_root_summaries=True)
