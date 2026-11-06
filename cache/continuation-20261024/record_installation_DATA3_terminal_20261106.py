from pathlib import Path
import json
import runpy
import shutil
R=Path('C:/Users/NSDAA/CRYPTO');W=R/'.claude/worktrees/p6-attestd-runkinds';C=R/'.claude/worktrees/p6-arch-review-60ab'
A=R/'.cache/continuation-20261024/linux-archives/P6-INSTALLATION-DATA-FIXTURE-20261106'
api=runpy.run_path(str(R/'.cache/continuation-20261024/record_terminal_20261105.py'))
r=json.loads((A/'P6-INSTALLATION-DATA-AFFECTED3-ARM-result.json').read_text(encoding='utf-8'))
assert r['exit']==0 and r['source_archive_identity_held_before_after'] and r['log_sha256']=='94f391bc6f2f70c97ad2ea07123004db778ec77d98f83bc78f92d678e4e48f33'
raw=C/'.cache/linux-gate/P6-INSTALLATION-DATA-AFFECTED3-ARM/run-0001';s=json.loads((raw/'summary.json').read_text(encoding='utf-8'))
assert s['router']['removed'] and s['verdict']=='GREEN' and s['steps']['pytest-B']['report']['outcomes']=={'passed':3}
dest=A/'router-receipts';dest.mkdir(exist_ok=True)
for f in raw.iterdir():
    if f.is_file():
        out=dest/f.name
        if out.exists():assert out.read_bytes()==f.read_bytes()
        else:shutil.copyfile(f,out)
lines=(R/'docs/HANDOFF.md').read_text(encoding='utf-8').splitlines();prefix='- **P6 installation empty DATA withdrawal fixture CURRENT'
state=next(x for x in lines if x.startswith(prefix)).split(':** ',1)[1]
state=state.replace('FIRSTsamefunction3affectedcases remedyARM next (failed2+sharedpresentnegative/newwithdrawasserts), no570replay.',
 'FIRSTsamefunction3affectedcases remedyARM ACTUAL3PASS/0other/log94f391bc6f2f70c97ad2ea07123004db778ec77d98f83bc78f92d678e4e48f33 onactuala39f10a0f/realGit2309ZIP112fc39d source+archivebeforeAFTERheld/nativeaarch64Py3.14.8/strictGREEN/complete/removedtrue. Failed2+sharedpresentnegative/newwithdrawasserts closedboundedfixturefault; no570replay/no freshold4GREENclaim. Ownedprobe1 stillseparateRoot7cachefix/nativepending.')
assert 'ACTUAL3PASS' in state
repls=[(prefix,prefix+' (Root01a187fc / p6_parent_failure_cleanup / win-naji):** '+state),
 ('| P6 installation empty DATA withdrawal fixture |','| P6 installation empty DATA withdrawal fixture | Root01a187fc / p6_parent_failure_cleanup / win-naji | '+state+' |')]
summary='- ROOT إصلاحfixture التثبيت اجتازالحالاتالثلاثالمتأثرةعلىالراوتر ببصمةمصدره، معبقاءحمايةRoot والإنتاجكماهما. أُغلقهذاالعطلالمحدد؛ فحصالهويةالمنفصلوحزمةSSH ومهامSI9 والبواباتالكاملةمازالتتُستكمل.'
branch=api['update'](W,api['checked'](W,'git','rev-parse','HEAD'),'docs: close installation DATA fixture fault with native three-case result',repls,summary,cleanup_root_summaries=True)
main=api['update'](R,api['checked'](R,'git','rev-parse','HEAD'),'docs: record native installation fixture closure without phase upgrade',repls,summary,cleanup_root_summaries=True)
(A/'ROOT_NATIVE3_TERMINAL_RECORD.json').write_text(json.dumps({'branch':branch,'main':main,'source':r['head'],'bounded_fixture_closed':True,'phase_closed':False},indent=2)+'\n',encoding='utf-8')
print(json.dumps({'branch':branch,'main':main}),flush=True)
