"""Stdlib terminal causal artifact audit; no product imports or test rerun."""
import ast
import base64
import hashlib
import json
from pathlib import Path
import re
import xml.etree.ElementTree as ET

BASE=Path(__file__).resolve().parent
ROOT=Path('C:/Users/NSDAA/CRYPTO')
RUN=BASE/'causal-runtime/run0001'
sha=lambda p:hashlib.sha256(p.read_bytes()).hexdigest()
read=lambda p:json.loads(p.read_bytes())
digest=lambda value:hashlib.sha256(value).hexdigest()
packet_path=BASE/'causal-seven-completed-packet-v1.json'
assert sha(packet_path)=='ae46e37249d021f52bda13fb83851d702854dd4961dfbb859aa3da53462c0d7b'
packet=read(packet_path)
assert len(packet['evidence_pins'])==243
for rel,h in packet['evidence_pins'].items():assert sha(BASE/rel)==h,(rel,'new evidence')
for field,expected_count in (('original_static_packet',90),('fresh52_four_packet',66)):
    ref=packet[field]
    assert sha(BASE/ref['path'])==ref['sha256']
    old=read(BASE/ref['path'])
    assert len(old['evidence_pins'])==expected_count
    for rel,h in old['evidence_pins'].items():assert sha(BASE/rel)==h,(rel,'prior closed evidence')
plan=read(BASE/'causal-seven-metadata-v1.json')
assert sha(BASE/'causal-seven-metadata-v1.json')==packet['metadata_recipe_sha256']=='9873dcb38a332091cdaf068eb9db4f27226e4353f5e17759e19803067ade1989'
assert sha(BASE/'causal-runtime-root-grant-20261022.json')==packet['release_sha256']=='600aac9276e08acdb9b594e00c3d76e1a72a787e4efb84fc0a3bd766587db0ae'
grant=read(BASE/'causal-runtime-root-grant-20261022.json')
assert grant['status']=='ROOT_GRANT_PRIVATE_TEST_ONLY_FINITE7_CAUSAL_AMD64_B' and grant['causal_metadata_sha256']==packet['metadata_recipe_sha256']
assert sha(BASE/'run_causal_seven_v1.py')==plan['guarded_host']['sha256']=='492aa5c997e7ea12b192ef7970fdfb8d7780cbb3e2b0732ba394e06b2e14432a'
assert sha(BASE/'run_causal_inner_v1.py')==plan['prepared_inner']['sha256']=='3a12fe631faa66bacca985e671ffe2bab29ba04a40c33d47968167b3d21f92db'
terminal=read(RUN/'terminal.json')
assert terminal['status']=='FINITE7_TERMINAL_NEEDS_DUAL_CAUSAL_AUDIT' and len(terminal['records'])==7 and not terminal['baseline52_rerun']
assert terminal['metadata_sha256']==packet['metadata_recipe_sha256'] and terminal['release_sha256']==packet['release_sha256']
pins=plan['source24_baseline_pins'];fixture=plan['fixture_path'];test=plan['unchanged_test_path']
assert len(pins)==24
inventory=lambda folder:{p.relative_to(folder).as_posix():sha(p) for p in folder.rglob('*') if p.is_file()}
assert inventory(BASE/'source')==pins
for rel,h in pins.items():
    if rel not in (fixture,test):assert sha(ROOT/rel)==h
