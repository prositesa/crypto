from pathlib import Path
import ast
import hashlib
import json
import subprocess
import importlib.util
R=Path('C:/Users/NSDAA/CRYPTO')
Q=R/'.cache/p6-full-closure/phase56-pr-closure-20261107'
def g(*a):return subprocess.check_output(['git',*a],cwd=R,encoding='utf-8').strip()
carrier='966bbe1121a81b2bcd31bdc2f8716dfb3d456e65'
base='98dcccc50c75964ae994fdc4f820bd909b8a2d59'
expected={92:'86e9487688acef9a0971248eebff12d4d32c67a7',94:'d9fc8891bd12afa33770f3064dc04b7898f9f210',101:'4e774f1f09df3e2fc91a1b7e45bceb6b578ca8b6',95:'f858211e1cf17da2c456a489852e814e909d43f6',127:'7b1620f4a8977ecd02f40e65e33504976fa9cc60',130:'c20b0053de2330c00c3c17d6b870d33850fac953',100:'a097d0b1908c81581cbaa7d1a9d1de5cdf2d301c',103:'c7684779f9ff075118847577c02f2283797588f3'}
prs=json.loads(subprocess.check_output(['C:/Program Files/GitHub CLI/gh.exe','pr','list','--repo','prositesa/crypto','--state','open','--limit','100','--json','number,headRefOid'],cwd=R,encoding='utf-8'))
actual={p['number']:p['headRefOid'] for p in prs}
for n,h in expected.items():
 assert actual[n]==h,(n,actual.get(n),h)
 subprocess.run(['git','merge-base','--is-ancestor',h,carrier],cwd=R,check=True)
trees={}
for name in ('src','config','deps','scripts','deploy','pyproject.toml','requirements-dev.lock','requirements.lock','docs/spec/master-prompt.md','docs/spec/RULES-PRECEDENCE.md'):
 a=g('rev-parse',base+':'+name);b=g('rev-parse',carrier+':'+name);assert a==b,name;trees[name]=a
files=g('diff','--name-only','dc3e7f6ee',carrier).splitlines()
assert files==['tests/unit/service/test_actual_entry_engine.py','tests/unit/service/test_financial_owner.py'],files
def source(h,p):return subprocess.check_output(['git','show',h+':'+p],cwd=R,encoding='utf-8')
old=ast.parse(source('dc3e7f6ee',files[0]));new=ast.parse(source(carrier,files[0]));assert ast.dump(old)==ast.dump(new)
old2=source('dc3e7f6ee',files[1]);new2=source(carrier,files[1])
fn='test_public_physical_reap_finishes_original_callback_before_borrowed_store_disappears'
ot=ast.parse(old2);nt=ast.parse(new2)
old_funcs={n.name:ast.dump(n) for n in ot.body if isinstance(n,(ast.FunctionDef,ast.AsyncFunctionDef))}
new_funcs={n.name:ast.dump(n) for n in nt.body if isinstance(n,(ast.FunctionDef,ast.AsyncFunctionDef))}
changed=[n for n in old_funcs if old_funcs[n]!=new_funcs[n]]
assert len(changed)==1 and changed[0].startswith('test_public_physical_reap_finishes_original_callback'),changed
of=next(n for n in ot.body if isinstance(n,ast.FunctionDef) and n.name==changed[0])
nf=next(n for n in nt.body if isinstance(n,ast.FunctionDef) and n.name==changed[0])
assert [ast.dump(n) for n in ast.walk(of) if isinstance(n,ast.Assert)]==[ast.dump(n) for n in ast.walk(nf) if isinstance(n,ast.Assert)]
record={'status':'ROOT_CURRENT_SOURCE_AND_TEST_DELTA_REVIEW_CLOSED0_WHOLE_GATE_PENDING_NOT_MERGE_ACK','carrier':carrier,'expected_PR_heads':{str(k):v for k,v in expected.items()},'all_expected_heads_current_and_ancestors':True,'original_native_product_input_trees_exact':trees,'only_R2_test_delta':files,'regex_AST_exact':True,'one_functional_fill_observation_deadline':'Existing shared patient wait replaces1s fixture observation. This test targets physical reaping/borrowed-store ownership, not deadline expiration; every assertion and other function AST is unchanged. Product/read/timeout subjects unchanged.','preservation':'Original dc3 whole RED remains RED. Existing native14947/72 are bounded receipts, not current whole/source identity acceptance. No new test execution by this review.','merge_requirements':['Actual complete current966 gate GREEN, strict accepted skip policy and exact frozen source/image/capture proof','Existing native receipts explicitly bound to source/pack and affected input delta, not folder/headunknown inference','Integrated batch source/harness review including this exact2test delta closed','Expected8heads rechecked at actual merge; verified actual GitHub result and main non-doc tree equals gated candidate'],'merge_ACK':False,'phase_accepted':False}
f=Q/'ROOT_TRAIN5R2_EXACT_HEAD_SOURCE_DISPOSITION.json';assert not f.exists();f.write_text(json.dumps(record,indent=2)+'\n',encoding='utf-8')
spec=importlib.util.spec_from_file_location('terminal',R/'.cache/continuation-20261024/record_terminal_20261105.py');m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m)
head=g('rev-parse','HEAD')
line=next(x for x in (R/'docs/HANDOFF.md').read_text(encoding='utf-8').splitlines() if x.startswith('- **ROOT priority merge queue CURRENT'))
line+=(' Root current exact-head/source disposition is now saved: all eight GitHub heads match and are ancestors of966; original native product/config/lock/script/deploy/spec trees are byte/object identical. '
       'The R2 regex edit is AST-identical; its one functional fill observation deadline uses the shared wait and preserves every assertion. Root source/test-delta review is closed0, not MERGE ACK. '
       'TO CLAUDE: link current whole gate and external native source/pack receipts when terminal; Root can issue the eight exact-head ACKs without another source triage loop. See ROOT_TRAIN5R2_EXACT_HEAD_SOURCE_DISPOSITION.json.')
m.update(R,head,'docs: prepare exact eight-head source disposition for current train',[
 ('- **ROOT priority merge queue CURRENT',line),
],'- ROOT تحقّق من معرّفات الطلبات الثمانية ومن احتواء الدفعة الحالية لها، وأُغلقت مراجعة تعديلي الاختبارات. موافقة الدمج تنتظر نتيجة البوابة الحالية وربط أدلة الراوتر بمصدرها؛ لا إعادة لتدقيق المصدر نفسه بلا تغيير.',cleanup_root_summaries=True)
print(json.dumps({'record_sha256':hashlib.sha256(f.read_bytes()).hexdigest(),'heads':list(expected),'merge_ACK':False}))
