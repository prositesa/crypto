from pathlib import Path
import hashlib,json,runpy,subprocess
R=Path('C:/Users/NSDAA/CRYPTO')
C=R/'.cache/p6-full-closure/sbox-role-installed-cohort-20261106'
F=C/'native-driver-v3/P6-SBOX-INSTALLED-34F648-X86-COMPONENT-V3'
result=json.loads((F/'result.json').read_text(encoding='utf-8'))
assert result['raw_sha256']=='52e7cf025190a25d2bf4d1be1593eb69b5c261e5fe0c8be0b7dddc747e8d2441'
assert hashlib.sha256((F/'raw.log').read_bytes()).hexdigest()==result['raw_sha256']
assert result['exit']==1 and result['timed_out'] is False and not result['before'] and not result['after'] and result['owned_containers_after']==''
raw=(F/'raw.log').read_text(encoding='utf-8')
assert 'SBOX-FIXTURE-FD3 {"reader": 3, "before_fix_inheritable": false, "after_fix_inheritable": true}' in raw
assert 'assert "Groups:\\t\\n" in status' in raw
description=('ActualV3current34f/full2354GitZIPdce554 originalfailedmanual TERMINAL_RED raw52e7cf025190a25d2bf4d1be1593eb69b5c261e5fe0c8be0b7dddc747e8d2441/no timeout/allsource-image-ownCIDheld. Actualnative3.14.8 observerreader3/beforeinheritFalse/afterTrue; realroot.sockpositivePID1010:1010 +NNP1/CapEff0/CapBnd0 assertionspassed. FailsOLDliteral Groups\\t\\n substring, actualGroupsfieldunobserved/notretained: cannotinferempty/nonempty/formatbug. Ownretainedtar411737 haslocalstatus+maintenance-lockandendpointretired. Root newexactONEWHOLEfixture claim onSAMEPR131 BEFOREsource: replacefragileliteral withuniqueactualGroupsfield+whitespace-tokenvector EXACTEMPTY plusboundedfieldmetadata. Everyother17nativeassertAST/old64wholeasserts/production/nativepeer/caps/UID/budgets/cleanup exact; groupsnonempty/missing/duplicate MUSTFAIL. No acceptablegroupswidening/forgednativeproof ornewproductcode. ExistingSAME3fixturebugresolvedinactualcurrentrun; originalV2causalityremainsunobserved. Necessarychangedmanual onlyaftermeaningfulDATAguardcontrols/sourcechecks; no earlier24/178/57/195replay. Root ownsonefile untilnextsourcecommit, ARMp6/otherimportUIDsourceactive/disjoint. No role/fullphaseacceptance fromnewfrontier.')
helper=runpy.run_path(str(R/'.cache/continuation-20261024/record_terminal_20261105.py'),run_name='helpers')
role=R/'.claude/worktrees/p6-sbox-role-bootstrap'
old='34f648edbed67523d403e46158f78e0b23d73297'
s=(role/'docs/HANDOFF.md').read_text(encoding='utf-8')
prefixes=['- **P6 actual sbox role bootstrap CURRENT','| P6 actual sbox role bootstrap |']
changes=[]
for prefix in prefixes:
    line=next(x for x in s.splitlines() if x.startswith(prefix))
    line=line[:-2]+' '+description+' |' if line.endswith(' |') else line+' '+description
    changes.append((prefix,line))
branch=helper['update'](role,old,'docs: preserve native role group-field failure and claim exact guard observation',changes,'- ROOT التشغيل المصحح وصل إلى الخزنة بحساب1010 واجتاز NNP والقدرات الصفرية. توقف عند فحص نص مجموعات المستخدم؛ القيمة الفعلية لم تُحفظ، لذلك السبب غير محسوم والنتيجة حمراء. إصلاح قراءة الحقل سيبقي اشتراط المجموعات الفارغة كما هو.',cleanup_root_summaries=True)
s=(R/'docs/HANDOFF.md').read_text(encoding='utf-8')
changes=[]
for prefix in prefixes:
    line=next(x for x in s.splitlines() if x.startswith(prefix))
    line=line.replace('firstcurrentrunNEXT, no resultyet.','actualcurrentV3nowRED52e7 atGroupfieldguard; allsource/image/cleanupheld, detailednewclaimbelow.')
    line=line[:-2]+' '+description+' Branchrecord'+branch+' |' if line.endswith(' |') else line+' '+description+' Branchrecord'+branch+'.'
    changes.append((prefix,line))
head=subprocess.check_output(['git','rev-parse','HEAD'],cwd=R,encoding='utf-8').strip()
main=helper['update'](R,head,'docs: reconcile native role startup frontier and strict group guard claim',changes,'- ROOT تشغيل الخزنة المصحح تجاوز عائق القناة، ووصل للحساب المعزول واجتاز فحص القدرات. بقي حسم فحص مجموعات المستخدم؛ النتيجة محفوظة حمراء. ربط الاستيراد وحفظ الأوامر وتجهيز فحص الراوتر مستمرة، ولا إغلاق نهائي.',cleanup_root_summaries=True)
(C/'ROOT_V3_TERMINAL_AND_GROUP_CLAIM.json').write_text(json.dumps({'branch':branch,'main':main,'claim':description},indent=2)+'\n',encoding='utf-8')
