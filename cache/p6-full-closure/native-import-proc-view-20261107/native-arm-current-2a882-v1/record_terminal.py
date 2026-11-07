from pathlib import Path
import hashlib
import importlib.util
import json
import subprocess

ROOT=Path('C:/Users/NSDAA/CRYPTO'); Q=Path(__file__).resolve().parent
r=json.loads((Q/'RESULT.json').read_text(encoding='utf-8'))
assert r['status']=='QUALIFIED_NATIVE_PUBLIC_METADATA_COMPONENT_ONLY' and r['exit']==0 and r['findings']==[]
assert r['source_before']==r['source_after'] and r['projection_before']==r['projection_after']
assert hashlib.sha256((Q/'native.log').read_bytes()).hexdigest()==r['raw_log_sha256']=='1ea8f5be8d3a631103d013d5e002c0c901c31ca9ca3e6937c88d971c113352e8'
s=r['summary']; assert s['verdict']=='GREEN' and s['complete'] is True and s['router']['removed'] is True
assert s['steps']['pytest-B']['report']['outcomes']=={'passed':27}
status=(
 'Actual official ARM ordinary legB now has strict27 PASS with no skip/deselection/failure on exact current2a882ebfe, raw1ea8f5be8d3a631103d013d5e002c0c901c31ca9ca3e6937c88d971c113352e8. '
 'Native aarch64/Python3.14.8, full2416 Git/ZIP66b33378, source/index/all physical/frozen files and fixed caller9cae333d held before and after. '
 'Original snapshot projection is2415 with exactly bootstrap.toml secret-name refusal; native snapshot/tree checks report2415/zero skipped, all install/test steps0, complete GREEN and own run removed. '
 'Summary.head is unknown because no .git is sent; qualification is explicitly the original reviewed source/pack/target/fetch/cleanup chain plus held full local Git identities, not an invented retained tar digest/per-entry target hash. '
 'The original runner records stale prior lock and swept[]; no prior installed namespace retirement is inferred. '
 'E11 whole two-file independent review9ee6c76d is CLOSED0. Current source is exact product1413/fixture25d3; only public native proc metadata changed, all private Root/1010/PID/birth/ns/peer requirements remain. '
 'Actual x86 DATA26/rawb8f97606 and separate unchanged public1 remain their bounded evidence; original13 PASS/14 FAIL/raw63048 stays RED. No fresh x8627 or native Root import acceptance is claimed. '
 'Evidence: .cache/p6-full-closure/native-import-proc-view-20261107/native-arm-current-2a882-v1/RESULT.json. '
 'This proc metadata prerequisite is delivered. Next: ordinary integrate this exact successor into existing PR142 after its immutable4b4 whole-gate terminal/afterguards, then qualify affected current dependencies and actual governed Root import/init/pins/genesis/STATE/normal startup. '
 'No new PR/memory; complete current gates/integrated acceptance/verified merges/final image/release/deploy/full5/6 remain open.'
)
spec=importlib.util.spec_from_file_location('record',ROOT/'.cache/continuation-20261024/record_terminal_20261105.py'); mod=importlib.util.module_from_spec(spec); spec.loader.exec_module(mod)
for work in (ROOT/'.claude/worktrees/p6-native-import-proc-view',ROOT):
    head=subprocess.check_output(['git','rev-parse','HEAD'],cwd=work,text=True).strip()
    mod.update(work,head,'docs: record strict native ARM proc metadata pass and release integration prerequisite',[
     ('- **P6 SI9 authenticated initialization and recovery CURRENT','- **P6 SI9 authenticated initialization and recovery CURRENT (Root01a187fc proc-view author / E11 reviewer / win-naji; PR142 DRAFT):** '+status),
     ('| P6 SI9 authenticated initialization and recovery |','| P6 SI9 authenticated initialization and recovery | Root01a187fc proc-view author / E11 reviewer / win-naji; PR142 DRAFT | '+status+' |')],
     '- ROOT نجح فحص عميل الخزنة على الراوتر:٢٧ حالة بلا إخفاق أو تخطٍّ، مع ثبات المصدر وتنظيف الجولة رسميًا. التصحيح جاهز للدمج في حزمته بعد انتهاء فحصها الجاري؛ التشغيل الكامل والقبول النهائي لم يكتملَا.',True)
