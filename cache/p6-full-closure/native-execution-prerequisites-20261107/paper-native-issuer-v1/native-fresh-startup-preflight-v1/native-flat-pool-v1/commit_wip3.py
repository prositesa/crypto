from pathlib import Path
import hashlib
import json
import subprocess
import re

W=Path('C:/Users/NSDAA/CRYPTO/.claude/worktrees/p5-native-paper-issuer')
Q=Path(__file__).parent
def git(*args):
    result=subprocess.run(['git',*args],cwd=W,check=True,capture_output=True)
    return result.stdout
proof=json.loads((Q/'WIP3_SOURCE_PROOF.json').read_text(encoding='utf-8'))
assert git('rev-parse','HEAD').decode().strip()==proof['base']
for item in proof['files']:
    assert hashlib.sha256((W/item['path']).read_bytes()).hexdigest()==item['sha256'],item['path']
path=W/'docs/HANDOFF.md'
raw=path.read_bytes(); (Q/'WIP3_HANDOFF_BEFORE.bin').write_bytes(raw)
text=raw.decode('utf-8')
old=re.search(r'^E11 SAME149 development funding dependency273a420a9.*?(?=\r?\n\r?\n)',text,re.M|re.S)
assert old is not None
now=(
 'E11 SAME149 native-flat financial WIP3 SOURCE/STATIC ONLY (no readiness/native): actual closed Core/profile/seed/publicFunding Source now binds the same once-open Store/Paper/config/SystemClock; original Runtime-owned Venue GENESIS uses the genuine funding cut captured BEFORE its original Transition. Existing retained startup worker waits that SAME-loop coroutine before UNCHANGED nativeRisk initialization; no new loop/pool, no Core wait inside Paper FULL. Actual same-Writer history witness/current predecessor and original FULL/accounting remain, post-Core/funding refusals never erase physical truth. ENTRY/advanced-position restore/final nativePaperClock join stay Root-owned HELD, no new leverage/FX/capital assumption. WIP tuple-gate metadata cause measured and tightened to concrete issued immutable canonical capsule; donated/equal-copy controls before heldWriter callbacks. Source5+newtests3 Ruff/format/mypy8 GREEN; original270 nodes exact (12 old files byteexact; profile wholefile exact accepted78/new mixed codec), original product inverse exact except leased genesis/ctor/commit/start/retire, Store alias EOF only. New22=13 arithmetic/DATA+9 real-owner refusal cases ALLUNRUN. Genuine fresh Source/GR1/current/cancel/FULL positive controls still OPEN because Root actual funding fullwire Clock test is RED and under original-cause diagnosis; never fabricate samples or mark this factory accepted. Preserve actualProfile ARM31PASS clean8b50/234.54s as bounded reuse only; original490cRED1/29UNRUN historical. Q native-flat-pool-v1/WIP3_SOURCE_PROOF.json SHA0b5567d4a54265582bcb9018460ca057cb8bf4ae025391527a4f449676356f7e. Next clean current-default pregate/input qualification, Root integrated source review in parallel; then genuinely affected native resource turn after release, healthy funding fixture/native GR1, ENTRY/default composition/fullgates/main/deploy/whole5/6 OPEN. Normal sync6459 LOCK_HELD; shared inbox read NOTHING NEW, never ACK/seed.'
)
text=text[:old.start()]+now+text[old.end():]
lines=text.splitlines(keepends=True)
indices=[i for i,line in enumerate(lines) if line.startswith('| P5 MV20 native PAPER profile DATA |')]
assert len(indices)==1
newline='\r\n' if b'\r\n' in raw else '\n'
lines[indices[0]]=(
 '| P5 MV20 native PAPER profile DATA | E11 / e11_takeover / win-naji; SAME149 | WIP3 closed actual Source/retained original Venue GR1 wiring, STATIC8 GREEN ONLY; 22newALLUNRUN. Original270 AST exact/12files byteexact +profile78 wholeexact/nativeARM31 bounded. Actual funding Clock positive RED ownedRoot; healthy fresh GR1/current/cancel controls, ENTRY/finalclock, PG/review/native/whole5/6 OPEN. Next currentdefaultPG +Root source review; no native until coordinated release. |'+newline
)
text=''.join(lines)
summary='- E11: فحص Profile على الراوتر نجح٣١/٣١؛ ربط الخزنة المالية وGENESIS مكتوب واجتاز الفحص الساكن، و٢٢ اختبارًا جديدًا لم تُشغّل بعد. القبول الكامل ينتظر بيانات التمويل وClock الأصليتين وفحوص الربط؛ ٥و٦ مفتوحتان.'
assert summary not in text
anchor='## ملخص للمستخدم (Arabic summary for the user)'+newline+newline
assert text.count(anchor)==1
text=text.replace(anchor,anchor+summary+newline+newline,1)
path.write_bytes(text.encode('utf-8'))
git('diff','--check')
paths=['AGENTS.md','docs/HANDOFF.md','src/trader/adapters/paper/venue.py',
 'src/trader/store/repos/paper.py','src/trader/store/runtime.py',
 'src/trader/sys/service/paper_runtime.py','src/trader/sys/service/paper_financial_source.py',
 'tests/unit/service/test_native_paper_financial_source.py',
 'tests/unit/service/test_native_paper_fresh_bootstrap.py',
 'tests/unit/store/test_native_paper_flat_root.py']
git('add','--',*paths)
git('commit','-m','WIP native flat closed financial source and retained genesis stage')
head=git('rev-parse','HEAD').decode().strip()
assert not git('status','--porcelain')
result={'head':head,'source_proof_sha256':hashlib.sha256((Q/'WIP3_SOURCE_PROOF.json').read_bytes()).hexdigest(),
        'status':'CLEAN_WIP_SOURCE_STATIC_ONLY_NATIVE22_UNRUN_HEALTHY_GENESIS_OPEN'}
(Q/'WIP3_COMMIT.json').write_text(json.dumps(result,indent=2),encoding='utf-8')
print(json.dumps(result))
