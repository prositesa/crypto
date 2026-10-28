"""Exactly four E10 mutants, same-witness restored fresh child after each."""
import hashlib,json,platform,sys
from pathlib import Path
sys.dont_write_bytecode=True
HERE=Path(__file__).resolve().parent
pins=json.loads(sys.argv[1])
if set(pins)!={'controller.py','inner.py','common.py','strict_plugin.py','catalogue.json'}:raise ValueError('exact five boot controls')
for name,digest in pins.items():
    p=HERE/name
    if p.is_symlink() or not p.is_file() or hashlib.sha256(p.read_bytes()).hexdigest()!=digest:raise ValueError('control before imports')
sys.path.insert(0,str(HERE))
from common import *
import subprocess,traceback
SOURCE=Path('/src');WORK=Path('/work');ARCHIVE=Path('/e10-archive');OUT=Path('/e10-evidence')

def main():
    catalogue=load(HERE/'catalogue.json');manifest=archive_identity(ARCHIVE,catalogue);pristine=manifest['files']
    require(sys.platform=='linux' and platform.machine()=='x86_64' and sys.version.split()[0]=='3.14.8','qualified native runtime')
    require(sha((SOURCE/'scripts/linux_gate.py').read_bytes())==catalogue['gate_sha256'],'source gate before import')
    gate=gate_module(SOURCE);source_dirs=directories(SOURCE,gate.PRUNED_DIRECTORIES)
    require(inventory(SOURCE,gate.PRUNED_DIRECTORIES)==pristine,'initial entire SOURCE')
    def identity(expected):
        verify_pins(HERE,pins);archive_identity(ARCHIVE,catalogue)
        require(inventory(WORK,gate.PRUNED_DIRECTORIES)==expected and directories(WORK,gate.PRUNED_DIRECTORIES)==source_dirs,'full actual WORK files/types/dirs/inverse')
    identity(pristine)
    result={'status':'RUNNING','source_head':manifest['head'],'source_zip_sha256':catalogue['source_zip_sha256'],'source_manifest_sha256':catalogue['source_manifest_sha256'],'bundle':pins,'python':sys.version.split()[0],'machine':platform.machine(),'platform':sys.platform,'mutations':[],'native_processes':0,'actual_mutation_processes':0,'identity_policy':'Full SOURCE endpoints+per-target type/hash guard; full executed WORK+dirs/inverse and ZIPmembers/all5controls every boundary; no transient unused-mirror drift claim','whole_phase_acceptance':False}
    def trial(name,selectors,ids,expected,witnesses=()):
        identity(expected);official=OUT/(name+'.official.json');observed=OUT/(name+'.observation.json');log=OUT/(name+'.log')
        cmd=gate.leg_command(str(official),['-c','pyproject.toml','-p','strict_plugin','--si2-observation='+str(observed),*selectors]);cmd.insert(1,'-B')
        env=gate.child_environment({**gate.LEG_ENVIRONMENTS['B'],'PYTHONPATH':'/e10-control','PYTHONDONTWRITEBYTECODE':'1','PYTHONPYCACHEPREFIX':'/scratch/e10-pyc-'+name})
        result['native_processes']+=1
        with log.open('xb') as f:done=subprocess.run(cmd,cwd=WORK,env=env,stdout=f,stderr=subprocess.STDOUT,timeout=gate.PYTEST_TIMEOUT_S,check=False)
        require(official.is_file() and observed.is_file(),'missing two actual raw recorders')
        report,obs=normalize_recorders(load(official),load(observed),expected)
        problems=strict_qualify(report,obs,done.returncode,ids,witnesses=witnesses)
        record={'name':name,'selectors':selectors,'expected_ids':ids,'pytest_exit':done.returncode,'outcomes':report['outcomes'],'problems':problems,'official_sha256':sha(official.read_bytes()),'observation_sha256':sha(observed.read_bytes()),'log_sha256':sha(log.read_bytes())}
        write_json(OUT/(name+'.qualified.json'),record);identity(expected);require(not problems,name+':'+str(problems));return record
    code=1
    try:
        items=catalogue['mutations'];selectors=[i['selector'] for i in items];ids=[n for i in items for n in i['expected_ids']]
        require(len(items)==4 and {i['id'] for i in items}=={'M5-70','M5-74','M5-75','M5-78'} and len(set(ids))==5,'exact finite scope')
        result['baseline']=trial('baseline',selectors,ids,pristine)
        for item in items:
            identity(pristine);original,changed=target_bytes(SOURCE,item);target=WORK/item['target'];require(target.read_bytes()==original,'executed target before bytes')
            expected={**pristine,item['target']:item['mutated_sha256']};record={'id':item['id'],'killed':False,'restored_exact':False};result['mutations'].append(record)
            try:
                target.write_bytes(changed);result['actual_mutation_processes']+=1
                record['trial']=trial(item['id'],[item['selector']],item['expected_ids'],expected,item['witnesses']);record['killed']=True
            finally:
                target.write_bytes(original);identity(pristine);record['restored_exact']=True;write_json(OUT/'result.json',result)
            record['restored']=trial(item['id']+'-restored',[item['selector']],item['expected_ids'],pristine)
            write_json(OUT/'result.json',result);print('E10 '+item['id']+' exact assertion kill and restored GREEN',flush=True)
        require(result['native_processes']==9 and result['actual_mutation_processes']==4 and all(x['killed'] and x['restored_exact'] and not x['restored']['problems'] for x in result['mutations']),'all four actual obligations')
        result['status']='FINITE_FOUR_STRICT_GREEN';code=0
    except BaseException as e:
        result.update(status='RED_OR_UNQUALIFIED',failure_type=type(e).__name__,failure=str(e));(OUT/'failure.log').write_text(traceback.format_exc(),encoding='utf-8')
    finally:
        try:
            identity(pristine);require(inventory(SOURCE,gate.PRUNED_DIRECTORIES)==pristine and directories(SOURCE,gate.PRUNED_DIRECTORIES)==source_dirs,'final full SOURCE endpoint')
            result['final_source_work_archive_controls_exact']=True
        except BaseException as e:result.update(status='RED_OR_UNQUALIFIED',identity_failure=str(e));code=1
        write_json(OUT/'result.json',result)
    return code
if __name__=='__main__':raise SystemExit(main())
