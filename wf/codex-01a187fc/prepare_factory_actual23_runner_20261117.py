from pathlib import Path
import json,hashlib,ast,subprocess
R=Path('C:/Users/NSDAA/CRYPTO');sha=lambda b:hashlib.sha256(b).hexdigest();p=R/'_wf/codex-01a187fc/run_stdlib3148_typing_source_input_20261117_r3.py';b=p.read_bytes();assert sha(b)=='57bda80f92086d26f63cb44922c9d99c526cbbd898942adc01c7b6ae9db6a9c0';s=b.decode('utf-8')
head='728eb914894c75f79c0d9c050ecfb8d3e88b5c27';tree=subprocess.check_output(['git','rev-parse',head+'^{tree}'],cwd=R,text=True).strip();s=s.replace("HEAD='e9c1083dcebcb079fac68d96f582122b54e0ee4b'","HEAD="+repr(head)).replace("TREE='e3645c91ec5fa29f9ca2c4ddc269f28dc6b9c87d'","TREE="+repr(tree)).replace('p5-stdlib3148-typing-input-b3','p5-factory-r16-first23-a').replace('p5-stdlib3148-typing-input/DIAG-P5-STDLIB3148-TYPING-INPUT-B3','p5-factory-r16-first23/DIAG-P5-FACTORY-R16-FIRST23-A').replace('DIAG-P5-STDLIB3148-TYPING-INPUT-B3','DIAG-P5-FACTORY-R16-FIRST23-A')
start=s.index('CHILD = ');stop=s.index("with (N/'OUTER.stdout.log')",start)
selectors=[
'tests/unit/risk/test_native_paper_entry_kernel.py::test_unowned_legacy_engine_keeps_original_collection_without_native_financial_join',
'tests/unit/service/test_native_paper_inputs.py::test_issued_engine_authenticates_before_source_lookup_or_candidate_hash',
'tests/unit/service/test_native_paper_inputs.py::test_unissued_provider_row_refuses_before_donated_closure_values_length',
'tests/unit/service/test_native_paper_inputs.py::test_funding_code_donation_at_original_quote_return_refuses_before_funding_call',
'tests/unit/service/test_native_paper_inputs.py::test_constructor_transport_replacement_refuses_before_its_self_getter',
'tests/unit/service/test_native_paper_inputs.py::test_earlier_store_publication_survives_import_order_and_refuses_cold_aliases',
'tests/unit/service/test_native_paper_inputs.py::test_real_factory_reduction_captures_once_without_public_reads_or_financial_write',
'tests/unit/service/test_native_paper_inputs.py::test_real_factory_bad_entry_callback_refuses_entry_but_cannot_block_close',
'tests/unit/service/test_native_paper_inputs.py::test_real_factory_censuses_every_book_key_before_any_public_refresh',
'tests/unit/service/test_native_paper_inputs.py::test_real_factory_health_uses_earlier_source_core_owner_and_rejects_same_clock_swap']
block='SELECTORS='+repr(tuple(selectors))+'''
literal_inputs={};total_cases=0
for selector in SELECTORS:
    name,function=selector.split('::');raw=(F/name).read_bytes();module=ast.parse(raw.decode('utf-8'))
    nodes=[n for n in module.body if isinstance(n,(ast.FunctionDef,ast.AsyncFunctionDef)) and n.name==function];assert len(nodes)==1
    count=1
    for d in nodes[0].decorator_list:
        assert isinstance(d,ast.Call) and isinstance(d.func,ast.Attribute) and d.func.attr=='parametrize' and len(d.args)>=2
        names=ast.literal_eval(d.args[0]);assert 'request' not in ({x.strip() for x in names.split(',')} if isinstance(names,str) else set(names))
        count*=len(ast.literal_eval(d.args[1]))
    for n in ast.walk(module):
        if isinstance(n,ast.Call) and isinstance(n.func,ast.Attribute) and n.func.attr=='parametrize' and n.args:
            names=ast.literal_eval(n.args[0]);assert 'request' not in ({x.strip() for x in names.split(',')} if isinstance(names,str) else set(names))
    literal_inputs[selector]={'line':nodes[0].lineno,'sha256':sha(raw),'cases':count};total_cases+=count
assert len(literal_inputs)==10 and total_cases==23
dump('START.json',{'head':HEAD,'tree':TREE,'label':LABEL,'selectors':literal_inputs,'literal_request_absent':True,'expected_cases':23,'wrapper_sha256':WSHA,'gate_sha256':GATE_SHA,'scope':'DIAGNOSTIC_FIRST_NEW19_AND_ACTUAL_CHANGED_DEPENDENCY_ORIGINAL4','source_integration':'bee8082990d4004c6c3485c7f9a323e81af1428a7615dafbf81eb67d8aadc912','review':'5660af570f64e9aee8f87c79a23e2ee7b469b7bda7c1466e9c312f651582c01c','actual_type4':'c75b2a1458e0457953a45bfbd80842e3e115b1e60f0e3b610b5a28dbe08ff45d','affected4_reason':'Store issuing constructor/Core owner/issued RiskEngine precollection/newNativeInputs7 path changed; no existing pass claimed on this source. Actual reduction/close-vsENTRY/fullkeycensus/genuineCore-owner controls.'})
'''
s=s[:start]+block+s[stop:]
a="'--diagnostic','run','--label',LABEL,'--','python','-I','-c',CHILD";z="'--diagnostic','pytest','--leg','A','--label',LABEL,'--',*SELECTORS";assert s.count(a)==1;s=s.replace(a,z).replace("'target_file':'typing.py',","'expected_cases':23,")
ast.parse(s);p=R/'_wf/codex-01a187fc/run_factory_actual23_20261117.py';assert not p.exists();p.write_bytes(s.encode('utf-8'));print('RUNNER',sha(p.read_bytes()),'HEAD',head,'TREE',tree,flush=True)
