"""Finite four E10 campaign. Preflight is pure; execution needs exact Root review/release."""
import argparse,ast,hashlib,json,re,sys,traceback
from pathlib import Path
sys.dont_write_bytecode=True
HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE))
from common import *
BASE=Path('C:/Users/NSDAA/CRYPTO/.cache/continuation-20261024')
IMAGE='sha256:b04f04597a1f5fc35beac8ef4b61a2d8080135fdaf3740d476cf50b22d3c70ba'

def receipt(spec):
    p=Path(spec['path']).resolve();require(p.is_relative_to(BASE.resolve()) and p.is_file() and not p.is_symlink(),'receipt path')
    require(sha(p.read_bytes())==spec['sha256'],'actual receipt hash')
    return load(p)

def preflight(archive):
    catalogue=load(HERE/'catalogue.json');m=archive_identity(archive,catalogue);source=archive/'source'
    require(sha((source/'scripts/linux_gate.py').read_bytes())==catalogue['gate_sha256'],'gate source pin before import')
    gate=gate_module(source);dirs=directories(source,gate.PRUNED_DIRECTORIES)
    require(inventory(source,gate.PRUNED_DIRECTORIES)==m['files'],'entire SOURCE inventory/type')
    require(len(catalogue['mutations'])==4 and [x['id'] for x in catalogue['mutations']]==['M5-70','M5-74','M5-75','M5-78'],'exact four E10 ids')
    allids=[]
    for item in catalogue['mutations']:
        target_bytes(source,item);selector_ast(source,item['selector']);p,fn=item['selector'].split('::');t=ast.parse((source/p).read_text(encoding='utf-8'));node=next(x for x in t.body if isinstance(x,ast.FunctionDef) and x.name==fn)
        require(sha(ast.dump(node,include_attributes=False).encode())==item['test_function_AST_sha256'],'designated original test AST')
        assertions=[x for x in ast.walk(node) if isinstance(x,ast.Assert)];chosen=[x for x in assertions if sha(ast.dump(x,include_attributes=False).encode())==item['assertion_AST_sha256']]
        require(len(chosen)==1 and len(item['witnesses'])==len(item['expected_ids']),'one designated assertion')
        for w in item['witnesses']:
            require(w['id'] in item['expected_ids'] and w['fqcn']=='builtins.AssertionError' and w['terminal_frame']=={'path':p,'sha256':m['files'][p],'line':chosen[0].lineno,'function':fn},'exact assertion native source frame')
        require(all(node_matches(n,item['selector']) for n in item['expected_ids']),'literal selector/ids')
        allids+=item['expected_ids']
    require(len(allids)==5 and len(set(allids))==5,'exact five selected cases')
    binding=load(HERE/'runtime-source-binding.json')
    require(binding['status']=='ACTUAL_CURRENT_SOURCE_BOUNDED_B_RUNTIME_QUALIFIED_NOT_FULL_GATE' and binding['no_authoritative_full_gate_credit'] is True,'bounded runtime provenance only')
    require(binding['source_head']==m['head'] and binding['source_zip_sha256']==m['archive_sha256'] and binding['source_manifest_sha256']==catalogue['source_manifest_sha256'],'current runtime source')
    require(binding['runtime']=={'python':'3.14.8','machine':'x86_64','platform':'linux','docker_platform':'linux/amd64'} and binding['image_full_id']==IMAGE and binding['source_and_image_before_after_exact'] is True,'actual pinned native environment')
    b=receipt(binding['qualified_B']);official=receipt(binding['summary']);qualified=receipt(binding['functional_qualification']);receipt_path=Path(binding['raw']['path']);require(receipt_path.resolve().is_relative_to(BASE.resolve()) and sha(receipt_path.read_bytes())==binding['raw']['sha256'],'actual raw B bytes')
    require(b['source_head']==m['head'] and b['ZIP']==m['archive_sha256'] and b['actual_passed']==4 and b['process_exit']==0 and not b['problems'] and b['source_archive_controls_before_after_held'] is True and b['image_full_id']==IMAGE and b['summary_sha256']==binding['summary']['sha256'] and b['raw_sha256']==binding['raw']['sha256'],'actual B qualified receipt')
    require(official['verdict']=='GREEN' and not official['findings'] and official['python']=='3.14.8' and official['machine']=='x86_64' and official['steps']['pytest-B']['report']['outcomes']=={'passed':4},'actual B native summary')
    require(qualified['status']=='GREEN_ONLY_NEW_AND_CONCRETELY_AFFECTED_NEGATIVE_CASH_AND_ARCHITECTURE' and qualified['source_head']==m['head'] and qualified['ZIP']==m['archive_sha256'] and len(qualified['results'])==2 and {x['leg'] for x in qualified['results']}=={'A','B'} and all(x['actual_passed']==4 and x['source_head']==m['head'] and x['ZIP']==m['archive_sha256'] and not x['problems'] and x['source_archive_controls_before_after_held'] is True for x in qualified['results']),'source-qualified functional repair')
    tag,key=gate.runner_tag('amd64',source);require(tag==binding['image_tag']=='trader-linux-test:c4c2f8cdce5c','locked tag')
    bundle={p:sha((HERE/p).read_bytes()) for p in BUNDLE}
    return {'status':'PREPARED_EXECUTION_HOLD','source_head':m['head'],'source_files':len(m['files']),'source_manifest_sha256':catalogue['source_manifest_sha256'],'source_zip_sha256':m['archive_sha256'],'source_directories':sorted(dirs),'bundle':bundle,'runtime_binding_sha256':sha((HERE/'runtime-source-binding.json').read_bytes()),'runtime':binding['runtime'],'image_tag':tag,'image_full_id':IMAGE,'image_key':key,'locks':{n:m['files'][n] for n in gate.IMAGE_LOCKS},'required_mutation_processes':4,'required_fresh_processes':9,'baseline_nodes':5,'expected_ids':allids,'execution_contract':'one initial observer baseline5; four exact independent original assertion mutants; same-witness fresh restored process after each; no errors/skips/deselection/semantic-exception credit','whole_E10_or_phase_acceptance':False}

