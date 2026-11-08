from pathlib import Path
import ast
import copy
import hashlib
import json
import subprocess
import re

W=Path('C:/Users/NSDAA/CRYPTO/.claude/worktrees/p5-native-paper-issuer')
Q=Path(__file__).parent/'mixed-policy-fixture-remedy-v1'
BASE='18c81d2660263fb2179d1baa657d7c1ff50027f0'
NAME='test_native_policy_rejects_mixed_legacy_funding_and_flat_reference_modes'
P='tests/unit/paper/test_native_flat_pool.py'
def git(*args):return subprocess.run(['git',*args],cwd=W,check=True,capture_output=True).stdout
assert git('rev-parse','HEAD').decode().strip()==BASE
assert not git('diff',BASE,'--','src')
before=(Q/'ORIGINAL_test_native_flat_pool.py').read_bytes();after=(W/P).read_bytes()
old=ast.parse(before.decode('utf-8'));new=ast.parse(after.decode('utf-8'))
of=next(n for n in old.body if isinstance(n,ast.FunctionDef) and n.name==NAME)
nf=next(n for n in new.body if isinstance(n,ast.FunctionDef) and n.name==NAME)
def instrument_call(node):
    return [n for n in ast.walk(node) if isinstance(n,ast.Call) and isinstance(n.func,ast.Name) and n.func.id=='PaperInstrumentGenesis']
assert len(instrument_call(of))==len(instrument_call(nf))==1
assert ast.dump(instrument_call(of)[0],include_attributes=False)==ast.dump(instrument_call(nf)[0],include_attributes=False)
inverse=copy.deepcopy(new)
inverse.body=[copy.deepcopy(of) if isinstance(n,ast.FunctionDef) and n.name==NAME else n
              for n in inverse.body if not (isinstance(n,ast.ImportFrom) and n.module in
                                           {'pydantic','trader_domain.canonical_json','trader_domain.risk_records'})]
assert ast.dump(inverse,include_attributes=False)==ast.dump(old,include_attributes=False)
args=['-x',P+'::'+NAME,
      P+'::test_original_cash_kernel_refuses_unfunded_new_margin_or_pending_fee_buffer',
      'tests/unit/service/test_native_paper_financial_source.py',
      'tests/unit/service/test_native_paper_fresh_bootstrap.py',
      'tests/unit/store/test_native_paper_flat_root.py']
proof={'status':'TESTONLY_TYPED_CODEC_FIXTURE_SOURCE_STATIC_ONLY_NATIVE_AFTER_UNRUN',
       'base':BASE,'dependency':'ordinarya48merge allincomingmodules exact +ownsource retained',
       'failed_native':'fbbclean7PASS1FAIL11UNRUN +retainedb4313PASS=10distinctGREEN',
       'old_test_sha256':hashlib.sha256(before).hexdigest(),'new_test_sha256':hashlib.sha256(after).hexdigest(),
       'whole_module_inverse':'EXACT after replacing ONLY leased mixed-policy function and removing3new imports',
       'payload':'Original legacy instrument constructor AST EXACT; complete original policy JSON/value+byte positive roundtrip; replace ONLY secondinstrument; all other fields retained',
       'oracle':'ExactlyONE ValidationError; rootloc()/value_error; underlying ctx.error typeexactFinancialError/messageexactPAPER_NATIVE_FLAT_POLICY_CANNOT_MIX_FUNDED_ENGINES',
       'product':'0 change relative coherenta48union; no validator/serializer/math/authority relaxation',
       'statics':'Ruff/mypy1GREEN; formatter applied whitespace only; originalfailedpayload/native preserved',
       'next12_args':args,'next':'failedmixedFIRST+11unrunONLY12, no10replay; healthyactualSource/GR1 positive next on acceptedRootwire',
       'cause_sha256':hashlib.sha256((Q/'CAUSE.json').read_bytes()).hexdigest()}
