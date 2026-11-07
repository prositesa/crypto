from pathlib import Path
import hashlib
import importlib.util
import subprocess

ROOT=Path('C:/Users/NSDAA/CRYPTO');Q=Path(__file__).resolve().parent
review=Q/'ROOT_INTEGRATED_FOUR_FILE_SOURCE_REVIEW.json'
assert hashlib.sha256(review.read_bytes()).hexdigest()=='1aee4c2e51b9bfa81b712338dd446261e66728429717a30c7286fee4a72fd93b'
spec=importlib.util.spec_from_file_location('record',ROOT/'.cache/continuation-20261024/record_terminal_20261105.py');module=importlib.util.module_from_spec(spec);spec.loader.exec_module(module)
status=('The new closed installed-metadata component is source-reviewed on a1a57aac8; current source branch is codex/p6-installed-registry-control. Four-file Ruff/format/mypy pass. Actual original Linux ordinary20 passed on full2412/ZIPab850798, rawd756c37115070f5f7f42c43aaf83eccd68e2938e295ecfc4f2b6e1fd7ba3b859, with source/index/all physical files/archive/image/caller guards held and owned container absent. All original129+37 named test nodes and old maintenance18 remain unchanged. Root integrated four-file review CLOSED0 (1aee4c2e); the seven installed registry producer files remain exact08b5 and reviewedbc107e28, with their actual32+25 passes retained. E11 now records this review and binds a fresh exact current Git/ZIP/168-input/eight-payload packet plus fixed canonical-cache caller. Installed target invocation is not yet released. Its scope is Root publisher custody and actual installed parser execution; no independently measured child UID receipt, key/slot/init/final image or phase acceptance. Original maintenance56/18 is separately GREEN and retired. The three earlier failed namespaces remain unconfirmed and untouched. Evidence .cache/p6-full-closure/native-installed-metadata-20261107. Next: Root concrete caller/cohort review, one new official installed-metadata invocation, strict physical cleanup and current integration gates.')
head=subprocess.check_output(['git','rev-parse','HEAD'],cwd=ROOT,text=True).strip()
module.update(ROOT,head,'docs: close installed metadata source review and preserve actual ordinary control pass',[
 ('- **P6 native ARM installed role control CURRENT','- **P6 native ARM installed role control CURRENT (E11 author / Root integrated reviewer / win-naji; PR140):** '+status),
 ('| P6 native ARM installed role control |','| P6 native ARM installed role control | E11 author / Root integrated reviewer / win-naji; PR140 | '+status+' |')],
 '- ROOT تخطيط الأوامر اجتاز65 اختبارًا ومراجعته مغلقة. أداة إثبات الصلاحيات اجتازت20 حالة ومراجعتها مغلقة؛ تجهيز النسخة والأدلة للتشغيل الرسمي على الراوتر جارٍ، ولا قبول كامل للمراحل بعد.',cleanup_root_summaries=True)
