from pathlib import Path
import json
import subprocess

ROOT=Path('C:/Users/NSDAA/CRYPTO'); WORK=ROOT/'.claude/worktrees/wf_2d4b76c0-7a4-30'; CACHE=ROOT/'.cache/p7-claude-provider/continuation-20261029'
seeds=json.loads((CACHE/'P7-SEEDS-1afc-result.json').read_text(encoding='utf-8'))
gate=json.loads((CACHE/'P7-FOUNDATION-1afc-result.json').read_text(encoding='utf-8'))
projection=json.loads((CACHE/'seed-replay-dependency-projection.json').read_text(encoding='utf-8'))
assert seeds['qualified'] and seeds['expected_passed']==2 and seeds['after']==[]
assert gate['state']=='RUNNING' and gate['head']==seeds['head']
assert projection['state']=='QUALIFIED_INPUT_PROJECTION_NOT_NATIVE_GATE'
prefixes=('- **Phase 7 owner change','| Phase 7 Claude provider continuation |','- \u0627\u0644\u0633\u0627\u0628\u0639\u0629:')
status=('Current one-file correction SOURCE_REVIEW_CLOSED0 on1afc31585/10070ade; every old test AST/helper limits held. '
        'Native x86 B selection/failing-negative/affectedCLK+ENC4PASS0other/42.45s/raw57ad758f. Both actual fixed-seed cases now QUALIFIED2PASS0other/285.87s/raw8b113492; every real property/stateful under seeds1/2/dev100, no limits/exclusion change. '
        'All1632files/ZIPf30765d3/imageb04f0459 held before/after. Dependency projection3ad2d61d qualifies retained architecture inputs; initial AST traversal-order proof assertion is preserved UNQUALIFIED and corrected with actual counters before any new gate. '
        'New authoritative full gate P7-FOUNDATION-1afc RUNNING now on frozen1afc31585666d576a4ca342a287f08d7b030d2cb/1632files/ZIPf30765d3, unchanged7200s limit, after the concrete replay correction. Prior497b fullgate remains INFRA; no new fullgate result or merge readiness. '
        'NEXT consume tools+A+B actual results and qualify current metadata-only deltas before any readiness/merge; do not replay focused GREEN. FullP7 runtime/P6/core/portal/targetUID/router/B12/release/formalacceptance remain OPEN.')
path=WORK/'docs/HANDOFF.md'; before=path.read_text(encoding='utf-8'); lines=before.splitlines()
for i,line in enumerate(lines):
    if line.startswith(prefixes[0]):
        begin=line.index('Current one-file correction SOURCE_REVIEW_CLOSED0')
        lines[i]=line[:begin]+status
    elif line.startswith(prefixes[1]):
        begin=line.index('Current one-file correction SOURCE_REVIEW_CLOSED0')
        lines[i]=line[:begin]+status+' |'
    elif line.startswith(prefixes[2]):
        lines[i]=('- السابعة: المصدر المراجع وتوثيقPR42 وإصلاح شاهدPR36 محفوظة بدمجات عادية. المراجعات المتكاملة بلا ملاحظات؛١٣٠٣فحصًا معماريًا سابقًا محفوظة بأدلة مدخلات مؤهلة. البوابة الأولى497b انتهت غير مكتملة بمهلة٧٢٠٠ثانية لكل ساق، وسجلاتها محفوظة. صُحح اختيار الإعادة ليقتصر على اختبارات الخصائص الفعلية بدل إعادة٩٤٣تعريف اختبار عادي مع كل بذرة؛ البذرتان وعدد الأمثلة والمهل والاستبعادات باقية. نجحت٤فحوص فعلية للاختيار والفشل والمسح، ثم نجحت إعادة جميع الخصائص بالبذرتين خلال٢٨٦ثانية على١٦٣٢ملفًا ثابتًا. بدأت بوابة شاملة جديدة P7-FOUNDATION-1afc على المصدر المصحح، بلا تغيير مهلة أو تخطّي فحص. لا نتيجة كاملة لها بعد؛ الدمج والسابعة الكاملة والنشر مفتوحة مع تبعيات٦ والعقول والواجهة والراوتر.')
assert path.read_text(encoding='utf-8')==before; path.write_text('\n'.join(lines)+'\n',encoding='utf-8')
path=WORK/'docs/evidence/phase-7/report.md'; before=path.read_text(encoding='utf-8')
old='''  the file-count increase from the earlier497b archive. Actual full property replay under both
  original seeds is **RUNNING**, `P7-SEEDS-1afc`, on the same frozen source. The original whole
  gate remains INFRA and no whole-gate/phase/merge acceptance is asserted.'''
