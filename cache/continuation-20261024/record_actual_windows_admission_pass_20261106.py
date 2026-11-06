from pathlib import Path
import hashlib
import json
import runpy
import subprocess

ROOT=Path('C:/Users/NSDAA/CRYPTO')
BASE=ROOT/'.cache/p6-full-closure/sbox-role-installed-cohort-20261106'
HOST=BASE/'windows-host-artifact-capture-20261106'
result_path=HOST/'ACTUAL_WINDOWS_HOST_ADMISSION_RESULT.json'
result=json.loads(result_path.read_bytes())
assert result['state']=='ACTUAL_WINDOWS_HOST_PACKET_ADMISSION_PASS_ONLY'
assert result['head']=='adbd532870e8fbaf88617b1a6ae45f988c8f63e9'
assert result['source_and_packet_before_after_exact'] is True
assert result['same164_inputs_and_same7_artifact_bytes'] is True
assert result['ordinary19_arm_image_or_phase_accepted'] is False
text=(
    'Actual Windows host admission now PASSES on frozen sourceadbd53287. The original _role_fresh_artifacts consumed genuine registered Git, the captured B10/builder/verifier closure and real native Windows ChangeTime/birth/write/held-handle checks. '
    'Packet69aa28db binds full2380 Git ZIP34cf2c21 and normal inventorydfc408e4; native filter2379 excludes only deploy/router/bootstrap.toml. Exact164 producer inputs and all seven artifact bytes are reused with explicit new metadata proof, no purewheel/ARM4 rebuild. '
    'All source delta reviews are closed. Prior031 ctime and013 implicit ctypes._layout failures remain preserved, with the single observed stdlib name fixed. This PASS is host admission only. '
    'Ordinary current nineteen cases and the privileged installed-role ARM purpose remain unrun. Two previous eleven-case target attempts were BUSY before tests; Root has reserved the next target turn after Claude train5, before train6, without overriding the shared lock. '
    'P6 old4/new11 x86 and E2 peer5 still wait under original max6. Full IMAGE, actual import/init/pins/slot/normal service, whole phase gates and release/deployment remain open. '
    'Evidence: windows-host-artifact-capture-20261106/ACTUAL_WINDOWS_HOST_ADMISSION_RESULT.json, METADATA_QUALIFICATION_ADBD.json and INDEPENDENT_CTYPE_LITERAL_DELTA_REVIEW_ROOT.json.'
)
helper=runpy.run_path(str(ROOT/'.cache/continuation-20261024/record_terminal_20261105.py'),run_name='helper')
head=subprocess.check_output(['git','rev-parse','HEAD'],cwd=ROOT,encoding='utf-8').strip()
main=helper['update'](ROOT,head,'docs: record actual current Windows artifact admission pass',[
    ('- **P6 native ARM installed role control CURRENT','- **P6 native ARM installed role control CURRENT (Root01a187fc / P6 native coordinator / UID author frozenadbd / win-naji):** '+text),
    ('| P6 native ARM installed role control |','| P6 native ARM installed role control | Root01a187fc / P6 native coordinator / UID frozenadbd / win-naji | Actual Windows admission PASS on explicit69aa packet, source/input/artifact identity held. Source reviews closed. Ordinary19 and installed-role ARM await target turn; full IMAGE/init/phase acceptance open. |'),
],'- ROOT نجح التحقق الفعلي من حزمة الخزنة على اللابتوب بعد التصحيح، مع حفظ الملفات الأصلية. التالي الحالات الجديدة على حاوية اختبار الراوتر ثم فحص التشغيل الفعلي. النقل والتهيئة وربط التشغيل والقبول الشامل ما زالت مفتوحة.',cleanup_root_summaries=True)
(HOST/'ACTUAL_HOST_PASS_RECORD.json').write_text(json.dumps({'main':main,'result_sha256':hashlib.sha256(result_path.read_bytes()).hexdigest(),'result':result},indent=2)+'\n',encoding='utf-8')
