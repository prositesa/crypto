from pathlib import Path
from datetime import datetime,timezone
import ast,hashlib,json,subprocess
r=Path('C:/Users/NSDAA/CRYPTO');w=r/'.claude/worktrees/p5-native-paper-funding';q=r/'.cache/p6-full-closure/native-execution-prerequisites-20261107/paper-native-issuer-v1/native-fresh-startup-preflight-v1/funding-native-facts-v1'
f=w/'tests/unit/service/test_paper_funding.py';raw=f.read_bytes();text=raw.decode('utf-8');tree=ast.parse(text)
receipt=r/'.cache/integration/receipts/ROOT-FUNDING38-BB7-ARM.json';d=json.loads(receipt.read_text(encoding='utf-8'));assert d['exit']!=0 and d['identity']=='PROVEN_CLEAN_AND_UNCHANGED'
failure=q/'BB7_COLLECTION_FAILURE.json';assert not failure.exists();failure.write_text(json.dumps({'utc':datetime.now(timezone.utc).isoformat(),'grade':'ACTUAL_COLLECTION_RED_TEST_SETUP_NOT_PRODUCT_RESULT','source':d['before']['head'],'receipt_sha256':hashlib.sha256(receipt.read_bytes()).hexdigest(),'passed':0,'unrun':38,'collection_errors':2,'cause':'New tests used pytest.mark.asyncio but repository has no such configured marker/plugin; original tests use run_async wrapper','original_test_source_sha256':hashlib.sha256(raw).hexdigest(),'remedy':'ONLY use original tests.unit.marketdata.support.run_async around exact original async test payload; remove unconfigured asyncio marker; all params/assertions/payloads unchanged','native_after':'previously uncollected38 only'},indent=2)+'\n',encoding='utf-8')
(q/'BB7_ORIGINAL_TEST_BYTES.txt').write_bytes(raw)
lines=text.splitlines(keepends=True)
tests=[n for n in tree.body if isinstance(n,ast.AsyncFunctionDef) and n.name.startswith('test_')]
for node in reversed(tests):
    start=node.lineno-1;body=node.body[0].lineno-1;end=node.end_lineno
    header=lines[start:body];header[0]=header[0].replace('async def ','def ',1)
    long=any('PLR0915' in line for line in header)
    header=[line.split('  # noqa: PLR0915')[0]+'\n' if 'PLR0915' in line else line for line in header]
    scenario='    async def scenario() -> None:'
    if long:scenario+='  # noqa: PLR0915 -- Complete actual wire lifecycle.'
    original=['    '+line if line.strip() else line for line in lines[body:end]]
    lines[start:end]=[*header,scenario+'\n',*original,'\n    run_async(scenario())\n']
text=''.join(line for line in lines if line.strip()!='@pytest.mark.asyncio')
anchor='from tests.unit.binance_read.rig import loopback_rig\n';assert anchor in text;text=text.replace(anchor,anchor+'from tests.unit.marketdata.support import run_async\n',1)
after=ast.parse(text);new={n.name:n for n in after.body if isinstance(n,ast.FunctionDef) and n.name.startswith('test_')}
for original in tests:
    changed=new[original.name];scenario=changed.body[0];assert isinstance(scenario,ast.AsyncFunctionDef)
    assert [ast.dump(n,include_attributes=False) for n in scenario.body]==[ast.dump(n,include_attributes=False) for n in original.body],original.name
    assert ast.dump(changed.args,include_attributes=False)==ast.dump(original.args,include_attributes=False)
    expected=[d for d in original.decorator_list if not (isinstance(d,ast.Attribute) and d.attr=='asyncio')]
    assert [ast.dump(d,include_attributes=False) for d in changed.decorator_list]==[ast.dump(d,include_attributes=False) for d in expected]
assert f.read_bytes()==raw;f.write_text(text,encoding='utf-8')
p=q/'TEST_RUNNER_REMEDY_PROOF.json';assert not p.exists();p.write_text(json.dumps({'utc':datetime.now(timezone.utc).isoformat(),'grade':'TEST_ONLY_MECHANICAL_RUNNER_REMEDY_STATIC_PROOF','original_source':d['before']['head'],'original_async_test_nodes':len(tests),'all_original_payload_AST_exact':True,'all_original_args_and_parametrize_exact':True,'only_removed_marker':'unconfigured pytest.mark.asyncio','runner':'original tests.unit.marketdata.support.run_async','all_product_unchanged':True,'native':'All38 stillUNRUN after collection failure'},indent=2)+'\n',encoding='utf-8')
a=w/'AGENTS.md';b=a.read_bytes();s=b.decode('utf-8');anchor='- Live coordination between assistants';rule='  Before new test execution, inspect this repository\'s registered pytest markers, locked plugins and established runner. Do not introduce pytest.mark.asyncio when the project uses its original run_async helper without that plugin. A collection-only failure leaves every unexecuted case UNRUN; preserve original bytes and mechanically retain all payloads/arguments/parametrize while correcting the runner only.\n';assert rule not in s;s=s.replace(anchor,rule+anchor,1);assert a.read_bytes()==b;a.write_bytes(s.encode('utf-8'))
print(json.dumps({'failure_sha256':hashlib.sha256(failure.read_bytes()).hexdigest(),'proof_sha256':hashlib.sha256(p.read_bytes()).hexdigest(),'converted_tests':len(tests)}))
