from pathlib import Path
import hashlib
import importlib.util
import json
import subprocess
R=Path('C:/Users/NSDAA/CRYPTO')
q=R/'.cache/p6-full-closure/p5-native-order-machine-20261106/source-ready-v2/runtime-composition-next/implementation-inputs'
request=q/'CLAUDE_STARTUP_STORE_API_REQUEST.json'; assert request.exists()
spec=importlib.util.spec_from_file_location('terminal',R/'.cache/continuation-20261024/record_terminal_20261105.py');m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m)
head=subprocess.check_output(['git','rev-parse','HEAD'],cwd=R,encoding='utf-8').strip()
lines=(R/'docs/HANDOFF.md').read_text(encoding='utf-8').splitlines()
coord=next(x for x in lines if x.startswith('- **ROOT to Claude85437152 coordination CURRENT'))
coord+=(' URGENT CONCRETE HANDOFF TO CLAUDE: implement the startup-only native Store API in your leased src/trader/store/runtime.py. '
        'Actual core_writer currently waits on owner.call with the product journal timeout while holding store._lock; this blocks truthful full-history restored startup before its retained worker can do the native verification. '
        'UID has saved CLAUDE_STARTUP_STORE_API_REQUEST.json in runtime-composition-next/implementation-inputs. '
        'The requested startup_call captures the opened exact owner/Clock under lock, releases the lock before the original owned Writer wait, revalidates the same Store lifetime inside that actual callback and returns the exact result to the retained startup job. '
        'Keep ordinary core_writer500, original Writer FULL/file/lock validation, product budgets and cancellation/revocation safety unchanged. No private _core_owner shortcut or caller readiness flag. '
        'Please take this bounded producer API before unrelated cleanup, publish its exact source/controls head and tell UID; UID continues the real app/default consumer and does not edit your file.')
inputs=('Actual input/default factory source is WIP on codex/p5-live-runtime-inputs. The first same-root durable market producer and consumed app/bootstrap code are pushed, with strict static checks; this is not native or phase readiness. '
        'A retained startup task now supports bounded STARTING/PENDING observation while the exact full-history result and Store/provider leases remain owned. Entries stay unavailable until genuine current inputs/recon complete. '
        'A concrete startup-only Store API is now handed to Claude, the active store/runtime.py owner. See CLAUDE_STARTUP_STORE_API_REQUEST.json; ordinary product core_writer budget/validation must stay unchanged. '
        'UID continues consumer controls, actual private-read/current method/account/slot bindings and per-venue integration. The reviewed MV21 source and Claude seed producer are reused; no copied virtual configuration or healthy default. '
        'Source branches integrate into existing PR134, with one integrated review/current gates before merge. Full E17 and Phases5/6 remain open.')
m.update(R,head,'docs: hand concrete retained-startup Store API to Claude',[
 ('- **ROOT to Claude85437152 coordination CURRENT',coord),
 ('- **P5 E17 restored execution inputs CURRENT','- **P5 E17 restored execution inputs CURRENT (Root01a187fc / UID author / Claude Store API / win-naji):** '+inputs),
 ('| P5 E17 restored execution inputs |','| P5 E17 restored execution inputs | Root01a187fc / UID app owner / Claude Store API / win-naji | Actual default-input consumer is being implemented. Concrete startup-only Store API handed to Claude; product budgets and real owner checks stay. Full source/runtime acceptance is open. |'),
],'- ROOT سُلّم لكلاودي تعديل محدد في واجهة قاعدة البيانات، يحتاجه تشغيل الاستعادة الفعلي. تنفيذ مدخلات التشغيل ومسترجع الطلبات مستمر بالتوازي، مع إبقاء مهلة المنتج وشروطه كما هي.',cleanup_root_summaries=True)
print(json.dumps({'request_sha256':hashlib.sha256(request.read_bytes()).hexdigest(),'source':'Claude store/runtime.py; UID consumer does not edit it'}))
