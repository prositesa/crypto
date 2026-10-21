"""Local terminal raw/source audit only; never imports or runs product/tests."""
import hashlib
import json
import os
import re
import stat
from pathlib import Path

BASE=Path(__file__).resolve().parent
ROOT=BASE.parents[4]
RUN=ROOT/'.cache/linux-gate/R11-GUARD-BINDING-FOCUSED211/run-0001'
OUT=BASE/'guard-v14-terminal-red-peer-01a16039.json'
sha=lambda p:hashlib.sha256(p.read_bytes()).hexdigest()


def main():
    assert not OUT.exists()
    paths=[RUN/'run.log',RUN/'summary.json',BASE/'focused211-host-start-v1.json',BASE/'focused211-host-result-v1.json',BASE/'candidate-bundle-v14-pinned.json',BASE/'prototype-before-d992815e-v1.json',BASE/'run_focused211_linux_v14.py',BASE/'run_focused211_host_v14.py']
    pins={str(p.relative_to(ROOT)):sha(p) for p in paths}
    summary=json.loads(paths[1].read_bytes());start=json.loads(paths[2].read_bytes());host=json.loads(paths[3].read_bytes());bundle=json.loads(paths[4].read_bytes());freeze=json.loads(paths[5].read_bytes())
    assert sha(paths[4])=='ec981488d6bb7ff50ea5fdb3fc718f8c5334a64ea8d1358793600cb2c82c3300'
    assert sha(paths[5])=='00fa6a2f817240963ad1b19de03a869ae86045c70e401fdee78ef912bd163b46'
    assert host['exit']==1 and host['actual968_same2_inventory969_exact_after'] is True
    assert host['start_receipt_sha256']==sha(paths[2])
    assert start['inner_helper_sha256']==sha(paths[6]) and start['host_helper_sha256']==sha(paths[7])
    assert start['bundle_sha256']==sha(paths[4]) and start['freeze_sha256']==sha(paths[5])
    assert start['image']=='sha256:b04f04597a1f5fc35beac8ef4b61a2d8080135fdaf3740d476cf50b22d3c70ba'
    args=start['normal_docker_argv'];assert '--network' in args and args[args.index('--network')+1]=='none' and args[args.index('--memory')+1]=='4g'
    text=paths[0].read_bytes().decode('utf-8')
    lines=[s for s in text.splitlines() if s.startswith('GUARD-FOCUSED211-RESULT ')];assert len(lines)==1
    embedded=json.loads(lines[0].split(' ',1)[1]);inner=embedded['receipt']
    canonical=(json.dumps(inner,indent=2)+'\n').encode();assert hashlib.sha256(canonical).hexdigest()==embedded['sha256']
    assert inner['pytest_exit']==1 and inner['pytest_report']['exit_status']==1
    report=inner['pytest_report'];assert report['outcomes']=={'failed':1,'passed':52} and report['deselected']==0 and not report['skips']
    assert all(inner['source_stable'].values()) and inner['bundle_sha256']==sha(paths[4]) and inner['freeze_sha256']==sha(paths[5])
    assert inner['expected_cases']==211
    collection=re.findall(r'collected (\d+) items',text);assert collection==['176'],collection
    outcomes=re.findall(r'^(tests/\S+) (PASSED|FAILED)\s*$',text,re.MULTILINE)
    assert len(outcomes)==53 and len({name for name,outcome in outcomes})==53
    passed=[name for name,outcome in outcomes if outcome=='PASSED'];failed=[name for name,outcome in outcomes if outcome=='FAILED']
    assert len(passed)==52 and len(failed)==1 and all(name.startswith('tests/unit/ctl/test_native_guard_policy_binding.py::') for name in passed+failed)
    bad='tests/unit/ctl/test_native_guard_policy_binding.py::test_a_new_verified_positive_cannot_reuse_the_old_financial_anchor'
    assert failed==[bad] and report['failures'][0]['id']==bad
    assert report['failures'][0]['fingerprint']=='c73d2c07d09dcadbbf9ad487da943d6ee80f4333c55711ad10805aaa426df5be'
    assert report['failures'][0]['lines']==["E   AssertionError: (<RiskCode.POSITION_CONFLICT: 'RISK.POSITION_CONFLICT'>,)"]
    assert '/work/tests/unit/risk/gate_support.py:51:' in text
    assert summary['verdict']=='RED' and summary['steps']['run']['exit']==1 and summary['steps']['run']['seconds']==317.5
    origin_lines=[s for s in text.splitlines() if s.startswith('GUARD-OVERLAY-ORIGIN ')];assert len(origin_lines)==1
    origins=json.loads(origin_lines[0].split(' ',1)[1]);assert origins['exit']==0
    assert json.loads(origins['stdout'])==inner['normal_package_origins']
    assert set(inner['normal_package_origins'])=={'trader.risk.memory_store','trader.risk.paper_guard','trader.admin.ctl.virtual_account'}
    assert all(p.startswith('/work/src/') for p in inner['normal_package_origins'].values())
    assert len(freeze['pins'])==968 and len(freeze['shared_memory_pins'])==2
    for name,pin in freeze['pins'].items():assert sha(ROOT/name)==pin,name
    extras=freeze['ignored_extra_file_pins_hash_only_no_config_content'];assert set(extras)=={'.claude/settings.local.json'}
    for name,pin in extras.items():assert sha(ROOT/name)==pin,name
    for name,pin in freeze['shared_memory_pins'].items():assert sha(Path(name))==pin,name
    pruned={'.git','.venv','.cache','_wf','.pytest_cache','.hypothesis','.import_linter_cache','__pycache__','.mypy_cache','.ruff_cache'}
    inventory=set()
    def refuse(error):raise error
    for folder,dirs,names in os.walk(ROOT,onerror=refuse,followlinks=False):
        dirs[:]=[d for d in dirs if d not in pruned]
        for name in names:
            p=Path(folder)/name;assert stat.S_ISREG(p.lstat().st_mode),str(p);inventory.add(p.relative_to(ROOT).as_posix())
    assert inventory==set(freeze['pins'])|set(extras)
    candidate_pins={}
    for name,row in bundle['paths'].items():
        path=Path(row['candidate']);assert sha(path)==row['candidate_sha256'];candidate_pins[name]=row['candidate_sha256']
    for path,pin in pins.items():assert sha(ROOT/path)==pin,path
    result={
        'status':'CONFIRMED_TERMINAL_RED_FIXTURE_PREREQUISITE_AND_176_COLLECTION_NOT_211',
        'reviewer':'worker_failure_review / 01a16039',
        'scope':'Pure local stdlib source/raw/hash audit only; no candidate import, vendor/SSH/test/static/source/docs/memory/git/manifest action.',
        'input_literal_raw_pins':pins,'candidate7_pins':candidate_pins,
        'inner_canonical_sha256':embedded['sha256'],'inner_canonical_bytes':len(canonical),
        'actual_report':report,'actual_collected':176,'actual_executed_unique':53,'passed_unique':passed,'failed_unique':failed,
        'harness_metadata_gap':'expected_cases and label211 were a stale intention. Actual command omitted the35 native_risk_config_source cases:56guard+38risk+28fee+47StageA+7selectedguard=176 collected. It stopped at first failure; no211-result or old selected-case execution is claimed.',
        'failure_scope':'Second positive fixture attempts another ENTER against the first real BTC reservation and fails POSITION_CONFLICT in _unit/gate_support prerequisite before guard matching. The test does not yet establish second financial approval; do not weaken engine policy or product code to fix it.',
        'observed_limits':{'image':start['image'],'memory':'4g','network':'none','user':'1000:1000','python':summary['python'],'machine':summary['machine'],'max_rss_kib':summary['max_rss_kib'],'run_seconds':317.5,'pytest_seconds':303.19},
        'preservation':{'independent_actual968_plus_named_extra_inventory969_exact_now':True,'independent_same_existing_memory2_exact_now':True,'independent_candidate7_exact_now':True,'inner_work969_original_source968_before_after_attested':inner['source_stable'],'all_inputs_unchanged_during_this_audit':True,'container_work_files_directly_reinspected_after_teardown':False},
        'next_authorized_by_root':'Fixture-only change in one failed new test: first publish genuine existing source-free reducing audit without reservation, then retain independently derived/evaluated/verified positive identity2 and original guard refusal. Keep successful first-positive closure/duplicate test and other52 original passed IDs unchanged. Future159=repair1+appended3+affected148+old selected7, union52 may cover211 only if actual unique IDs and pins prove it.',
        'no_acceptance_transfer':'52 observed passes are retained as this source/test epoch only until exact AST reuse and actual final complementary IDs are reconciled. No211PASS, full gate, adoption or actual source edit is accepted.',
        'helper_sha256':sha(Path(__file__)),'runtime_or_adoption_clearance':False
    }
    OUT.write_text(json.dumps(result,indent=2)+'\n',encoding='utf-8',newline='\n')
    print(json.dumps({'receipt':str(OUT),'sha256':sha(OUT),'collected':176,'passed':52,'failed':1,'inventory':969,'runtime_repeated':False}))


if __name__=='__main__':main()
