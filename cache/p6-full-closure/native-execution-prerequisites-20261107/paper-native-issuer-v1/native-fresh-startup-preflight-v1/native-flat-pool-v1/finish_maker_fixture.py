from pathlib import Path
import ast
import copy
import hashlib
import json
import subprocess
import re

W=Path('C:/Users/NSDAA/CRYPTO/.claude/worktrees/p5-native-paper-issuer')
Q=Path(__file__).parent/'maker-book-fixture-remedy-v1'
def git(*args):return subprocess.run(['git',*args],cwd=W,check=True,capture_output=True).stdout
BASE='072c183a49f5fa7a269406ba866a7bbbc4476ab0'
assert git('rev-parse','HEAD').decode().strip()==BASE
assert not git('diff','b4315687b9ec3ea944dd32f3407f995905d37422','--','src')
path='tests/unit/sim/test_native_allocation.py'
before=(Q/'ORIGINAL_test_native_allocation.py').read_bytes();after=(W/path).read_bytes()
tree=ast.parse(after.decode('utf-8')); inverse=copy.deepcopy(tree)
fn=next(n for n in inverse.body if isinstance(n,ast.FunctionDef) and n.name=='test_negative_maker_fee_credits_pool_once_and_never_invents_posted_principal')
calls=[n for n in ast.walk(fn) if isinstance(n,ast.Call) and isinstance(n.func,ast.Name) and n.func.id=='frame']
changed=[n for n in calls if any(k.arg=='bids' for k in n.keywords)]
assert len(changed)==1
kw=next(k for k in changed[0].keywords if k.arg=='bids')
assert ast.literal_eval(kw.value)==(('98','100'),)
changed[0].keywords=[k for k in changed[0].keywords if k.arg!='bids']
assert ast.dump(inverse,include_attributes=False)==ast.dump(ast.parse(before.decode('utf-8')),include_attributes=False)
native=json.loads((Q/'ORIGINAL_NATIVE_RECEIPT.json').read_text(encoding='utf-8'))
frozen=json.loads((Q.parent/'NATIVE22_PREPARED.json').read_text(encoding='utf-8'))
sim=frozen['tests'][0]
assert sim['path']==path and len(sim['selectors'])==6
remaining=[r['selector'] for r in sim['selectors'][3:]]+[r['path'] for r in frozen['tests'][1:]]
assert sum(r['cases'] for r in sim['selectors'][3:])+sum(r['cases'] for r in frozen['tests'][1:])==19
proof={'status':'TEST_ONLY_FIXTURE_REMEDY_SOURCE_STATIC_ONLY_NATIVE_AFTER_UNRUN',
       'base':BASE,'original_native_source':native['before']['head'],
       'original_native':'3PASS/1FAIL/18UNRUN; cleanARM original payload retained',
       'old_test_sha256':hashlib.sha256(before).hexdigest(),'new_test_sha256':hashlib.sha256(after).hexdigest(),
       'cause_sha256':hashlib.sha256((Q/'CAUSE.json').read_bytes()).hexdigest(),
       'whole_test_inverse':'EXACT after removing ONLY added bids98/qty100 keyword from exact failed frame call',
       'product':'ENTIRE src tree byteexact b431 (git diff empty)',
       'old_passes':'Original first3 cases/source/helpers/oracles unchanged, no replay',
       'statics':'Ruff check/format --check/mypy exact changed wholemodule GREEN1, explicit MYPYPATH',
       'next19_args':['-x',*remaining],
       'scope':'Failed rebate1 +18unrun only; no extra5draft, no source/healthyGR1/phase upgrade'}