assert old in before
path.write_text(before.replace(old,'''  the file-count increase from the earlier497b archive. Both actual fixed-seed cases are
  **QUALIFIED: 2 passed**, no other outcomes, 285.87s, `P7-SEEDS-1afc`, raw `8b113492…`;
  every property/stateful remains under both seeds and dev100, with identity held before/after.
  Corrected dependency projection `3ad2d61d…` qualifies retained architecture inputs;
  an initial traversal-order proof assertion is preserved UNQUALIFIED and was corrected to
  actual call counters before any new gate.
- New authoritative combined foundation gate: **RUNNING**, `P7-FOUNDATION-1afc`, on frozen
  `1afc31585666d576a4ca342a287f08d7b030d2cb`,1632 files, ZIP `f30765d384e1a7cf75be2f0f5866604f4f78cabaff1532becd891587ca2c189a`,
  image `b04f0459…`, original7200s budget. It follows a concrete reviewed replay correction
  and qualified focused checks. Consume actual tools/A/B results before any merge decision;
  the earlier497b run stays INFRA and whole Phase7 acceptance stays OPEN.'''),encoding='utf-8')
for args in [('git','diff','--check'),('git','add','docs/HANDOFF.md','docs/evidence/phase-7/report.md'),('git','commit','-m','docs(p7): qualify both fixed seeds and start corrected full gate'),('git','push','origin','HEAD')]: subprocess.run(args,cwd=WORK,check=True)
head=subprocess.check_output(['git','rev-parse','HEAD'],cwd=WORK,encoding='utf-8').strip()
assert not subprocess.check_output(['git','status','--porcelain'],cwd=ROOT,encoding='utf-8').strip()
path=ROOT/'docs/HANDOFF.md'; before=path.read_text(encoding='utf-8'); canonical=before.splitlines()
for pre in prefixes:
    ids=[i for i,line in enumerate(canonical) if line.startswith(pre)]; vals=[line for line in lines if line.startswith(pre)]; assert len(ids)==len(vals)==1
    canonical[ids[0]]=vals[0]+(' CurrentPR46 checkpoint '+head+'.' if pre.startswith('- **') else '')
assert path.read_text(encoding='utf-8')==before; path.write_text('\n'.join(canonical)+'\n',encoding='utf-8')
for args in [('git','diff','--check'),('git','add','docs/HANDOFF.md'),('git','commit','-m','docs(p7): publish qualified seed replay and current full gate'),('git','push','origin','main')]: subprocess.run(args,cwd=ROOT,check=True)
mem=Path('C:/Users/NSDAA/.claude/projects/C--Users-NSDAA-CRYPTO/memory/project_pr-workflow.md'); before=mem.read_text(encoding='utf-8')
old=next(line for line in before.splitlines() if line.startswith('Focused native architecture/doc-input B oncf392'))
new=('Focused architecture/doc1303PASScf392/raw40821191 retained under actual input projections; PR36 exact fixture integrated497b, affected2scansPASS. First fullgateP7-FOUNDATION-497b INFRA both7200s/CLI3, no qualified A/B report; original logs/identityheld. Direct prerequisite claim147405a36 -> one-file selector fix1afc31585; pinned Hypothesis includes allproperties/stateful and excludesordinary/probes/soak; seeds1/2/dev100/600/7200 unchanged. Independent review10070adeCLOSED0, native4PASSraw57ad758f then actualbothseed2PASS285.87s/raw8b113492, all1632/ZIPf30765d3/imageheld. Projection3ad2d61d qualified; initial AST-order assertion preservedUNQUALIFIED. New fullgateP7-FOUNDATION-1afc RUNNING on frozen1afc, not yet acceptance; checkpoint'+head+'. NEXT consume actual fullgate results, qualify metadata-only delta, no replayGREEN/no merge before authoritative acceptance. FullP7 runtime/P6/core/portal/router/B12/release/formalexit remainOPEN.')
assert mem.read_text(encoding='utf-8')==before; mem.write_text(before.replace(old,new),encoding='utf-8')
body=CACHE/'pr46-body.md'; text=body.read_text(encoding='utf-8')
text+='\nThe nested fixed-seed harness now selects actual Hypothesis properties while preserving probes/soak exclusions, both seeds, dev100 and original timeouts. Independent source review CLOSED0; four focused Linux checks passed, then both actual seeded property cases passed in285.87s (all1632 files/ZIP/image held). New full authoritative gate `P7-FOUNDATION-1afc` is RUNNING on frozen `1afc31585666d576a4ca342a287f08d7b030d2cb` / ZIP `f30765d384e1a7cf75be2f0f5866604f4f78cabaff1532becd891587ca2c189a`; original497b timeout remains INFRA. No merge readiness or full Phase7 acceptance.\n'
body.write_text(text,encoding='utf-8')
subprocess.run(['C:/Program Files/GitHub CLI/gh.exe','pr','edit','46','--repo','prositesa/crypto','--body-file',str(body)],cwd=ROOT,check=True)
print(json.dumps({'checkpoint':head,'actual_seed_cases_passed':2,'new_full_gate':'P7-FOUNDATION-1afc RUNNING','original_full_gate':'INFRA retained'}))
