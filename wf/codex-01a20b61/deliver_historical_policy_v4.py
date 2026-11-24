import hashlib
import json
from pathlib import Path
import zipfile

C=Path('C:/Users/NSDAA/CRYPTO')
O=C/'.cache/integration/p6-cli-disposition-adoption-01a20b61/historical-pin-tool-v4-measured-parent'
T=C/'_wf/claude-85437152/pregate.py'
sha=lambda p:hashlib.sha256(p.read_bytes()).hexdigest()
if sha(T)!='ee47b284a7eea863125a82a07b21bf0ea04906a6fbf62d41b52a5e0a14d665ed' or sha(O/'independent-review.json')!='a91a73cc8a93312cd62188f3e332f2e3ffc66c05126d967a558f848bc4851711' or sha(O/'ACTUAL-TOOL-CONTROLS.json')!='5e374cc1e2c3859e08ebaab2d5d016266ad0afb5c69b65ed9ea189249fc8b824':raise RuntimeError('Actual reviewed tool/control changed')
p=O/'TOOL-DELIVERY.json'
if p.exists():raise RuntimeError('Preserve immutable delivery')
d={'status':'ACTUAL_TOOL_SOURCE_CLOSED0_CONTROLS12_GREEN_READY_SOLE_P7_QUALIFICATION','source_head':'e36773bbba3a79642f21e4544bee3b059f586bd0','source_base':'cc65b761f283a0f2f3a05a7db52199abe2ef1ab7','actual_source_review_sha256':'f1a18d5480e56f78ad92f3861a62f8d370a6e36e3f1e17e408d912bb8a5f8f6b','helper_consumer_sha256':'4d6860330ff4eb56da5117f3a04ffe1422fe1102d419ba2052478646e6f34e41','native_program_sha256':'b31f9eb465edf229750b596bfd47c83ff3fa34f4e563447444f29e2d012740f4','tool_before_sha256':'43acd2a3a42f065b7f58a4a67131df703f1803f7ab1e8a388523cd448d292247','actual_tool_sha256':sha(T),'tool_review_sha256':sha(O/'independent-review.json'),'actual_controls':12,'actual_controls_sha256':sha(O/'ACTUAL-TOOL-CONTROLS.json'),'delta':'ONLY exact reviewed consumer72f->4d; all predicates/complete5b/step5/current guards/history80573+8bcc/history-once unchanged','old_cc65':'actual rawnegative two stale failures/no history reads; no oldsource exception reused','actual_qualifying_or_native_or_phase_acceptance':False,'next':'P7 SOLE full pre-gate/tool-selectedB/requiredA onexactcleane367 vscc65; then fresh officialCensus. Root reads actualnewCensus+report+log+archive beforecanonical8fieldACK and samequalifiedsource guardedfreshrecheck/retire. NoRootduplicateB/A/SSH or ACK now; test2stillHELD.'}
p.write_text(json.dumps(d,indent=2)+'\n',encoding='utf-8')
files={x.name:x.read_bytes() for x in (O/'pregate-before.py',O/'pregate-after.py',O/'ACTUAL-TOOL-CONTROLS.json',O/'independent-review.json',p)}
archive=O/'TOOL-DELIVERY.zip'
with zipfile.ZipFile(archive,'x',compression=zipfile.ZIP_DEFLATED) as z:
    for n,b in sorted(files.items()):z.writestr(n,b)
with zipfile.ZipFile(archive) as z:
    if z.testzip() is not None or set(z.namelist())!=set(files) or any(z.read(n)!=b for n,b in files.items()):raise RuntimeError('Byte/CRC mismatch')
print(json.dumps({'delivery_sha256':sha(p),'archive_sha256':sha(archive),'byte_crc_members':len(files),'source':d['source_head'],'actual_tool':d['actual_tool_sha256']}))
