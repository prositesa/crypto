"""Preparation by default. Native execution requires exact independent ROOT review/release."""
import argparse,ast,json,re,sys,traceback
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parent))
from m5_common import *
HERE=Path(__file__).resolve().parent

def pins():return {n:sha((HERE/n).read_bytes()) for n in BUNDLE}

def preflight():
    controls=pins();bundle_identity(HERE,controls)
    plan=load(HERE/'plan.json');archive=Path(plan['source_archive']);source=archive/'source'
    manifest=archive_identity(archive,plan,members=True);gate=gate_module(source,plan)
    require(scan(source,gate.PRUNED_DIRECTORIES)==(manifest['files'],expected_dirs(manifest['files'])),'SOURCE inventory/type/directory')
    payload=load(HERE/'payload.json');contracts=load(HERE/'contracts.json');mutations=payload['mutations']
    require(payload['source_head']==plan['source_head'] and len(mutations)==14 and len({x['id'] for x in mutations})==14,'finite payload/source binding')
    require(set(contracts['mutations'])=={x['id'] for x in mutations},'contract IDs')
    for item in mutations:
        data=payload_bytes(item);require(item['base_sha256']==manifest['files'][item['path']],'current target pin')
        require(contracts['mutations'][item['id']]=={k:item[k] for k in ('policy','tests','primary_nodes','test_origins')},'exact per-mutant contract')
        if item['path'].endswith('.py'):ast.parse(data.decode('utf-8'),filename=item['path'])
        for selector in item['tests']:
            selector_ast(source,selector);origin=item['test_origins'][selector]
            require(manifest['files'][origin['path']]==origin['sha256'],'current test source')
            tree=ast.parse((source/origin['path']).read_text(encoding='utf-8'))
            function=next(n for n in tree.body if isinstance(n,ast.FunctionDef) and n.name==origin['function'])
            require(sha(ast.dump(function,include_attributes=False).encode())==origin['AST_sha256'] and function.lineno==origin['line_start'] and function.end_lineno==origin['line_end'],'exact witness AST/frame')
    semantic=contracts['M5-85'];approval=semantic['adjudication'];m85=next(x for x in mutations if x['id']=='M5-85')
    require(semantic['adjudication_sha256']=='2afe818e315253e970713aafe8c68ecf063e2eefe2600b0a9113565b06da6679','Root semantic adjudication pin')
    for field in ('base_sha256','payload_sha256'):require(approval[field]==m85[field],'M5-85 adjudicated payload')
    require(approval['test_sha256']==next(iter(m85['test_origins'].values()))['sha256'] and approval['status']=='APPROVED_EXACT_SEMANTIC_CALL_PREDICATE_BEFORE_ANY_TRIAL','M5-85 actual native test adjudication')
    for name in BUNDLE:
        if name.endswith('.py'):ast.parse((HERE/name).read_text(encoding='utf-8'),filename=name)
    retention=load(HERE/'retention.json');old_controls=Path(plan['prior_control_directory']);prior=Path(plan['prior_run_directory'])
    verify_pins(old_controls,retention['old_controls'])
    for name,entry in retention['external'].items():require(sha((old_controls/name).read_bytes())==entry['sha256'],'actual old external evidence changed')
    held=prior_data(prior,retention,plan,manifest['files'],payload,contracts,gate)
    from selfcheck import controls_test
    checks=controls_test()
    checks['pure_original2_requalification']={'baseline_passed':16,'M5_07_named_DIDNOTRAISE':1,'source_runtime_controls_raws_phase_identity_exact':True,'new_native':0,'new_kill_credit_before_review':0}
    require(pins()==controls,'preflight controls changed')
    return {'status':'PREPARED_FOR_ROOT_REVIEW_NATIVE0','controls':controls,'source_head':plan['source_head'],'files':plan['files'],'manifest_sha256':plan['manifest_sha256'],'ZIP_sha256':plan['ZIP_sha256'],'image_id':plan['image_id'],'leg':'B','rounds':1,'mutants':14,'pytest_processes':29,'fresh_processes':27,'retained_processes':2,'retention_sha256':sha((HERE/'retention.json').read_bytes()),'selectors':list(dict.fromkeys(s for x in mutations for s in x['tests'])),'pure_checks':checks,'native_runs':0,'release_required':{'status':'ROOT_RELEASED_EXACT_P5_14_B_RESUME27','controls':controls,'prepared_sha256':'SHA256_OF_THIS_PREPARED_JSON','source_head':plan['source_head'],'manifest_sha256':plan['manifest_sha256'],'ZIP_sha256':plan['ZIP_sha256'],'image_id':plan['image_id'],'review_path':'EXACT_HOST_INDEPENDENT_REVIEW_JSON','review_sha256':'SHA256_OF_REVIEW','M5_85_adjudication_sha256':semantic['adjudication_sha256'],'retention_sha256':sha((HERE/'retention.json').read_bytes())},'authority':'Finite mutation witnesses only. Stock full A/B and phase acceptance remain separate OPEN.'}

