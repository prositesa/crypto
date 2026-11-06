from pathlib import Path
import runpy
R=Path('C:/Users/NSDAA/CRYPTO');api=runpy.run_path(str(R/'.cache/continuation-20261024/record_terminal_20261105.py'))
lines=(R/'docs/HANDOFF.md').read_text(encoding='utf-8').splitlines()
state=('CLAIMED_BEFORE_CODE Root01a187fc / p6_parent_failure_cleanup / win-naji; SAMEPR48actual163bab/sourcekernel125 alreadycoupledpins. Readonlypreflight0294035d confirmsoriginalDATAfixture test_empty_operation_requires_independent_absence_and_same_generation omittednewclosedwithdrawalport: accept→verifyabsence→_withdraw_account_operation_policy require_root BEFOREfinalcommon, explainingtwooriginalbasefailures. '
 'ExactsourceleaseONE WHOLEtests/unit/deploy/test_brain_installation_owner.py (actual660459 base), no production/Rootguard/uid/nativedirectory/authority changes. Cacheproposalfirst: exact-signatureclosedwithdrawalstub withseparateimmutabletuple(events) evidence, preserveALLoldAssertAST andoldcommon/absence/commonordering; presentcase mustproveNOwithdrawal. Newfailurecontrolonlyifmeaningfulandwithoutchangingoldoracles. '
 'FIRSTfrozenactualold3cases baseline+samecurrentselectorremedy later; old570P4Fraw headunknown notnewcausal/sourceacceptance. Expectedfailed2+sharedpresentcontrol, no570replay. DATAportONLY/notnativeRootFS approval; genuineRootpublication/directory/absence/lockcontrols separatelyretained. '
 'AuthoralsoownsPR95fullgate40407 frozenfc356: NO editsactualPR95source/HANDOFFuntilterminal, onlyRootfixturecacheproposaldisjointfromRootE11sevenleasedfiles. CurrentgateToolsGREEN/A+Bpending; neverfullGREENbeforeverdict. Rootactualadoption/IR/meaningfulnative+finalgates/phaseOPEN.')
pfx='- **P6 Root SSH management continuity residual CURRENT';line=next(x for x in lines if x.startswith(pfx))
now='- **P6 installation empty DATA withdrawal fixture CURRENT (Root01a187fc / p6_parent_failure_cleanup / win-naji):** '+state
rowp='| P6 Root SSH management continuity residual |';row=next(x for x in lines if x.startswith(rowp))
newrow='| P6 installation empty DATA withdrawal fixture | Root01a187fc / p6_parent_failure_cleanup / win-naji | '+state+' |'
assert not any(x.startswith('- **P6 installation empty DATA withdrawal fixture CURRENT') for x in lines)
api['update'](R,api['checked'](R,'git','rev-parse','HEAD'),'docs: claim omitted closed withdrawal port in installation fixture',[(pfx,now+'\n'+line),(rowp,newrow+'\n'+row)],
 '- ROOT ثبتسببفشلحالتينقديمتين فياختبارالتثبيت: fixtureبياناتأغفلمنفذالسحبالجديد فدخلحمايةRootالحقيقية. أُسندإصلاحملفالاختباروحده مع حفظتأكيداته؛ حمايةRootومصدرالإنتاجيبقيانكماهما. بوابةPR95 الكاملةاجتازتالأدواتوساقاالاختبارمازالتاجاريتين.',cleanup_root_summaries=True)