def execute(archive,release_path,label):
    require(bool(re.fullmatch('[A-Za-z0-9_-]{1,80}',label)),'safe label')
    prepared=preflight(archive);release=load(release_path)
    require(release_path.resolve().is_relative_to(HERE) and release['status']=='RELEASED_AFTER_INTEGRATED_REVIEW' and release['label']==label,'exact Root release')
    for key in ('source_head','source_manifest_sha256','source_zip_sha256','bundle','runtime_binding_sha256','image_full_id','required_mutation_processes','required_fresh_processes'):
        require(release[key]==prepared[key],'release binding:'+key)
    review=receipt(release['independent_review'])
    require(review['status']=='CLOSED' and review['findings_count']==0 and review['bundle']==prepared['bundle'] and review['source_head']==prepared['source_head'] and review['source_zip_sha256']==prepared['source_zip_sha256'] and review['runtime_binding_sha256']==prepared['runtime_binding_sha256'],'exact integrated source/tool review')
    gate=gate_module(archive/'source');require(gate._image_exists(prepared['image_tag']) and gate._image_id(prepared['image_tag'])==IMAGE,'existing pinned image only')
    out=HERE/'runs'/label;out.mkdir(parents=True,exist_ok=False);write_json(out/'preflight.json',prepared);write_json(out/'execution-release.json',release)
    spec=gate.ContainerSpec(image=IMAGE,platform='linux/amd64',command=gate.inner_command('run',rest=(gate.VENV_PYTHON,'-I','-B','-X','pycache_prefix=/scratch/e10-inner','/e10-control/inner.py',json.dumps(prepared['bundle'],sort_keys=True,separators=(',',':')))),mounts=(gate.source_mount(archive/'source'),gate.Mount(target=gate.SCRATCH),gate.Mount(target='/e10-control',source=str(HERE),kind='bind',readonly=True),gate.Mount(target='/e10-archive',source=str(archive),kind='bind',readonly=True),gate.Mount(target='/e10-evidence',source=str(out),kind='bind')),labels=((gate.LABEL_KEY,'1'),(gate.LABEL_KEY+'.label',label),(gate.LABEL_KEY+'.step','E10-finite4')))
    result={'status':'RUNNING','source_head':prepared['source_head'],'source_zip_sha256':prepared['source_zip_sha256'],'bundle':prepared['bundle'],'runtime_binding_sha256':prepared['runtime_binding_sha256'],'image_full_id':IMAGE,'acceptance_exit':1,'whole_phase_acceptance':False}
    try:
        outcome=gate.run_container(spec,out/'container.log',timeout_s=gate.PYTEST_TIMEOUT_S,echo=False);result.update(container_exit=outcome.exit_code,timed_out=outcome.timed_out,official_result=outcome.result)
        require(not outcome.timed_out and outcome.exit_code==0 and outcome.result is not None,'official native run/footer missing or RED')
        official=outcome.result;require(set(official['steps'])=={'snapshot','install','run'} and all(x['exit']==0 for x in official['steps'].values()) and official['steps']['snapshot']['files']==1595 and official['steps']['snapshot']['skipped']==0 and official['python']=='3.14.8' and official['machine']=='x86_64','official setup/runtime')
        native=load(out/'result.json');result['native_result_sha256']=sha((out/'result.json').read_bytes())
        require(native['status']=='FINITE_FOUR_STRICT_GREEN' and native['source_head']==prepared['source_head'] and native['source_zip_sha256']==prepared['source_zip_sha256'] and native['source_manifest_sha256']==prepared['source_manifest_sha256'] and native['bundle']==prepared['bundle'] and native['python']=='3.14.8' and native['machine']=='x86_64' and native['platform']=='linux' and native['final_source_work_archive_controls_exact'] is True and native['native_processes']==9 and native['actual_mutation_processes']==4,'exact native four + restored controls/source')
        result.update(status='FINITE_FOUR_STRICT_GREEN_BOUNDED_COMPONENT_ONLY',acceptance_exit=0)
    except BaseException as e:
        result.update(status='RED_OR_UNQUALIFIED',failure=str(e));(out/'host-failure.log').write_text(traceback.format_exc(),encoding='utf-8')
    finally:
        try:
            require(preflight(archive)==prepared and gate._image_id(prepared['image_tag'])==IMAGE,'host source/control/archive/image before-after')
            result['host_before_after_identity_exact']=True
        except BaseException as e:result.update(status='RED_OR_UNQUALIFIED',identity_failure=str(e),acceptance_exit=1)
        result['container_log_sha256']=sha((out/'container.log').read_bytes()) if (out/'container.log').is_file() else None;write_json(out/'qualified.json',result);print(json.dumps(result),flush=True)
    return result['acceptance_exit']

def main():
    p=argparse.ArgumentParser();p.add_argument('mode',choices=('preflight','execute'));p.add_argument('archive',type=Path);p.add_argument('--release',type=Path);p.add_argument('--label');p.add_argument('--report',type=Path);a=p.parse_args();a.archive=a.archive.resolve();require(a.archive.is_relative_to((BASE/'linux-archives').resolve()),'canonical frozen archive only')
    if a.mode=='preflight':
        d=preflight(a.archive);require(a.report is not None and a.report.resolve().is_relative_to(HERE) and not a.report.exists(),'fresh local preflight report');write_json(a.report,d);print(json.dumps(d));return 0
    require(a.release is not None and a.label is not None,'exact release and label required');return execute(a.archive,a.release,a.label)
if __name__=='__main__':raise SystemExit(main())
