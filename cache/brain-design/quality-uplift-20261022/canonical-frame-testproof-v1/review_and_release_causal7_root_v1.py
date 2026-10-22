"""Review exact in-memory recipes and authorize seven private single-target executions."""
import ast
import hashlib
import json
from pathlib import Path

here=Path(__file__).resolve().parent
sha=lambda p:hashlib.sha256(p.read_bytes()).hexdigest()
load=lambda p:json.loads(p.read_bytes())
metadata=here/'causal-seven-metadata-v1.json'
assert sha(metadata)=='9873dcb38a332091cdaf068eb9db4f27226e4353f5e17759e19803067ade1989'
p=load(metadata); pins=p['source24_baseline_pins']; assert len(pins)==24
assert all(sha(here/'source'/n)==d for n,d in pins.items())
assert all(sha(here/n)==d for n,d in p['completed_root_peer_pins'].items())
assert sha(here/'fresh-four-runtime-packet-v1.json')==p['fresh_four_packet_sha256']
hooks=list((here/'fresh-runtime/run0001').glob('*/hook.json')); assert len(hooks)==4
observed=[load(f)['collected'] for f in hooks]
assert all(len(ids)==len(set(ids))==52 for ids in observed)
assert all(set(ids)==set(observed[0]) for ids in observed)
for pin in ['prepared_inner','guarded_host']: assert sha(here/p[pin]['path'])==p[pin]['sha256']
raw=(here/'source'/p['fixture_path']).read_bytes(); tree=ast.parse(raw)
definitions=lambda t:{n.name:ast.dump(n,include_attributes=False) for n in t.body if isinstance(n,ast.FunctionDef|ast.ClassDef)}
original=definitions(tree); rows=[]
assert len(p['recipes'])==7
for case in p['recipes']:
    assert all(case['target'] in ids for ids in observed)
    changed=raw
    for step in case['recipe']:
        old,new=step['before_utf8'].encode(),step['after_utf8'].encode()
        assert changed.count(old)==step['required_count']==1
        changed=changed.replace(old,new,1)
    assert hashlib.sha256(changed).hexdigest()==case['expected_mutant_fixture_sha256']
    other=ast.parse(changed); changeddefs=definitions(other)
    assert set(original)==set(changeddefs)
    assert [n for n in original if original[n]!=changeddefs[n]]==['_exchange_closed']
    assert hashlib.sha256(ast.dump(other,include_attributes=False).encode()).hexdigest()==case['whole_mutant_AST_sha256']
    old_nondefs=[ast.dump(n,include_attributes=False) for n in tree.body if not isinstance(n,ast.FunctionDef|ast.ClassDef|ast.Import|ast.ImportFrom)]
    new_nondefs=[ast.dump(n,include_attributes=False) for n in other.body if not isinstance(n,ast.FunctionDef|ast.ClassDef|ast.Import|ast.ImportFrom)]
    assert old_nondefs==new_nondefs
    oldimports=[ast.dump(n,include_attributes=False) for n in tree.body if isinstance(n,ast.Import|ast.ImportFrom)]
    newimports=[ast.dump(n,include_attributes=False) for n in other.body if isinstance(n,ast.Import|ast.ImportFrom)]
    if case['id']!='CF05_fabricated_port_abstain': assert oldimports==newimports
    else: assert case['new_import_names_only']==['ProviderId','BrainReason','CallOutcome','CallUsage']
    rows.append({'id':case['id'],'target_observed_PASS_in_all_four_closed_legs':True,'reconstructed_SHA_and_whole_AST_exact':True,'changed_definition':'_exchange_closed','extra_existing_model_imports_only':case.get('new_import_names_only',[]),'prediction_not_kill_credit':case['predicted_outcome'],'expected_oracle':case['oracle']})
review=here/'causal7-metadata-completed-root-review-v1.json'; assert not review.exists()
review.write_text(json.dumps({'status':'ROOT_REVIEWED_FINITE7_PRIVATE_METADATA_NOT_EXECUTED','metadata_sha256':sha(metadata),'source24_and_unchanged_test_exact':True,'rows':rows,'CF04_expected_survivor':'Retained exact BrainCallResult guard still refuses CALL_CANCEL; zero kill credit, no second guard disabled.','CF02_limit':'Positive port contract failure must be assessed from source plus actual raw fixed refusal, not invented successful downstream parsing.','CF05_limit':'Invented zero-time/hash typed ABSTAIN exists solely as the mutant fault; no production authority.','baseline52_rerun':False,'runtime_yet':False},indent=2)+'\n',encoding='utf-8')
grant=here/'causal-runtime-root-grant-20261022.json'; assert not grant.exists()
grant.write_text(json.dumps({'status':'ROOT_GRANT_PRIVATE_TEST_ONLY_FINITE7_CAUSAL_AMD64_B','causal_metadata_sha256':sha(metadata),'root_metadata_review_sha256':sha(review),'closed_root_peer_pins':p['completed_root_peer_pins'],'concurrency':'Kernel10 terminal/dualaudit CLOSED. Exactly ONE cache functional container at a time. Seven fresh immutable AMD64-B containers sequential, one unchanged observed-PASS target each.','stop':'Any source drift/import/setup/infrastructure/incidental TypeError stops. Functional failure requires raw original oracle review, not exit1 alone. Preserve survivors/equivalents with zero kill credit.','baseline_reruns':0,'actual_production_HF_SAME2_git_router_accounts_models_edited':False,'no_further_runtime_after7':True},indent=2)+'\n',encoding='utf-8')
print(json.dumps({'root_review_sha256':sha(review),'grant':str(grant),'grant_sha256':sha(grant)}))
