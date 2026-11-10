from pathlib import Path
import hashlib
import json
import os
import subprocess

R = Path('C:/Users/NSDAA/CRYPTO')
N = R / '.cache/p6-full-closure/claude-si9-operating-inventory-20261109/route-b/current-coherent-6a24/postserve-repair/r2/image-build'
raw_record = (N / 'IMAGE_BUILD_RECORD.json').read_bytes()
assert hashlib.sha256(raw_record).hexdigest() == 'e78fb4cacf235403b55eb6645b020740431cc687e5e744bae7bcbaf58b05d22c'
record = json.loads(raw_record)
outer = json.loads((N / 'ROOT_BUILD_OUTER_RESULT.json').read_bytes())
assert outer['exit'] == 0 and outer['all2512_RAW_before_after_exact']
assert record['result'] == 'BUILT (static only; no acceptance)' and record['w_unchanged']
assert record['steps']['7_export']['sha256'] == '9d92eeda2cc27e9b8a71f4134b575132e5557640fb9b5f7058418ee1ba6ccd9c'
assert record['steps']['7_export']['bytes'] == 168741376
assert record['steps']['6_build']['layers'][4] == 'sha256:606321e1d77036d0a37a0405d7318a24e75403e6d2b93bb05fc756e977ad9c63'
hf = R / 'docs/HANDOFF.md'
raw = hf.read_bytes()
text = raw.decode('utf-8').replace('\r\n', '\n')
old = 'buildouterfullRAWafter stillRUNNING; no staticcensus/release/transportcredityet.'
assert text.count(old) == 1
text = text.replace(old, 'buildouterTERMINAL0/all2512RAWbeforeafterexact/builderrecorde78fb4ca/sourcec4. RootNOWcorrectedS1DATA-onlycensus successor onACTUALnewrecord/tar/context/readers/source, allfunctions/classesASTexactexceptoutputtag+wholetextinverse, noimagecodeimport/emulation/transport; originalS1readers+hostilereturncodeguardretained. NoS1/nativeRootroles/releasecredituntilactualresults.', 1)
lines = text.splitlines(keepends=True)
hits = [i for i, line in enumerate(lines) if line.startswith('| P6 SI9 authenticated initialization and recovery |')]
assert len(hits) == 1
lines[hits[0]] = '| P6 SI9 authenticated initialization and recovery | Root01a187fc / win-naji | Currentc4 BUILD0/all2512RAWheld/e78fb4ca; actualnewtar9d92eeda/168741376bytes/reviewed606layerheld. Boundedlocal6/native6PASS+CLEAN/removedheld. CorrectedS1staticcensus released currentDATA-onlysuccessor; finiteR8/table/KIT/nativeRootroles/lifecycle/finalwholetrain/review/merge/release/full6OPEN. No transport. |\n'
hits = [i for i, line in enumerate(lines) if line.startswith('- نجحت اختبارات تصحيح المرحلة٦ الستة على Linux التطوير وعلى معمارية الراوتر')]
assert len(hits) == 1
lines[hits[0]] = '- نجحت اختبارات تصحيح المرحلة٦ الستة على Linux التطوير وعلى معمارية الراوتر، واكتمل بناء حزمة الحاوية الحالية مع تطابق المصدر. يبدأ التحقق الساكن من الحزمة؛ الربط الفعلي والتشغيل والنشر والقبول ما زالت باقية، ولم تُنقل الحزمة إلى الراوتر.\n'
assert hf.read_bytes() == raw
hf.write_text(''.join(lines), encoding='utf-8', newline='\n')
for args in [['diff', '--check'], ['add', '--', 'docs/HANDOFF.md'], ['commit', '-m', 'Record current arm64 container build and qualify its static census'], ['push', 'origin', 'main']]:
    subprocess.run(['git', '-c', 'core.fsmonitor=false', *args], cwd=R, env=dict(os.environ, GIT_OPTIONAL_LOCKS='0'), check=True)
print('CURRENT_C4_BUILD_RECORDED_S1_STATIC_CENSUS_RELEASED')