base_raw=(BASE/'source'/fixture).read_bytes()
base_tree=ast.parse(base_raw)
defs=lambda tree:{n.name:ast.dump(n) for n in tree.body if isinstance(n,(ast.FunctionDef,ast.ClassDef))}
base_defs=defs(base_tree)
baseline_peer=BASE/'fresh-four-runtime-independent-peer-r11-v1.json'
assert sha(baseline_peer)==packet['fresh52_four_packet']['peer_completed_review_sha256']=='eeaa8fc280441153694601c4fe25fc1bc5ea0140503b6f48e0f2b35ea5ce3000'
baseline=read(baseline_peer)
assert baseline['same52_ids_all_four'] and len(baseline['actual_unique_nodeids'])==52
assert not baseline['actual_B8_or_CFE_S01_acceptance']
image='sha256:b04f04597a1f5fc35beac8ef4b61a2d8080135fdaf3740d476cf50b22d3c70ba'
attribution={
 'CF01_header_omitted':('assert answer.request_frame_sha256 == hashlib.sha256(sent[0]).hexdigest()','Full-frame request digest equality is the first failed oracle; returned frame and genuine positive path otherwise completed. Later response/hash/output assertions receive no mutant credit.'),
 'CF02_mutable_DTO_port':('GroundingContractError: grounding contract refused: UNAVAILABLE','Genuine positive boundary call refuses UNAVAILABLE. Exact source change supplies BrainCallRequest to the original bytes-asserting port. Only this source argument change plus fixed positive-call refusal is credited; no observed downstream decode/result/hash assertion or independently exposed internal assertion trace is invented.'),
 'CF03_account_identity_neutralized':('DID NOT RAISE GroundingContractError','Original validator sees only a copied account-repaired valid result; original wrong-account request/response remain. The original required-refusal context did not raise; no fake Parsed or replacement parser introduced.'),
 'CF05_fabricated_port_abstain':('DID NOT RAISE GroundingContractError','Deliberate fully specified synthetic ABSTAIN mutation returns instead of the original required port-error refusal. No incidental constructor TypeError; zero hashes/timestamps exist only in this faulty mutant and confer no facts. Later error-cleanup/reuse checks not reached.'),
 'CF06_port_donates_validation_code':("assert 'IDENTITY' == 'UNAVAILABLE'",'First failed original error-code oracle detects PORT donation. No later original traceback/context/privacy assertions get mutant-run credit.'),
 'CF07_predecode_cap_removed':('AssertionError: assert 1 == 0','First failed decoder-reach oracle observes checked_decode count1 instead of0. Original exact byte type and original decoder cap remain; the wrapper asserts before original decoding, so no overlimit original parser acceptance or decoding is claimed.'),
}
rows=[]
for case,term in zip(plan['recipes'],terminal['records'],strict=True):
    ident=case['id'];target=case['target'];folder=RUN/ident
    assert term['id']==ident and target in baseline['actual_unique_nodeids']
    assert read(folder/'case.json')==case
    changed=base_raw
    for action in case['recipe']:
        old,new=action['before_utf8'].encode(),action['after_utf8'].encode()
        assert action['kind']=='exact_literal_bytes' and changed.count(old)==action['required_count']==1
        changed=changed.replace(old,new,1)
    assert digest(changed)==case['expected_mutant_fixture_sha256']
    expected=pins|{fixture:digest(changed)}
    assert inventory(folder/'source')==expected==read(folder/'pins.json')
    assert (folder/'source'/fixture).read_bytes()==changed
    tree=ast.parse(changed)
    assert digest(ast.dump(tree,include_attributes=False).encode())==case['whole_mutant_AST_sha256']
    current_defs=defs(tree)
    assert set(current_defs)==set(base_defs)
    assert [n for n in base_defs if base_defs[n]!=current_defs[n]]==['_exchange_closed']
    receipt=read(folder/'receipt.json');start=read(folder/'start.json')
    assert sha(folder/'receipt.json')==term['receipt_sha256']
    assert receipt['source_stable'] and receipt['originals_stable'] and receipt['single_exact_ID'] and not receipt['incidental_type_import_error']
    assert receipt['source_before']==receipt['source_after']==expected==start['source_pins']
    assert sha(folder/'run_inner.py')==start['inner_sha256']==plan['prepared_inner']['sha256']
    assert start['host_sha256']==plan['guarded_host']['sha256'] and start['metadata_sha256']==packet['metadata_recipe_sha256'] and start['release_sha256']==packet['release_sha256']
    command=start['command']
    assert command[:4]==['docker','run','--rm','--pull=never']
    for flag,value in (('--platform','linux/amd64'),('--network','none'),('--user','1000:1000'),('--memory','512m'),('--pids-limit','128'),('--cap-drop','ALL'),('--security-opt','no-new-privileges'),('--workdir','/prototype'),('--entrypoint','/opt/venv/bin/python')):
        assert command[command.index(flag)+1]==value
    assert '--read-only' in command and '--privileged' not in command
    assert [command[n+1] for n,arg in enumerate(command) if arg=='--mount']==['type=bind,source='+str(folder/'source')+',target=/prototype,readonly','type=bind,source='+str(folder)+',target=/control,readonly']
    assert [command[n+1] for n,arg in enumerate(command) if arg=='--env']==['PYTHONUTF8=1','LANG=C.UTF-8','TZ=UTC']
    assert command[command.index(image)+1:]==['-I','-B','-X','utf8=1','/control/run_inner.py','B','x86_64',target]
    stdout=(folder/'stdout.txt').read_bytes();stderr=(folder/'stderr.txt').read_bytes()
    assert not stderr and digest(stdout)==receipt['stdout_sha256'] and digest(stderr)==receipt['stderr_sha256']
    text=stdout.decode('utf-8')
    markers={}
    for name in ('FRAME_START','FRAME_RESULT','FRAME_HOOK_BASE64','FRAME_XML_BASE64'):
        values=[line[len(name)+1:] for line in text.splitlines() if line.startswith(name+' ')]
        assert len(values)==1
        markers[name]=values[0]
    initial=json.loads(markers['FRAME_START']);proof=json.loads(markers['FRAME_RESULT']);hook=read(folder/'hook.json')
    assert proof==receipt['proof']
    assert initial['pytest_args']==['--rootdir=/tmp/source','-vv','--strict-markers','--strict-config','-o','verbosity_assertions=2','--junitxml=/tmp/frame-junit.xml',target]
    assert initial['source_pins']==expected and initial['utf8_mode']==1 and initial['home']=='/home/tester' and initial['uid']==1000 and initial['LANG']=='C.UTF-8' and initial['TZ']=='UTC' and initial['platform']=='x86_64'
    assert base64.b64decode(markers['FRAME_HOOK_BASE64'],validate=True)==(folder/'hook.json').read_bytes()
    assert base64.b64decode(markers['FRAME_XML_BASE64'],validate=True)==(folder/'junit.xml').read_bytes()
    assert hook['collected']==[target] and not hook['deselected'] and all(r['outcome']=='passed' for r in hook['collection_reports'])
    survivor=ident=='CF04_extra_response_verb'
    code=int(not survivor);outcome='passed' if survivor else 'failed'
    assert receipt['exit']==hook['pytest_return']==hook['session_exit']==proof['exit']==proof['session_exit']==code
    assert [(r['nodeid'],r['when'],r['outcome']) for r in hook['reports']]==[(target,'setup','passed'),(target,'call',outcome),(target,'teardown','passed')]
    assert proof['reports']==hook['reports'] and proof['collected']==proof['unique']==1 and proof['call_passed']==int(survivor)
    assert proof['source_before']==proof['source_after']==expected and proof['python']=='3.14.8' and proof['platform']=='x86_64' and proof['leg']=='B' and proof['uid']==1000 and proof['home']=='/home/tester'
    assert proof['no_core_or_harness_import'] and proof['original_conftest_absent']
    assert proof['hook_sha256']==sha(folder/'hook.json') and proof['xml_sha256']==sha(folder/'junit.xml')
    vv=re.findall(r'^(tests/unit/brain/test_framed_exchange_boundary\.py::\S+) (FAILED|PASSED)',text,re.M)
    assert vv==[(target,outcome.upper())] and 'collected 1 item' in text
    xml=ET.parse(folder/'junit.xml');suites=list(xml.iter('testsuite'));cases=list(xml.iter('testcase'));failures=list(xml.iter('failure'))
    assert len(suites)==len(cases)==1 and len(failures)==code
    assert {k:suites[0].get(k) for k in ('tests','errors','failures','skipped')}=={'tests':'1','errors':'0','failures':str(code),'skipped':'0'}
    assert cases[0].get('classname')=='tests.unit.brain.test_framed_exchange_boundary' and test+'::'+cases[0].get('name')==target
    failure=None if survivor else failures[0].text
    if survivor:
        conclusion='Zero kill credit: widened CALL_CANCEL admission still reaches independent exact BrainCallResult guard and original wrong-verb refusal assertions all pass for the selected target only. No second guard removed; not a global equivalence or isolation proof.'
        excerpt=[]
    else:
        needle,conclusion=attribution[ident]
        assert needle in failure and failure in text
        assert 'TypeError:' not in failure and 'ImportError:' not in failure and 'ModuleNotFoundError:' not in failure
        excerpt=[line[:350] for line in failure.splitlines() if line.startswith(('>','E ','tests/'))][-14:]
    rows.append({'id':ident,'target':target,'receipt_sha256':sha(folder/'receipt.json'),'mutant_fixture_sha256':expected[fixture],'selected_call_outcome':outcome,'functional_kill_credit':not survivor,'source_and_first_oracle_only_attribution':conclusion,'first_failure_bounded_excerpt':excerpt,'full_XML_failure_text_sha256':None if failure is None else digest(failure.encode()),'later_unreached_assertions_credit':False,'baseline52_rerun':False})