def execute(args):
    prepared=load(HERE/'prepared.json');require(preflight()==prepared,'prepared report/current bundle drift')
    release_path=Path(args.release).resolve();release=load(release_path);plan=load(HERE/'plan.json');controls=pins()
    require(release['status']=='ROOT_RELEASED_EXACT_P5_14_B_RESUME27','explicit Root release required')
    require(release['controls']==controls and release['prepared_sha256']==sha((HERE/'prepared.json').read_bytes()),'exact prepared release binding')
    for field in ('source_head','manifest_sha256','ZIP_sha256','image_id'):require(release[field]==plan[field],'release '+field)
    require(release['M5_85_adjudication_sha256']==load(HERE/'contracts.json')['M5-85']['adjudication_sha256'],'exact semantic release')
    require(release['retention_sha256']==sha((HERE/'retention.json').read_bytes()),'exact old2 retention release')
    review=Path(release['review_path']).resolve();require(sha(review.read_bytes())==release['review_sha256'] and load(review).get('status')=='CLOSED0','independent closed review required')
    require(re.fullmatch('[A-Z0-9-]{5,100}',args.label),'bounded label')
    out=HERE/'runs'/args.label;require(not out.exists(),'old run retained; no overwrite or autoretry');out.mkdir(parents=True)
    archive=Path(plan['source_archive']);source=archive/'source';manifest=archive_identity(archive,plan,members=True);gate=gate_module(source,plan)
    tag,key=gate.runner_tag('amd64',source)
    require(gate._image_exists(tag) and gate._image_id(tag)==plan['image_id'],'exact offline qualified image; no build/download')
    command=gate.inner_command('run',rest=(gate.VENV_PYTHON,'-I','-B','-X','pycache_prefix=/scratch/p5-controller','/p5-control/inner.py',json.dumps(controls,separators=(',',':'))))
    native=gate.ContainerSpec(image=plan['image_id'],command=command,platform=plan['platform'],mounts=(gate.source_mount(source),gate.Mount(target=gate.SCRATCH),gate.Mount(target='/p5-control',source=str(HERE),kind='bind',readonly=True),gate.Mount(target='/p5-archive',source=str(archive),kind='bind',readonly=True),gate.Mount(target='/p5-evidence',source=str(out),kind='bind'),gate.Mount(target='/p5-prior',source=plan['prior_run_directory'],kind='bind',readonly=True)),labels=gate._labels(args.label,'run'))
    require(native.user=='1000:1000' and not native.network and not native.env,'original direct native uid/network defaults')
    report={'status':'RUNNING','source_head':plan['source_head'],'controls':controls,'release_sha256':sha(release_path.read_bytes()),'review_sha256':release['review_sha256'],'prepared_sha256':sha((HERE/'prepared.json').read_bytes()),'image_tag':tag,'image_key':key,'image_id':plan['image_id'],'leg':'B','mutants':14,'processes':29,'fresh_processes':27,'retained_processes':2,'retention_sha256':sha((HERE/'retention.json').read_bytes())};write_json(out/'host-result.json',report)
    try:
        outcome=gate.run_container(native,out/'outer.log',gate.TOOLS_TIMEOUT_S+27*gate.PYTEST_TIMEOUT_S,echo=False)
        report.update(exit=outcome.exit_code,timed_out=outcome.timed_out,summary=outcome.result,outer_log_sha256=sha((out/'outer.log').read_bytes()))
        require(outcome.exit_code==0 and not outcome.timed_out and outcome.result is not None,'container failed/timeout/no result')
        summary=outcome.result;require(summary['python']==plan['python'] and summary['machine']==plan['machine'],'outer actual native runtime')
        require(set(summary['steps'])=={'snapshot','install','run'} and not gate.single_findings(summary['steps']),'unchanged original prepare/run judge')
        require(summary['steps']['snapshot']['files']==plan['files'] and summary['steps']['snapshot']['skipped']==0,'original snapshot count')
        inner=load(out/'result.json');require(inner['status']=='STRICT_LINUX_P5_14_B_GREEN' and inner['native_trials_executed']==27 and inner['retained_processes']==2 and inner['qualified_total_processes']==29 and len(inner['mutations'])==14 and inner['final_SOURCE_WORK_ZIP_controls_identity_exact'],'strict finite14 incomplete')
        require(all(x['killed'] and x['restored'] and x.get('restored_baseline') for x in inner['mutations']),'not all actual killed/restored')
        report['inner_result_sha256']=sha((out/'result.json').read_bytes());report['status']='STRICT_LINUX_P5_14_B_GREEN'
    except BaseException as exc:
        report.update(status='RED_OR_UNQUALIFIED',failure_type=type(exc).__name__,failure=str(exc));(out/'host-failure.log').write_text(traceback.format_exc(),encoding='utf-8')
    finally:
        try:
            bundle_identity(HERE,controls);archive_identity(archive,plan,members=True)
            require(scan(source,gate.PRUNED_DIRECTORIES)==(manifest['files'],expected_dirs(manifest['files'])),'host final all SOURCE')
            retention=load(HERE/'retention.json');require(scan(Path(plan['prior_run_directory']),frozenset())==(retention['artifacts'],[]),'host retained raw final drift')
            verify_pins(Path(plan['prior_control_directory']),retention['old_controls'])
            for name,entry in retention['external'].items():require(sha((Path(plan['prior_control_directory'])/name).read_bytes())==entry['sha256'],'old external final drift')
            require(gate._image_id(tag)==plan['image_id'] and sha(release_path.read_bytes())==report['release_sha256'] and sha(review.read_bytes())==report['review_sha256'],'final image/review/release')
            report['host_final_SOURCE_ZIP_image_controls_review_release_exact']=True
        except BaseException as exc:report.update(status='RED_OR_UNQUALIFIED',identity_failure=str(exc))
        write_json(out/'host-result.json',report)
    print(json.dumps(report,ensure_ascii=True));return 0 if report['status']=='STRICT_LINUX_P5_14_B_GREEN' else 1

def main():
    parser=argparse.ArgumentParser();parser.add_argument('mode',choices=('preflight','execute'));parser.add_argument('--release');parser.add_argument('--label');args=parser.parse_args()
    if args.mode=='preflight':
        require(not (HERE/'prepared.json').exists(),'prepared already exists; preserve it before intentional repair')
        result=preflight();write_json(HERE/'prepared.json',result);print(json.dumps(result));return 0
    require(args.release and args.label,'explicit release and label required');return execute(args)
if __name__=='__main__':raise SystemExit(main())