(Q/'SOURCE_PROOF.json').write_text(json.dumps(proof,indent=2),encoding='utf-8')
hf=W/'docs/HANDOFF.md';raw=hf.read_bytes();(Q/'HANDOFF_BEFORE.bin').write_bytes(raw)
text=raw.decode('utf-8')
old=re.search(r'^E11 SAME149 native-flat financial WIP3.*?(?=\r?\n\r?\n)',text,re.M|re.S)
assert old
now=('E11 SAME149 financial WIP3 productb431 preserved, TEST-ONLY rebate-fixture repair after ACTUAL nativeARM ROOT-FLAT22-B431-ARM clean3PASS/1FAIL/18UNRUN (25.8s). Actual original MarketFrame.__post_init__ rejects helper default bid99 paired with case ask99 before maker operation; narrow exact predicate metadata confirms99/99 reject and98/99 valid, no target import/host execution. ONLY failed frame adds bids98/qty100, originalask99/qty1 and ALL money/principal/duplicate assertions retained. Whole test module inverse exact after removing that one keyword; allsrc byteexactb431; first3 passes/helpers unchanged, no replay. Ruff/format/mypy changedmodule GREEN1, Rule47 samefix; original native/invalid fixture bytes retained maker-book-fixture-remedy-v1/CAUSE.json +SOURCE_PROOF.json. Next currentdefaultPG then official failed1+18unrun ONLY (19), Root owns detached snapshot/resource dispatch; ignoredextra5draft not included. Original b431 defaultPG169 GREEN/static/CLEAN receipt d0e33 retained as historical sourceprep, not current fixture native acceptance. Root integrated WIP3 source review and actual healthy fresh Source/GR1/current/cancel/FULL controls still OPEN: funding originalClock now actual8usable via calibrate_adapter but fullwire native privateConnection guard is RED/SOURCE_REPLACED; Root owns measured fix, no fabricated facts. ENTRY/advancedpositionrestore/final nativePaperClock join RootownedHELD. ActualProfile isolatedARM31PASS clean8b50/source3exact78 remains bounded; original490cRED retained/no104 replay. Same actual closed Source/Store/Core/config/policy/fundingcut-before-originalGENESIS and existing retained SAMEloop bridge code unchanged, no Corewait insidePaperFULL; original accounting before postchecks retained. Currentbranch WIP/not ready; architecture/hardening qualification/fullgates/integration/main/deploy/whole5/6 OPEN. Normal sync6459 LOCK_HELD; shared inbox read-only neverACK/seed.')
text=text[:old.start()]+now+text[old.end():]
lines=text.splitlines(keepends=True);idx=[i for i,s in enumerate(lines) if s.startswith('| P5 MV20 native PAPER profile DATA |')];assert len(idx)==1
nl='\r\n' if b'\r\n' in raw else '\n'
lines[idx[0]]=('| P5 MV20 native PAPER profile DATA | E11 / e11_takeover / win-naji; SAME149 | Actual ARM b4313PASS/1FAIL/18UNRUN; failed frame bid99/ask99 setup. TestONLY bid98 remedy/wholeinverse+static1GREEN, ALLsrc b431 exact; next currentPG +failed1/unrun18 ONLY19. First3passes retained/no replay. Healthy Source/GR1/fundingpositive/ENTRY/finalclock and integratedreview/fullgates/whole5/6 OPEN. ProfileARM31 bounded retained. |'+nl)
text=''.join(lines)
old_summary='- E11: فحص Profile على الراوتر نجح٣١/٣١؛ ربط الخزنة المالية وGENESIS مكتوب واجتاز الفحص الساكن، و٢٢ اختبارًا جديدًا لم تُشغّل بعد. القبول الكامل ينتظر بيانات التمويل وClock الأصليتين وفحوص الربط؛ ٥و٦ مفتوحتان.'
new_summary='- E11: فحص Profile نجح٣١/٣١ على الراوتر. فحص الربط الجديد نجح منه٣، وتوقف الاختبار التالي على دفتر أسعار غير صالح؛ أُصلحت بياناته مع بقاء كل حساباته كما هي، والباقي١٩ حالة للفحص. قبول التمويل وGENESIS والمرحلتين٥و٦ ما زال مفتوحًا.'
assert text.count(old_summary)==1;text=text.replace(old_summary,new_summary,1)
hf.write_bytes(text.encode('utf-8'));git('diff','--check')
git('add','--',path,'AGENTS.md','docs/HANDOFF.md')
git('commit','-m','Fix native maker rebate fixture to preserve an uncrossed book')
head=git('rev-parse','HEAD').decode().strip();assert not git('status','--porcelain')
assert git('diff','--name-only',BASE,head).decode().splitlines()==['AGENTS.md','docs/HANDOFF.md',path]
result={'head':head,'source_proof_sha256':hashlib.sha256((Q/'SOURCE_PROOF.json').read_bytes()).hexdigest(),
        'test_sha256':proof['new_test_sha256'],'next19_args':proof['next19_args'],'native_after':'UNRUN19'}
(Q/'SOURCE_COMMIT.json').write_text(json.dumps(result,indent=2),encoding='utf-8');print(json.dumps(result,indent=2))
