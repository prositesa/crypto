from pathlib import Path
import hashlib,json,subprocess

ROOT=Path('C:/Users/NSDAA/CRYPTO'); WORK=ROOT/'.claude/worktrees/wf_2d4b76c0-7a4-30'; CACHE=ROOT/'.cache/p7-claude-provider/continuation-20261029'
FROZEN='1afc31585666d576a4ca342a287f08d7b030d2cb'
def git(*args: str, cwd: Path=WORK) -> str:
    return subprocess.check_output(['git',*args],cwd=cwd,encoding='utf-8').strip()
assert not git('status','--porcelain')
result=json.loads((CACHE/'P7-FOUNDATION-1afc-result.json').read_text(encoding='utf-8'))
assert result['qualified'] and result['exit']==0 and result['head']==FROZEN and result['after']==[]
assert result['summary']['verdict']=='GREEN' and result['summary']['findings']==[]
assert set(result['summary']['counts'])=={'pytest-A','pytest-B'}
assert all(c=={'passed':40919} for c in result['summary']['counts'].values())
receipts={}
for leg in ('A','B'):
    p=CACHE/f'source-1afc31585/.cache/linux-gate/P7-FOUNDATION-1afc/run-0001/pytest-{leg}.log'
    native=json.loads(next(line.removeprefix('LINUX-GATE-RESULT ') for line in reversed(p.read_text(encoding='utf-8').splitlines()) if line.startswith('LINUX-GATE-RESULT ')))
    assert native['steps']['snapshot']['files']==1632 and native['steps']['snapshot']['skipped']==0
    assert native['steps']['pytest-'+leg]['report']=={'exit_status':0,'outcomes':{'passed':40919},'deselected':0,'failures':[],'skips':{}}
    receipts[leg]={'raw_sha256':hashlib.sha256(p.read_bytes()).hexdigest(),'report':native['steps']['pytest-'+leg]['report']}
head_before=git('rev-parse','HEAD'); base=git('rev-parse','origin/main')
delta=git('diff','--name-only',FROZEN,head_before).splitlines()
assert set(delta)<={'docs/HANDOFF.md','docs/evidence/phase-7/report.md'}
main_delta=git('diff','--name-only','f905b4f04',base).splitlines()
assert set(main_delta)<={'docs/HANDOFF.md','docs/spec/readme-answers.md'}
old_answers=subprocess.check_output(['git','show',FROZEN+':docs/spec/readme-answers.md'],cwd=WORK)
new_answers=subprocess.check_output(['git','show',base+':docs/spec/readme-answers.md'],cwd=WORK)
assert new_answers.startswith(old_answers)
assert new_answers==old_answers, 'readme inputs must hold exact frozen1af'
merged=subprocess.run(['git','merge','--no-ff','--no-commit',base],cwd=WORK,encoding='utf-8',capture_output=True)
assert merged.returncode in (0,1),(merged.stdout,merged.stderr)
conflicts=git('diff','--name-only','--diff-filter=U').splitlines()
assert set(conflicts)<={'docs/HANDOFF.md'},conflicts
if conflicts:
    handoff=subprocess.check_output(['git','show',base+':docs/HANDOFF.md'],cwd=WORK)
    (WORK/'docs/HANDOFF.md').write_bytes(handoff)
    subprocess.run(['git','add','docs/HANDOFF.md'],cwd=WORK,check=True)
