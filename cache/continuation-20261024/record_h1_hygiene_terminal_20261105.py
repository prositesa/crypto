from pathlib import Path
import json
import runpy

ROOT=Path('C:/Users/NSDAA/CRYPTO');WORK=ROOT/'.claude/worktrees/p6-attestd-runkinds'
CACHE=ROOT/'.cache/p6-full-closure/claude-integrated-review-pr48-20261105'
root_result=json.loads((CACHE/'high1-repair/native-root-remedy-b0f/P6-HIGH1-ROOT-X86-REMEDY-B0F/result.json').read_text(encoding='utf-8'))
assert root_result['qualified'] is True and root_result['exit']==0 and root_result['report']['status']=='PASS'
assert len(root_result['report']['controls'])==6 and not root_result['before'] and not root_result['after']
x86=json.loads((ROOT/'.cache/continuation-20261024/linux-archives/P6-PR48-HYGIENE-REMEDY-20261105/P6-PR48-HYGIENE-REMEDY-X86/result.json').read_text(encoding='utf-8'))
assert x86['exit']==x86['acceptance_exit']==0 and x86['source_unchanged'] is True
api=runpy.run_path(str(ROOT/'.cache/continuation-20261024/record_terminal_20261105.py'));update,checked=api['update'],api['checked']
for work in (WORK,ROOT):
    lines=(work/'docs/HANDOFF.md').read_text(encoding='utf-8').splitlines();replacements=[]
    prefix='- **P6 integrated HIGH1/HIGH2/HIGH3 CURRENT';line=next(x for x in lines if x.startswith(prefix))
    line+=(' H1 actualnativeRootX86 remedy6controls ALLPASS1b33e983 on frozenb0f/2271ZIPf73d, image/sourceprepostheld, retaineda444254f. '
      'Realdeploy childumask→UID1133group1110 import/access; metadata and directorylisting denied; restartselection andunavailablecode held. '
      'Exactsamewhole330fixture275c asold126DACwitnessf6f; nativeRootFS/DACsupplementONLY, fixturefacts/broker not releaseauthority. '
      'ActualARMRoot/fullreceiver/factory/currentfullgate/phase remainOPEN; literalfixtureP0openlabelhistorical, P0formallyacceptedseparately.')
    replacements.append((prefix,line))
    prefix='- **P6 PR48 frozen inventory/count hygiene CURRENT';line=next(x for x in lines if x.startswith(prefix))
    line=line.replace('x86same144RUNNING','x86same144 nowPASSac62e5b9/sourceheld')
    line+=' BOTH144qualified onlythissource; old3FAILdd0c preserved, completeSOURCE_FILES/BAKED/wheel/alias imagebinding andfinalreview/gates/deploystillOPEN.'
    replacements.append((prefix,line))
    rowprefix='| P6 PR48 frozen inventory/count hygiene |';row=next(x for x in lines if x.startswith(rowprefix));row=row.replace('x86same144RUNNING','x86same144PASSac62e5b9')
    replacements.append((rowprefix,row))
    if any(x.startswith('| P6 HIGH1 runner release access |') for x in lines):
        replacements.append(('| P6 HIGH1 runner release access |','| P6 HIGH1 runner release access | Root01a187fc / win-naji | Real old4dd+fixture275c Rootx86 runner126/EACCESf6f, then SAMEfixture on reviewedH1remedy b0f actual6PASS1b33e983/source+imageheld/retaineda444. Native deploy/UID1133 import+metadata/listdenial/restart+unavailable held; explicitFS/DACONLY notfullreleaseauthority. ARMRoot/fullreceiver/factory/currentgates/phaseOPEN. |'))
    update(work,checked(work,'git','rev-parse','HEAD'),'docs: record genuine Root DAC remedy and both frozen inventory checks',replacements,
      '- ROOT إصلاح صلاحيات العامل اجتاز ضوابط Root الستة على Linux بعد شاهد الرفض القديم، وجرد الخزنة والحاوية اجتاز144 على كل جهاز. هذه نتائج محددة؛ بوابات المنتج والتشغيل الفعلي على الراوتر والنشر النهائي ما زالت مفتوحة.')
