from pathlib import Path
import ast
import copy
import hashlib
import json
import os
import runpy
import subprocess
import sys
import zipfile

R=Path('C:/Users/NSDAA/CRYPTO')
B=R/'.cache/p6-full-closure/p5-financial-async-owner-20261104/split-goals'
old=B/'financial-facade-v1/native-preparation/B7-PR95-5d9315-PR92-86e948'
v2=B/'financial-facade-v2';A=v2/'native-preparation/FAILED1-VALID-EVIDENCE-20261106'
def sha(b):return hashlib.sha256(b).hexdigest()
driver=R/'.cache/p6-full-closure/financial_B7_failed_native.py'
original=(R/'.cache/p6-full-closure/frozen_native.py').read_bytes();candidate=driver.read_bytes()
assert sha(original)=='367ed6085bece8d8a01c89fabc2280d7f437d56a7c3cc57e2dea4b0bf1d05f7b'
assert sha(candidate)=='1942175f10afe5e3be1c6e8256edc00c8ed8aa0bc3a2b16f7e72bf231ef4a43a'
ta,tb=ast.parse(original.decode('utf-8')),ast.parse(candidate.decode('utf-8'))
pa=next(x for x in ta.body if isinstance(x,ast.FunctionDef) and x.name=='preflight')
pb=next(x for x in tb.body if isinstance(x,ast.FunctionDef) and x.name=='preflight')
outer=next(x for x in ast.walk(pb) if isinstance(x,ast.If) and isinstance(x.test,ast.Name) and x.test.id=='selected')
assert len(outer.body)==1 and isinstance(outer.body[0],ast.If)
extra=outer.body[0]
assert ast.unparse(extra.test)=='name == \'test_refusal_has_no_effect_and_retains_native_error_or_expired_admission_semantics\''
outer.body=extra.orelse
assert ast.dump(ta,include_attributes=False)==ast.dump(tb,include_attributes=False),'Only precisely bounded preflight may differ'
review={'reviewer':'Root01a187fc NONAUTHOR driver','status':'CLOSED_ZERO_BOUNDED_SOURCE_FINDINGS_NATIVE_PENDING',
 'original_sha256':sha(original),'driver_sha256':sha(candidate),
 'review':['Only one exact failed B7 function/id additionally allowed after actual sole literal parametrize/default auto-id tuple proof; originalsignal9 control unwrapped AST exact.',
  'Image/source/ZIP/snapshot/count/strict summary/command/result code all other moduleAST exact; no whole3case retry, -k or broad ID waiver.',
  'Author negative read-only preflight probes reused; no driver main/import/test execution during review.'],
 'phase_accepted':False}
rp=old/'failed1-driver-review/INDEPENDENT_REVIEW_ROOT.json';assert not rp.exists()
rp.write_text(json.dumps(review,indent=2)+'\n',encoding='utf-8')
assert sha((v2/'SOURCE_READY.json').read_bytes())=='75d631704e313ebf1fb7f595aa25fa4c53bf0c7229e6f17febae93a828957771'
assert sha((v2/'INDEPENDENT_FIXTURE_REVIEW_PARENT.json').read_bytes())=='66e6283b6d46f02a326b478006073906995117bcee5c61c24d38bacd33c92d18'
name='tests/unit/service/test_financial_owner.py';fixture=(v2/'files'/name).read_bytes()
assert sha(fixture)=='e18c25ac3c976b16948d5d25343532c924205a062222d3da5488743184074ea0'
m=json.loads((old/'manifest.json').read_text(encoding='utf-8'))
assert not A.exists();A.mkdir(parents=True)
for path,h in m['files'].items():
 raw=(old/'source'/path).read_bytes();assert sha(raw)==h
 dest=A/'source'/path;dest.parent.mkdir(parents=True,exist_ok=True)
 dest.write_bytes(fixture if path==name else raw)
with zipfile.ZipFile(old/'frozen.zip') as src,zipfile.ZipFile(A/'frozen.zip','w') as dst:
 dst.comment=src.comment
 for info in src.infolist():dst.writestr(info,fixture if info.filename==name else src.read(info))
m['files'][name]=sha(fixture);m['archive_sha256']=sha((A/'frozen.zip').read_bytes())
m['overlays'][name]['sha256']=sha(fixture)
m['overlays'][name]['provenance']='WHOLEfixturev2 READY75d631/IR66e628; precise native evidenceDATA only; originalB7RED retained'
m['prior_prototype_zip']='66e4d3d5d0b9b53afa17e0bf583b6f99113ed99545c7b2fd8bc92d00ac4709e7'
m['remedy_only_changed_file']=name
(A/'manifest.json').write_text(json.dumps(m,indent=2)+'\n',encoding='utf-8')
assert all(sha((A/'source'/p).read_bytes())==h for p,h in m['files'].items())
api=runpy.run_path(str(R/'.cache/continuation-20261024/record_terminal_20261105.py'))
lines=(R/'docs/HANDOFF.md').read_text(encoding='utf-8').splitlines()
status=next(x for x in lines if x.startswith('- **P5 E17 async native-job / financial facade goals CLAIM')).split(':** ',1)[1]
status += ' WHOLEfixturev2 READY75d631/FREEZE61880/teste18c25 independentIR66e628 CLOSED0SOURCE; original25asserts+production54ff exact. Rootnonauthor driverIR validates194217 exactone param-id extension; original367ed untouched. FIRSTFAILED1ONLY scheduled P5-FINANCIAL-B-FAILED1-CONFLICT-X86 on2050 explicitprototype, newmanifest/ZIP native-preparation/FAILED1-VALID-EVIDENCE-20261106; no6replay/whole7GREEN inferred.'
head=api['update'](R,api['checked'](R,'git','rev-parse','HEAD'),
 'docs: dispatch only corrected FinancialOwner native conflict case',[
 ('- **P5 E17 async native-job / financial facade goals CLAIM','- **P5 E17 async native-job / financial facade goals CLAIM (Root01a187fc / E11 author / win-naji):** '+status),
 ('| P5 E17 async financial publication ownership |','| P5 E17 async financial publication ownership | Root01a187fc / E11 author / win-naji | '+status+' |')],
 '- ROOT تصحيح حالة التعارض في FinancialOwnerB اجتاز المراجعة مع بقاء التأكيدات والمصدر الإنتاجي كما هما. أُرسل الإخفاق الواحد فقط للتشغيل؛ النجاحات الست السابقة محفوظة دون إعادة.',cleanup_root_summaries=True)
(A/'ROOT_FAILED1_DISPATCH.json').write_text(json.dumps({'main':head,'driver_review_sha256':sha(rp.read_bytes()),
 'expected_cases':1,'all_other2049_source_bytes_same':True,'phase_accepted':False},indent=2)+'\n',encoding='utf-8')
selector=(v2/'FAILED1_SELECTOR.txt').read_text(encoding='utf-8').strip()
label='P5-FINANCIAL-B-FAILED1-CONFLICT-X86'
subprocess.run([sys.executable,'-I','-B',str(driver),'pytest',str(A),label,'B',selector],cwd=R,check=True)
result=json.loads((A/(label+'-result.json')).read_text(encoding='utf-8'))
assert result['qualified'] and result['summary']['steps']['pytest-B']['report']['outcomes']=={'passed':1}