now=('- **Phase 7 owner change (user, 2026-10-29): ROOT Codex 01a187fc-7bd0-75a0-b2c4-d07af93e2528 / win-naji owns Phase7; ClaudeP5, KimiP6.** '
     'PR46 bounded Claude/Gemini provider foundation: reviewed7c1629f52 + PR42aa4a0dd06 + exactPR36fixture497b + claimed selector repair1afc31585. '
     'AUTHORITATIVE FOUNDATION GATE GREEN P7-FOUNDATION-1afc on frozen1afc31585666d576a4ca342a287f08d7b030d2cb: A40919/B40919PASS,0failure/error/skip/deselection; tools0/Ruff/format1193/mypy1167/import32contracts/locks. '
     'All1632files/ZIPf30765d3/imageb04f0459 held before/after; gate6025.15s, raw9f13a06d, Arawb63ffca5/Braw0410670e. Exported headunknown independently bound by ZIP Git comment/all1632 blob IDs, no fake Git metadata. '
     'Earlier497b gate INFRA7200s retained; no claimed proof that replay was sole cause. Selector keeps all251 property nodes/stateful and seeds1/2/dev100/nested600/gate7200/default external exclusions; new selection/negative/affectedscans4PASS/raw57ad758f, actualbothseeds2PASS285.87s/raw8b113492. '
     'Integrated reviews d09832f4/10070ade CLOSED0; prior1303/history48A/B/mutation receipts source/input-qualified without replay. Initial overbroad map/order proof failures remain UNQUALIFIED and corrected before dependent runs. '
     'Current main coordination/start-confirmation docs ordinary-integrated; executable/tests/fixtures/grants/config/locks and all owner-doc test inputs remain exact frozen1af. readme-answers and every other spec/owner-doc input are already byte-exact frozen1af; initial main-doc proof used older f905 comparison and is preserved UNQUALIFIED/corrected before merge. '
     'PR46 foundation merge preflight ACTIVE; final integrated scope/gate review and exact-source verified merge still pending, not wholeP7 acceptance. NEXT finish current bounded PR46 readiness/verified ordinary merge and preserve dependent PR42/PR36 containment; then concrete P7 runtime/target acceptance. '
     'Effective brainAMENDMENT6/Linux/SI/FV/precedence hashes claim.json held. FullP7 OPEN: KimiP6 runner/attestd/helper/B10, PR31 B7/B8/B9, L12/B11 portal, real S01-S26/HB/B12/targetUID/router/container/release/formalexit still required. Existing router binary2.1.292 pin24caa9e6/250798072 read-only only; no deploy/runtime/custody acceptance. No P5/P6 or linux_gate.py edit/takeover. '
     'Latest completed end-sync returned0: up18/conflicts0; refused18442 deletions preserved, no override. Evidence .cache/p7-claude-provider/continuation-20261029/.')
row=('| Phase 7 Claude provider continuation | ROOT Codex01a187fc / win-naji; user2026-10-29 | ACTIVE; wholeP7 OPEN. PR46 bounded foundation AUTHORITATIVE GREEN on frozen1afc31585/1632files/ZIPf30765d3/imageb04f0459: A40919+B40919PASS0other, tools0/32contracts, archive/source/imageheld before+after; raw9f13a06d. Current-main metadata ordinary-integrated, no executable/config/grant/owner-doc input drift. Integrated source reviewsCLOSED0/d09832f4+10070ade and retained focused/mutation evidence qualified. First497b7200sINFRA + proof failures preserved. NEXT final bounded-scope gate/merge review, verify exact head and ordinary merge PR46, only then close PR42/PR36 if full containment proven. No wholephase/router readiness. Effective P7-only AMENDMENT6/currentLinux/SI/FV hashes held; P8 source preserved. KimiP6 runtime/helper/attestd/B10, PR31 core-cycle, portalL12/B11, S01-S26/HB/B12/targetUID/container/fullphase/release/deploy/formalexit remain OPEN; no current linux_gate.py/P5/P6 edits. |')
arabic=('- السابعة: اكتملت بوابة الأساس المصحح: نجح٤٠٬٩١٩اختبارًا فيكل ساق، بلا فشل أو خطأ أو تخطٍّ، ونجحت الأدوات والعقود والأقفال مع ثبات١٦٣٢ملفًا والمصدر والصورة طوال التشغيل. المراجعات المتكاملة بلا ملاحظات؛ حُفظت مهلة الفحص الأول وأخطاء الإثبات التاريخية. دمج تحديثات التسليم وتأكيد البدء منmain عادي دون تغيير إنتاجي؛ يُستكمل الآن تحقق شروط دمجPR46والدمج الفعلي. هذا قبول الأساس المحدود فقط؛ السابعة الكاملة والربط الحقيقي ومتطلبات٦ والعقول والواجهة والراوتر والنشر والقبول النهائي باقية مفتوحة.')
prefixes=('- **Phase 7 owner change','| Phase 7 Claude provider continuation |','- \u0627\u0644\u0633\u0627\u0628\u0639\u0629:')
p=WORK/'docs/HANDOFF.md'; before=p.read_text(encoding='utf-8'); lines=before.splitlines()
for pre,value in zip(prefixes,(now,row,arabic)):
    ids=[i for i,line in enumerate(lines) if line.startswith(pre)]; assert len(ids)==1
    lines[ids[0]]=value
