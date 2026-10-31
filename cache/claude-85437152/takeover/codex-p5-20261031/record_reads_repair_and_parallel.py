from pathlib import Path
import hashlib
import json
import subprocess

ROOT=Path('C:/Users/NSDAA/CRYPTO'); P5=ROOT/'.claude/worktrees/project-status-remaining-dd262f'; P6=ROOT/'.claude/worktrees/wf_9d669769-6a3-9'; HERE=Path(__file__).resolve().parent
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def git(work,*args):return subprocess.check_output(['git',*args],cwd=work,encoding='utf-8').strip()
def change(work,func):
    p=work/'docs/HANDOFF.md'; before=p.read_bytes(); lines=before.decode('utf-8').splitlines(); func(lines); assert p.read_bytes()==before; p.write_text('\n'.join(lines)+'\n',encoding='utf-8',newline='\n')
def commit(work,message,branch):
    for args in [['git','add','docs/HANDOFF.md'],['git','commit','-m',message],['git','push','origin',branch]]:subprocess.run(args,cwd=work,check=True)
path=ROOT/'.cache/p5-reads-fix1/P5-READS-FAILED-ORDER-ONLY-result.json'; r=json.loads(path.read_text(encoding='utf-8'))
report=r['summary']['steps']['pytest-B']['report']; assert r['qualified'] and report['outcomes']=={'passed':1} and not report['deselected'] and not report['skips'] and r['before']==r['after']==[] and r['image_before']==r['image_after']
receipt=dict(format='p5.e17-reads-failed-order-result.v1',source=r['head'],files=r['file_count'],ZIP=r['archive_sha256'],result_sha256=sha(path),raw_sha256=r['log_sha256'],passed=1,only_previously_failed_order=True,product_reads2_unchanged=True,source_ZIP_image_outcomes_held=True,prior='37 passes and one failure remain original dac0 source; this new one passes d114 after only fixture revision+1 repair. No invented fresh38 or whole-gate verdict.',composition='SOURCE adopted4188; first22+actually affected old/architecture and integrated review pending.',phase_closed=False)
(HERE/'e17-reads-20261031/native-repair-v1/RESULT.json').write_text(json.dumps(receipt,indent=2)+'\n',encoding='utf-8')
def p5change(lines):
    for i,line in enumerate(lines):
        if line.startswith('- الخامسة عند '):lines[i]='- الخامسة والسادسة عند كوديكس01a187fc بقرارك الأخير بعد توقف كلاودي، والعمل عليهما بالتوازي. الخامسة: اعتماد تدقيق الإدارة قيد الفحص الشامل، وقراءات الإدارة وربطها بالخدمة قيد التحقق والمراجعة. بقية E17 وE18 وSI8 وSI9 وE19 والتقوية والتحقق والنشر وفحوصك مطلوبة؛ لا إغلاق كامل بعد.'
        if line.startswith('- **Phase5 CURRENT FULL CLOSURE') or line.startswith('| P5 E17 Store-backed admin reads |'):
            lines[i]=line.replace('previously failed [orders] native NEXT.', 'previously failed [orders] native now PASS1 on d114/2027/ZIPe200431d/rawead6d2c3 with all source/ZIP/image held; original37 retained, not fresh38.').replace('NEXT failed [orders] only, then actual', 'Failed [orders] ONLY now PASS1 d114/2027/ZIPe200431d/rawead6d2c3; original37 retained/not fresh38. NEXT actual')
        if line.startswith('- 2026-10-30 (ROOT '):lines[i]=line.replace('failed case NEXT.', 'failed case actualPASS1 d114/2027/ZIPe200431d, original37 retained/no fresh38 verdict.')
change(P5,p5change);commit(P5,'docs(p5): qualify only the repaired failed order control','codex/p5-e17-admin-reads')
p5lines=(P5/'docs/HANDOFF.md').read_text(encoding='utf-8').splitlines()
copied_prefixes=('- **Phase5 CURRENT FULL CLOSURE','| Phase 5 full closure |','| P5 E17 audit ports and service composition |','| P5 E17 Store-backed admin reads |','| P5 E17 actual read-service composition |','- الخامسة عند ','- الخامسة والسادسة عند ')
source={prefix:next((l for l in p5lines if l.startswith(prefix)),None) for prefix in copied_prefixes}
def p6change(lines):
    for i,line in enumerate(lines):
        for prefix in copied_prefixes:
            if line.startswith(prefix) and source[prefix]: lines[i]=source[prefix]
        if line.startswith('- الخامسة عند '):lines[i]=source['- الخامسة والسادسة عند ']
        if line.startswith('- **P6 integrated startup CURRENT CLAIM'):
            lines[i]=line.replace('ParentP5 auditPR76/source445d actual1502PASS/fullGateRUNNING; newP5StoreReads3filesREADY9e292e36/cacheonly, no samefileconcurrentwriter.', 'Parent P5 auditPR76/source445d actual1502x86/116router PASS/fullGateRUNNING(~60% A/B actual progress); new Reads adopted, first37PASS1FAIL plus only failed order repair now PASS1/raw ead6d2c3; composition5 adopted4188, first22+affected/review next. Disjoint code leases.')
            lines[i]+=' P0 four-new-file source sublease now /root/p6_helper_runtime under ROOT, substantive native map/receipt/OCI validation hardening plus statics ONLY; parent owns native/image/RSC. Root witness author accidentally wrote ONLY its new untracked native module directly before explicit adoption; bytes c492bbb3 retained and identical cache copy, no existing source changed. All further witness writes cache-only; parent explicit adoption/qualification pending.'
        if line.startswith('| P6 P0 '):lines[i]=line.replace('ROOT01a187fc / win-naji', 'ROOT01a187fc / win-naji; four-file author /root/p6_helper_runtime').replace('Parent-only', 'Parent-owned/subleased')
        if line.startswith('- 2026-10-30 (ROOT '):lines[i]='- 2026-10-30 (ROOT current2026-10-31): User transfers stopped Claude5 to ROOT; independent5/6 parallel. Audit actual1502x86+116router PASS, whole x86 gate running at actual60% A/B. Reads first37PASS1FAIL retained plus only failed order now PASS1 d114/2027/ZIPe200431d/raw ead6d2c3. Read-service composition5 adopted4188; first22+affected/integrated review pending. P6 Runtime02cd source review CLOSED0 and changed/failed24 actualPASS; Root causal witness/resource variant WIP. P0 isolated kit four-file author hardening; actual hardware not measured. Full5/6 OPEN, saved7/8 wait; required gates/review/mutations/merges/release/deploy/user acceptance not waived.'
change(P6,p6change);commit(P6,'docs(p5,p6): record failed-case recovery and disjoint active integration','claude/p6-attestd-runkinds')
print(json.dumps(dict(P5=git(P5,'rev-parse','HEAD'),P6=git(P6,'rev-parse','HEAD'),result_sha256=sha(path))),flush=True)