(Q/'SOURCE_PROOF.json').write_text(json.dumps(proof,indent=2),encoding='utf-8')
hf=W/'docs/HANDOFF.md';raw=hf.read_bytes();(Q/'HANDOFF_BEFORE.bin').write_bytes(raw)
text=raw.decode('utf-8')
oldnow=re.search(r'^E11 SAME149 ordinary development dependency a48a7840.*?(?=\r?\n\r?\n)',text,re.M|re.S);assert oldnow
now=('E11 SAME149 coherenta48fundingunion +TESTONLY mixed-policy fixture repair: native10distinctPASS retained (b4313 +fbb7, maker nowPASS); originalfbbRED mixedpolicy3steps dict_type failures/11UNRUN preserved. Failed fixture now uses COMPLETE original encode_financial/nativeJSON roundtrip, verifies exact policy value+bytes, replaces ONLY secondinstrument with original validated legacyJSON; requires exactlyONE ValidationError whose root/value_error/ctx.error is originalFinancialError/CANNOT_MIX_FUNDED. Original legacyinstrument constructorAST exact, wholemoduleinverse exceptleasedcase+3imports, allotherassertions/nativepassed10unchanged. Product0 relativemerge18c; no serializer/validator/math relaxation. Ruff/mypy1GREEN/format applied; Rule58/HF samefix. Next CURRENTdefaultPG/Rootsource review then official failed1+11ONLY12, no10replay/noextra5draft. Ordinary18c merge preservedallincoming2product+3test exacta48 and745other ownsrc; incomingproduct exacte01 actualhealthywire+4connection/foreignCAS+16domain=21PASS bounded, otherfunding acceptance/gatesOPEN. Genuineown Source/GR1/current/cancel/FULL positive nowtoauthoronthatreal calibratedHTTPX2/WS/SystemClock stack; Rootowns finalPAPERClock/market/ENTRY/descriptor nodes ondisjointbranch, ownsRuntime/FinancialSource hereunchanged. Existing retainedsame-loop genuineVenueGENESIS beforeunchangedRisk code/Productb431 otherwise unchanged. ProfileisolatedARM31 exact78 boundedreused; historical490cRED retained/no104upgrade. Freshdefaultfactory/S9/ENTRY/source-review/currentaffectedarchitecture+hardenings/fullgates/main/deploy/whole5/6remainOPEN. PreviousPGfbb169GREEN/CLEAN beforedependency historical; no nativeonnewunion yet.')
text=text[:oldnow.start()]+now+text[oldnow.end():]
lines=text.splitlines(keepends=True);idx=[i for i,s in enumerate(lines) if s.startswith('| P5 MV20 native PAPER profile DATA |')];assert len(idx)==1
nl='\r\n' if b'\r\n' in raw else '\n'
lines[idx[0]]=('| P5 MV20 native PAPER profile DATA | E11 / e11_takeover / win-naji; SAME149 | Coherenta48union+TESTONLY mixedpolicy JSONcodec repair/static1GREEN/product0; next currentPG +failed1/11unrun ONLY12. Native10distinctPASS retained/no replay; Roothealthywire21 bounded nowenables realGR1positive authoring. Rootfinalclock/ENTRYdisjoint; fullfactory/review/gates/whole5/6OPEN. |'+nl)
text=''.join(lines)
summary='- E11: فحص Profile نجح٣١/٣١ على الراوتر. فحص الربط الجديد نجح منه٣، وتوقف الاختبار التالي على دفتر أسعار غير صالح؛ أُصلحت بياناته مع بقاء كل حساباته كما هي، والباقي١٩ حالة للفحص. قبول التمويل وGENESIS والمرحلتين٥و٦ ما زال مفتوحًا.'
newsummary='- E11: فحص Profile نجح٣١/٣١، واجتاز الربط المالي١٠ حالات مختلفة فعليًا على الراوتر. إصلاح بيانات اختبار الدفتر نجح، وجُهّز إصلاح اختبار مزج السياسات للوصول للتحقق المقصود؛ المتبقي١٢ حالة دون إعادة العشر. التمويل الأصلي نجح وتهيئةGENESIS الكاملة قيد الإكمال؛ ٥و٦ مفتوحتان.'
assert text.count(summary)==1;text=text.replace(summary,newsummary,1)
hf.write_bytes(text.encode('utf-8'));git('diff','--check')
git('add','--',P,'AGENTS.md','docs/HANDOFF.md')
git('commit','-m','Repair mixed native policy fixture through the original typed JSON codec')
head=git('rev-parse','HEAD').decode().strip();assert not git('status','--porcelain')
assert git('diff','--name-only',BASE,head).decode().splitlines()==['AGENTS.md','docs/HANDOFF.md',P]
result={'head':head,'source_proof_sha256':hashlib.sha256((Q/'SOURCE_PROOF.json').read_bytes()).hexdigest(),
        'test_sha256':proof['new_test_sha256'],'next12_args':args,'status':'CLEAN_TESTONLY_REMEDY_NOT_NATIVE_ACCEPTANCE'}
(Q/'SOURCE_COMMIT.json').write_text(json.dumps(result,indent=2),encoding='utf-8')
git('push','origin','codex/p5-native-paper-issuer');print(json.dumps(result,indent=2))