assert p.read_text(encoding='utf-8')==before; p.write_text('\n'.join(lines)+'\n',encoding='utf-8')
p=WORK/'docs/evidence/phase-7/report.md'; text=p.read_text(encoding='utf-8')
start=text.index('- New authoritative combined foundation gate:')
end=text.index('\nEvidence directory',start)
text=text[:start]+'''- Corrected authoritative combined foundation gate: **GREEN**, `P7-FOUNDATION-1afc`,
  frozen `1afc31585666d576a4ca342a287f08d7b030d2cb`,1632 files, ZIP
  `f30765d384e1a7cf75be2f0f5866604f4f78cabaff1532becd891587ca2c189a`, image `b04f0459…`.
  **A40919 and B40919 passed**, zero failure,error,skip,deselection; all tools exit0,
 32 import contracts kept, locks verified. Source/ZIP/image held before and after.
  Duration6025.15s; combined raw `9f13a06d…`, Araw `b63ffca5…`, Braw `0410670e…`.
  Original7200s INFRA remains historical and is not upgraded; no sole-cause claim.
- Current-main coordination and start-confirmation docs are ordinary-integrated. Only
  HANDOFF and this report differ from frozen1afc; every executable/test/fixture/config/
  grant/lock and spec/owner-doc input, including readme-answers, stays byte-exact.
  The initial main-doc proof compared an older base and is preserved UNQUALIFIED;
  actual frozen1af equality was verified before merge. Final bounded-scope merge review and actual verified merge are pending.

''' + text[end:]
p.write_text(text,encoding='utf-8')
subprocess.run(['git','add','docs/HANDOFF.md','docs/evidence/phase-7/report.md','docs/spec/readme-answers.md'],cwd=WORK,check=True)
assert not git('diff','--name-only','--diff-filter=U')
assert set(git('diff','--cached','--name-only',FROZEN).splitlines()) <= {'docs/HANDOFF.md','docs/evidence/phase-7/report.md','docs/spec/readme-answers.md'}
subprocess.run(['git','diff','--cached','--check'],cwd=WORK,check=True)
subprocess.run(['git','commit','-m','Merge current coordination and qualify P7 foundation full gate GREEN'],cwd=WORK,check=True)
head=git('rev-parse','HEAD')
projection={'state':'QUALIFIED_METADATA_INPUT_PROJECTION_NOT_PHASE_ACCEPTANCE','frozen_head':FROZEN,'current_head':head,'main_integrated':base,'only_changed_paths':git('diff','--name-only',FROZEN,head).splitlines(),'all_other1632_paths_blobs':'exact frozen source','readme_change':'none: byte-exact frozen1af; initial older-base comparison failure preserved UNQUALIFIED before merge','readme_real_test_consumer':'unchanged source and exact input','HANDOFF_report_consumers':'no content reads by tests; existing file paths held, not new layout inputs','raw_leg_receipts':receipts,'reviews':['d09832f4','10070ade'],'gate_result':'P7-FOUNDATION-1afc-result.json','whole_phase7':'OPEN'}
(CACHE/'full-green-final-source-projection.json').write_text(json.dumps(projection,indent=2)+'\n',encoding='utf-8')
subprocess.run(['git','push','origin','HEAD'],cwd=WORK,check=True)
assert not git('status','--porcelain',cwd=ROOT)
p=ROOT/'docs/HANDOFF.md'; before=p.read_text(encoding='utf-8'); mainlines=before.splitlines()
for pre,value in zip(prefixes,(now,row,arabic)):
    ids=[i for i,line in enumerate(mainlines) if line.startswith(pre)]; assert len(ids)==1
    mainlines[ids[0]]=value
assert p.read_text(encoding='utf-8')==before; p.write_text('\n'.join(mainlines)+'\n',encoding='utf-8')
for args in [('git','diff','--check'),('git','add','docs/HANDOFF.md'),('git','commit','-m','docs(p7): record authoritative A40919 B40919 foundation gate'),('git','push','origin','main')]: subprocess.run(args,cwd=ROOT,check=True)
print(json.dumps({'foundation_gate':'GREEN','branch_head':head,'whole_phase7':'OPEN','merge_review':'PENDING'}))