assert inventory(BASE/'source')==pins
assert sum(r['functional_kill_credit'] for r in rows)==6
result={'status':'CLOSED_INDEPENDENT_PRIVATE_FRAME_CAUSAL7_SIX_FIRST_ORACLES_ONE_SURVIVOR','reviewer':'/root/r11_feasibility','packet_sha256':sha(packet_path),'evidence243_prior90_prior66_all_exact':True,'metadata_sha256':packet['metadata_recipe_sha256'],'root_release_sha256':packet['release_sha256'],'full_host_and_inner_read':True,'source24_baseline_each_snapshot23unchanged_and_exact_mutant_reconstructed':True,'each_selected_ID_vv_hook_XML_setup_call_teardown_agree':True,'new_case_executions':7,'unique_selected_target_IDs':len({r['target'] for r in rows}),'functional_first_oracle_kills':6,'CF04_survivor_zero_kill_credit':True,'collection_setup_teardown_error_skip_deselect':0,'baseline52_rerun':False,'same_selected_baselineIDs_already_passed_four_legs':True,'rows':rows,'findings':[],'bounded_private_fixture_causal_evidence_eligible':True,'actual_B8_or_CFE_S01_or_full_R11_acceptance':False,'limits':'Private fake byte port only; no mutation score or real provider/delivery/time/readiness/admission/journal/risk/quorum/execution authority. Closed errors deliberately hide internal foreign frames; CF02 attribution is exact source argument plus observed positive-path UNAVAILABLE only. CF07 credits checked decoder reach, not original overlimit decoding. Full large synthetic raw preserved/hash-bound; report excerpts clipped without modifying evidence. No reviewer import/collection/runtime/rerun or actual/HF/SAME2/Git/sync write.','auditor_sha256':sha(Path(__file__))}
out=BASE/'causal-seven-completed-independent-peer-r11-v1.json'
assert not out.exists()
out.write_bytes((json.dumps(result,indent=2)+'\n').encode())
print(json.dumps({'path':str(out),'sha256':sha(out),'kills':6,'survivors':1,'status':result['status']}))
