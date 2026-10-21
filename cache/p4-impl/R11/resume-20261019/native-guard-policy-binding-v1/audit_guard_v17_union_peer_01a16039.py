"""Independent local terminal159 plus preserved52 ID/source reconciliation."""
import ast
import hashlib
import json
import os
import re
import stat
from collections import Counter
from pathlib import Path

BASE=Path(__file__).resolve().parent
ROOT=BASE.parents[4]
RUN=ROOT/'.cache/linux-gate/R11-GUARD-BINDING-REPAIRED159/run-0001'
OLD=ROOT/'.cache/linux-gate/R11-GUARD-BINDING-FOCUSED211/run-0001/run.log'
OUT=BASE/'guard-v17-union211-runtime-peer-01a16039.json'
sha=lambda p:hashlib.sha256(p.read_bytes()).hexdigest()


def main():
    assert not OUT.exists()
    paths=[RUN/'run.log',RUN/'summary.json',BASE/'repaired159-host-start-v1.json',BASE/'repaired159-host-result-v1.json',BASE/'candidate-bundle-v17-pinned.json',BASE/'prototype-before-d992815e-v1.json',BASE/'run_repaired159_linux_v17.py',BASE/'run_repaired159_host_v17.py',OLD,BASE/'guard-v14-terminal-red-peer-01a16039.json',BASE/'guard-v17-fixture-delta-peer-01a16039.json',BASE/'guard-v14-independent-full-ast-peer-01a16039.json',BASE/'cache-v17-union211-completed-audit-v1.json']
    pins={str(p.relative_to(ROOT)):sha(p) for p in paths}
    assert sha(paths[4])=='f59573c704d0dac867328f6831a02fc950fdb45276519e1c7d1f7b2e0d6205b8'
    assert sha(paths[5])=='00fa6a2f817240963ad1b19de03a869ae86045c70e401fdee78ef912bd163b46'
    assert sha(paths[9])=='b1cc41581cd5a11d666c1e191af96ee580ebb5805ff14b34dc3cd38295d3de71'
    assert sha(paths[10])=='766880728b3af76d4ec3a3e7e4fd310da0700de2a917ede8d5950adadc85f2ea'
    assert sha(paths[11])=='0409b1c5b90fbd92be31008e0be9d0f3ad63de6e02bd628688beb42c797551c9'
    assert sha(paths[12])=='ea4de7c50cd01594761e4830d11471589bbc966e68df2859bac2883dc9f538e2'
    summary=json.loads(paths[1].read_bytes());start=json.loads(paths[2].read_bytes());host=json.loads(paths[3].read_bytes());bundle=json.loads(paths[4].read_bytes());freeze=json.loads(paths[5].read_bytes());oldpeer=json.loads(paths[9].read_bytes())
    assert host['exit']==0 and host['actual968_same2_inventory969_exact_after'] is True
    assert host['start_receipt_sha256']==sha(paths[2])
    assert start['inner_helper_sha256']==sha(paths[6]) and start['host_helper_sha256']==sha(paths[7])
    assert start['bundle_sha256']==sha(paths[4]) and start['freeze_sha256']==sha(paths[5])
    assert start['image']=='sha256:b04f04597a1f5fc35beac8ef4b61a2d8080135fdaf3740d476cf50b22d3c70ba'
    args=start['normal_docker_argv'];assert args[args.index('--network')+1]=='none' and args[args.index('--memory')+1]=='4g' and args[args.index('--user')+1]=='1000:1000'
    text=paths[0].read_bytes().decode('utf-8');oldtext=OLD.read_bytes().decode('utf-8')
    assert oldpeer['input_literal_raw_pins'][str(OLD.relative_to(ROOT))]==sha(OLD)
    entries=[line for line in text.splitlines() if line.startswith('GUARD-REPAIRED159-RESULT ')];assert len(entries)==1
    outer=json.loads(entries[0].split(' ',1)[1]);inner=outer['receipt'];canonical=(json.dumps(inner,indent=2)+'\n').encode()
    assert hashlib.sha256(canonical).hexdigest()==outer['sha256']
    report=inner['pytest_report'];assert inner['pytest_exit']==report['exit_status']==0 and report['outcomes']=={'passed':159} and not report['failures'] and not report['skips'] and report['deselected']==0
    assert inner['expected_cases']==159 and inner['bundle_sha256']==sha(paths[4]) and inner['freeze_sha256']==sha(paths[5]) and all(inner['source_stable'].values())
    assert re.findall(r'collected (\d+) items',text)==['159']
    parse_ids=lambda raw:re.findall(r'^(tests/\S+) (PASSED|FAILED)\s*$',raw,re.MULTILINE)
    cases=parse_ids(text);assert len(cases)==159 and all(outcome=='PASSED' for name,outcome in cases)
    actual={name for name,outcome in cases};assert len(actual)==159
    previous={name for name,outcome in parse_ids(oldtext) if outcome=='PASSED'};assert len(previous)==52 and previous==set(oldpeer['passed_unique'])
    assert not actual&previous
    union=actual|previous;assert len(union)==211
    counts=Counter(name.split('::',1)[0] for name in union)
    expected={'tests/unit/ctl/test_native_guard_policy_binding.py':56,'tests/unit/ctl/test_native_risk_policy_binding.py':38,'tests/unit/ctl/test_paper_fee_wiring.py':28,'tests/unit/ctl/test_native_risk_config_source.py':35,'tests/unit/ctl/test_stage_a_wiring.py':47,'tests/unit/ctl/test_paper_guard_wiring.py':7}
    assert dict(counts)==expected
    selected={name.split('::',1)[1].split('[',1)[0] for name in union if name.startswith('tests/unit/ctl/test_paper_guard_wiring.py::')}
    assert selected=={'test_actual_publication_after_guard_prepare_preserves_the_winner_and_refuses_rebase','test_actual_market_only_publication_before_guard_cas_preserves_the_winner','test_actual_market_only_publication_after_activation_keeps_guard_current','test_current_financial_and_config_changes_fail_closed_without_erasing_history','test_historical_duplicate_and_sticky_close_use_no_current_source_or_factory'}
    assert summary['verdict']=='GREEN' and summary['steps']['run']['exit']==0
    assert len(freeze['pins'])==968 and len(freeze['shared_memory_pins'])==2
    for name,pin in freeze['pins'].items():assert sha(ROOT/name)==pin,name
    extras=freeze['ignored_extra_file_pins_hash_only_no_config_content'];assert set(extras)=={'.claude/settings.local.json'}
    for name,pin in extras.items():assert sha(ROOT/name)==pin,name
    for name,pin in freeze['shared_memory_pins'].items():assert sha(Path(name))==pin,name
    pruned={'.git','.venv','.cache','_wf','.pytest_cache','.hypothesis','.import_linter_cache','__pycache__','.mypy_cache','.ruff_cache'};inventory=set()
    def refuse(error):raise error
    for folder,dirs,names in os.walk(ROOT,onerror=refuse,followlinks=False):
        dirs[:]=[d for d in dirs if d not in pruned]
        for name in names:
            p=Path(folder)/name;assert stat.S_ISREG(p.lstat().st_mode),str(p);inventory.add(p.relative_to(ROOT).as_posix())
    assert inventory==set(freeze['pins'])|set(extras)
    candidate_pins={}
    for name,row in bundle['paths'].items():
        assert sha(Path(row['candidate']))==row['candidate_sha256'];candidate_pins[name]=row['candidate_sha256']
    proof=json.loads(paths[10].read_bytes());assert proof['bundle_sha256']==sha(paths[4]) and proof['whole_module_AST_exact_after_only_literal_first_commit_sequence_inverse'] is True
    for path,pin in pins.items():assert sha(ROOT/path)==pin,path
    result={'status':'CLEAR_OBSERVED_CACHE_159_PLUS_EXACT_REUSED52_UNIQUE211_CAUSAL_CLOSURE_PENDING','reviewer':'worker_failure_review / 01a16039','input_literal_raw_pins':pins,'candidate7_pins':candidate_pins,'inner_canonical_sha256':outer['sha256'],'inner_canonical_bytes':len(canonical),'actual_repaired_report':report,'actual_repaired_collected':159,'actual_repaired_passed_ids':sorted(actual),'exact_reused52_ids':sorted(previous),'overlap':[],'unique_union':211,'union_counts_by_module':dict(counts),'union_ids':sorted(union),'claim_scope':'159 were collected and executed on frozen v17.52 passed on frozen v14 and are reused only through precise source6 byte identity and complete test-module AST reuse outside the one repaired test, which was freshly run among159. No single211 run or old RED relabel is claimed. Original RED176collected/52pass1fail and v15/v16 unexecuted epochs remain preserved.','selected_old_cases':'Five named original guard functions produced7 actual passing IDs; all38 risk/28 fee/35 nativeconfig/47StageA IDs are present. Added clock/market/rejected controls and repaired independently approved financial case passed in actual159.','environment':{'image':start['image'],'memory':'4g','network':'none','user':'1000:1000','python':summary['python'],'machine':summary['machine'],'max_rss_kib':summary['max_rss_kib'],'run_seconds':summary['steps']['run']['seconds']},'preservation':{'independent_actual968_plus_named_extra_inventory969_exact_now':True,'independent_same_existing_memory2_exact_now':True,'independent_candidate7_exact_now':True,'inner_work969_source968_attestation':inner['source_stable'],'all_inputs_unchanged_during_this_audit':True,'direct_post_teardown_container_inspection':False},'limits':'Independent source/full AST review and local runtime union only. No repeated tests/product imports/vendor/SSH/source/docs/memory/git/manifest writes. This is not an authoritative full project gate or protection against arbitrary Python closure/private graph rewriting. Root-requested causal old-source/mutant closure remains pending; actual adoption remains root-owned.','helper_sha256':sha(Path(__file__)),'causal_closure_clearance':False,'actual_adoption_clearance':False}
    OUT.write_text(json.dumps(result,indent=2)+'\n',encoding='utf-8',newline='\n')
    print(json.dumps({'receipt':str(OUT),'sha256':sha(OUT),'actual159':159,'reused52':52,'unique_union':211,'causal_pending':True}))


if __name__=='__main__':main()
