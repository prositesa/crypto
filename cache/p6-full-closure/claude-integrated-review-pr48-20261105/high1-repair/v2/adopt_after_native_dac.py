from pathlib import Path
import hashlib
import json
import subprocess

ROOT=Path('C:/Users/NSDAA/CRYPTO');WORK=ROOT/'.claude/worktrees/p6-attestd-runkinds'
HERE=Path(__file__).resolve().parent;BASE=HERE.parent/'native-root-old-4dd-fixture-v2'
LABEL='P6-HIGH1-ROOT-X86-OLD-FIXTURE-V2';NAME='tests/unit/deploy/test_brain_runner_release_access.py'
def sha(data):return hashlib.sha256(data).hexdigest()
def git(*args):return subprocess.check_output(['git',*args],cwd=WORK,encoding='utf-8').strip()
assert git('rev-parse','HEAD')=='7db54bac4'+git('rev-parse','HEAD')[9:]
assert not git('status','--porcelain')
receipt=json.loads((BASE/LABEL/'result.json').read_text(encoding='utf-8'))
assert receipt['exit']==1 and not receipt['timed_out'] and not receipt['before'] and not receipt['after']
assert receipt['image_before']==receipt['image_after']
assert receipt['native']['machine']=='x86_64' and receipt['native']['python']=='3.14.8'
assert receipt['native']['steps']['snapshot']['files']==2265
assert receipt['log_sha256']=='f6f1e50b72dc49f251faba08e3bc5b346b1f3189327fc69dfe831f465f54c7c2'
raw=(BASE/LABEL/'raw.log').read_bytes();assert sha(raw)==receipt['log_sha256']
assert b'AssertionError: (126,' in raw and b'prlimit: failed to execute' in raw and b'Permission denied' in raw
assert b'BundleError' not in raw
assert sha((HERE/'INDEPENDENT_FIXTURE_REVIEW_P6.json').read_bytes())=='c5be378eb7e5d0b897c7f6601dfc59e88108776c7b56dc51db731e87c46f51fd'
old=(WORK/NAME).read_bytes();new=(HERE/'files'/NAME).read_bytes()
assert sha(old)=='044b210cacef89e99aeccc83b732dcd17fb3a974b91f244a0335e66851dd2be1'
assert sha(new)=='275c16ed286d1e38aeb69ce6931c40405bc47c6f3b69b892037a509ff61dc7cc'
assert sha((WORK/'deploy/router/supervisor_image.py').read_bytes())=='7d666a3089810918673186e5d22ca62bb10b904ce550d98ca4bfdff421c075da'
assert sha((WORK/'deploy/router/trader_release.py').read_bytes())=='409135c9bb46cbd0ace59029c08ab9446d654bdd73e76dd744b27a37f0bc1e26'
proof={'status':'ACTUAL_OLD_NATIVE_X86_ROOT_DAC_BASELINE_CONFIRMED','actual_old_head':'4dd235ac00421d0c41de40e06ccf7fef91d2163c',
 'fixture_only_overlay_sha256':'8e5a952a2fb9982e55057ee84dace931312606993ef30610eec1c66eac481732',
 'pure_git':False,'old_other2264_bytes_held':True,'native_machine':'x86_64','native_root':True,
 'observed':'actual runner identity command failed126/prlimit Permission denied before import; genuine original version/child DAC defect',
 'log_sha256':receipt['log_sha256'],'retained':receipt['retained'],'source_image_identities_held':True,
 'preserved_first_failure':'b724 BundleError BEFORE_DAC remains unqualified and is not this witness',
 'remedy':'Same WHOLE330 fixture adopted only after actual native DAC witness; reviewed H1 production bytes unchanged; six Root controls FIRST next',
 'limits':'Native x86 Root DAC supplement only; no ARM Root/full receiver/actual factory/image/P0 topology/phase acceptance'}
(HERE/'ROOT_ACTUAL_DAC_BASELINE.json').write_text(json.dumps(proof,indent=2)+'\n',encoding='utf-8')
doc=WORK/'docs/HANDOFF.md';lines=doc.read_text(encoding='utf-8').splitlines()
i=next(i for i,l in enumerate(lines) if l.startswith('- **P6 integrated HIGH1/HIGH2/HIGH3 CURRENT'))
lines[i]+=(' H1 Root baseline is now ACTUALnative old4dd+solefixedfixtureV2/2265ZIP8e5a: runnercommand126 prlimit Permission denied f6f1e50b, allsource/imageidentities held/retained76ff2e51. '
 'Earlier b724 BundleError remains BEFORE_DAC/unqualified. AFTERgenuineDACwitness adopt ONLY WHOLE330 fixture275c/ready4cdc/reviewc5be; productionH1 7d666/409135 and all other fixtureAST/assertions unchanged. '
 'FIRST same6 Root x86 controls on remedy NEXT; no ARMRoot/fullreceiver/factory/image/phase acceptance.')
i=next(i for i,l in enumerate(lines) if l.startswith('| P6 HIGH1 runner release access |'))
lines[i]='| P6 HIGH1 runner release access | Root01a187fc / win-naji | Actual old4dd+solefixtureV2 nativeRoot x86 runner126 Permission denied f6f1e50b/source+imageheld/2265ZIP8e5a; genuine DAC witness after earlier BEFORE_DAC b724 retained. Adopt only WHOLE330 fixture275c/IRc5be, production7d666/409135 unchanged. First remedy same6 Root controls NEXT; ARMRoot/fullreceiver/image/factory/phaseOPEN. |'
i=lines.index('## ملخص للمستخدم (Arabic summary for the user)')
lines[i+2:i+2]=['- ROOT ثبت عطل صلاحيات العامل فعليًا على Linux بالنسخة القديمة: خروج126 ورفض تنفيذ. اعتُمد تصحيح إعداد الفحص وحده بعد هذا الشاهد؛ تجربة الإصلاح بنفس ضوابط Root الستة هي التالية، دون قبول مرحلي.','']
assert (WORK/NAME).read_bytes()==old
(WORK/NAME).write_bytes(new);doc.write_bytes(('\n'.join(lines)+'\n').encode('utf-8'))
assert set(git('diff','--name-only').splitlines())=={NAME,'docs/HANDOFF.md'}
subprocess.run(['git','diff','--check'],cwd=WORK,check=True)
subprocess.run(['git','add',NAME,'docs/HANDOFF.md'],cwd=WORK,check=True)
subprocess.run(['git','commit','-m','test: bind Root DAC fixture to actual project source after native denial'],cwd=WORK,check=True)
subprocess.run(['git','push','origin','claude/p6-attestd-runkinds'],cwd=WORK,check=True)
head=git('rev-parse','HEAD');assert git('ls-remote','origin','refs/heads/claude/p6-attestd-runkinds').split()[0]==head
print(json.dumps({'head':head,'fixture_sha256':sha(new),'production_delta':None,'next':'Root remedy six controls'}),flush=True)
