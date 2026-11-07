from pathlib import Path
import hashlib
import importlib.util
import json
import subprocess

root=Path('C:/Users/NSDAA/CRYPTO')
spec=importlib.util.spec_from_file_location('record', root/'.cache/continuation-20261024/record_terminal_20261105.py')
record=importlib.util.module_from_spec(spec)
spec.loader.exec_module(record)
head=subprocess.check_output(['git','rev-parse','HEAD'],cwd=root,text=True).strip()
old=root/'docs/HANDOFF.md'
lines=old.read_text(encoding='utf-8').splitlines()
now=next(x for x in lines if x.startswith('- **P6 native ARM installed role control CURRENT'))
row=next(x for x in lines if x.startswith('| P6 native ARM installed role control |'))
text=('Final namespace source 859dd2cff adds only the approved fixed new packet directory to reviewed95832; '
      'whole source and router-test AST recover exactly after one literal inverse each. '
      'Root successor integrated review is closed with zero findings: ROOT_PACKET_SUCCESSOR_REVIEW_859DD_V2.json SHA0a3bb731c946faea218a9dcd17674720f186a752c14d4010fbddf460d81ddf7b. '
      'Root independently checked the actual Git archive ordered inventory algorithm, all164 current input hashes and seven physical artifacts. '
      'Correct source-bound packet SHA4a125c232254b9487dd5bc737c22e01ad9a574b04f594307caa79f478f647e9a binds2409 files/ZIP32b71997. '
      'Initial metadata and Root offline check used the different frozen-helper manifest digest: both are explicitly UNQUALIFIED/withdrawn before target execution, with original artifacts preserved. '
      'No guard changed to accept that mismatch. E11 current affected2 packet grammar tests passed strictly, raw2506cf3c; earlier new35 passed on95832/raw5fb7 and are not replayed on x86 for the literal alone. '
      'Original Root/PID/birth,180-second timerfd3,pidfd/reap/fence and physical custody checks stay exact. '
      'Next: current affected ARM qualification, then Root review of one original installed-purpose driver before execution. '
      'Old ownerless run retirement remains unconfirmed; no adoption, synthesized owner, deletion or reset. '
      'PR142 full gate4531 is separate and still running. Full PR/phase/merge/release acceptance remains open.')
record.update(root,head,'docs: qualify final namespace source and preserve packet binding preflight failure',[
('- **P6 native ARM installed role control CURRENT','- **P6 native ARM installed role control CURRENT (E11 author / Root01a187fc reviewer / win-naji; PR140 DRAFT):** '+text),
('| P6 native ARM installed role control |','| P6 native ARM installed role control | E11 author / Root01a187fc reviewer / win-naji; PR140 DRAFT | '+text+' |'),
],'- ROOT اكتملت مراجعة المصدر النهائي لإصلاح بيئة الراوتر وربط ملفاته، واجتاز الفحصان المتأثران بتعديل المسار. التحقق المحدد على الراوتر هو التالي؛ القبول النهائي ما زال مفتوحًا.',True)
