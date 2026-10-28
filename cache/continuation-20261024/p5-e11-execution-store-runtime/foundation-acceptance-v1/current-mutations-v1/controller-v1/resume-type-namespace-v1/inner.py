"""ONE B campaign; direct uid1000 after original gate offline prepare. No source writes."""
import json,os,platform,subprocess,sys,traceback
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parent))
from m5_common import *
HERE=Path('/p5-control');SOURCE=Path('/src');WORK=Path('/work');ARCHIVE=Path('/p5-archive');OUT=Path('/p5-evidence');PRIOR=Path('/p5-prior')

def main():
    require(len(sys.argv)==2,'exact control pins argument')
    controls=json.loads(sys.argv[1]);bundle_identity(HERE,controls)
    plan=load(HERE/'plan.json');payload=load(HERE/'payload.json');contracts=load(HERE/'contracts.json')
    manifest=archive_identity(ARCHIVE,plan,members=True);pins=manifest['files'];retention=load(HERE/'retention.json')
    gate=gate_module(SOURCE,plan)
    result={'status':'RUNNING','source_head':plan['source_head'],'manifest_sha256':plan['manifest_sha256'],'ZIP_sha256':plan['ZIP_sha256'],'controls':controls,'image_id':plan['image_id'],'python':sys.version.split()[0],'machine':platform.machine(),'platform':sys.platform,'uid':os.getuid(),'euid':os.geteuid(),'leg':'B','native_trials_executed':0,'mutations':[]}
    pristine=None;directories=None;code=1;child_pids=[]
    try:
        require(sys.platform=='linux' and sys.version.split()[0]==plan['python'] and platform.machine()==plan['machine'] and os.getuid()==os.geteuid()==1000,'native runtime/UID mismatch')
        require(scan(SOURCE,gate.PRUNED_DIRECTORIES)==(pins,expected_dirs(pins)),'all SOURCE initial identity')
        pristine,directories=scan(WORK,gate.PRUNED_DIRECTORIES)
        require(all(pristine.get(p)==h for p,h in pins.items()),'original snapshot differs')
        extras={p:h for p,h in pristine.items() if p not in pins}
        require(all('.egg-info/' in p and not p.endswith(('.py','.pth','.so')) for p in extras),'unexpected prepared WORK file')
        result['offline_install_metadata_extras']=extras
        result['WORK_initial_directories']=directories
        def identity(expected):
            bundle_identity(HERE,controls);archive_identity(ARCHIVE,plan)
            verify_pins(SOURCE,plan['source_live_pins'])
            require(scan(WORK,gate.PRUNED_DIRECTORIES)==(expected,directories),'all WORK identity before/after trial or restore')
        def trial(name,selectors,expected_inventory,expected_ids=None,contract=None):
            identity(expected_inventory)
            official=OUT/(name+'.official.json');observation=OUT/(name+'.observation.json');log=OUT/(name+'.log')
            require(not any(p.exists() for p in (official,observation,log)),'trial overwrite forbidden')
            cmd=gate.leg_command(str(official),['-p','strict_plugin','--p5-observation='+str(observation),*selectors])
            prefix='/scratch/p5-fresh-'+name
            cmd[1:1]=['-B','-X','pycache_prefix='+prefix]
            env=gate.child_environment({**gate.LEG_ENVIRONMENTS['B'],'PYTHONPATH':str(HERE),'PYTHONDONTWRITEBYTECODE':'1','PYTHONPYCACHEPREFIX':prefix})
            result['native_trials_executed']+=1
            with log.open('wb') as handle:done=subprocess.run(cmd,cwd=WORK,env=env,stdout=handle,stderr=subprocess.STDOUT,timeout=gate.PYTEST_TIMEOUT_S,check=False)
            require(official.is_file() and observation.is_file(),'missing raw official/observer result')
            raw_report,raw_observed=load(official),load(observation)
            report,observed=normalize_recorders(raw_report,raw_observed,expected_inventory)
            if expected_ids is None:
                expected_ids=observed['collected']
                require(bool(expected_ids) and all(any(node_matches(n,s) for s in selectors) for n in expected_ids) and all(any(node_matches(n,s) for n in expected_ids) for s in selectors),'union literal selector bijection')
            problems=qualify(report,observed,done.returncode,expected_ids,contract=contract,semantic=contracts['M5-85'])
            pid=observed.get('pid')
            if pid in child_pids:problems.append('fresh child PID repeated')
            child_pids.append(pid)
            row={'name':name,'selectors':selectors,'expected_node_ids':sorted(expected_ids),'pytest_exit':done.returncode,'outcomes':report.get('outcomes'),'problems':problems,'pid':pid,'command':cmd,'environment':env,'official_sha256':sha(official.read_bytes()),'observation_sha256':sha(observation.read_bytes()),'log_sha256':sha(log.read_bytes()),'identity_before_after':False}
            write_json(OUT/(name+'.canonical.official.json'),report);write_json(OUT/(name+'.canonical.observation.json'),observed)
            identity(expected_inventory);row['identity_before_after']=True
            write_json(OUT/(name+'.qualified.json'),row)
            require(not problems,name+': '+'; '.join(problems))
            return row
        mutations=payload['mutations'];require(len(mutations)==14 and len({x['id'] for x in mutations})==14,'finite14 binding')
        union=list(dict.fromkeys(s for item in mutations for s in item['tests']))
        held=prior_data(PRIOR,retention,plan,pins,payload,contracts,gate)
        result['baseline']=held['baseline'];baseline_ids=result['baseline']['expected_node_ids']
        result['retained_processes']=2;result['retention_sha256']=sha((HERE/'retention.json').read_bytes());result['retained_requalification']=held
        first=mutations[0];first_ids=[n for n in baseline_ids if any(node_matches(n,s) for s in first['tests'])]
        record={'id':'M5-07','killed':True,'restored':True,'mutated_files':{first['path']:first['payload_sha256']},'trial':held['M5-07'],'retained_original_mutant':True}
        result['mutations'].append(record)
        record['restored_baseline']=trial('01-M5-07-restored',first['tests'],pristine,first_ids)
        write_json(OUT/'result.json',result)
        for number,item in enumerate(mutations[1:],2):
            identity(pristine)
            target=item['path'];require(sha((SOURCE/target).read_bytes())==item['base_sha256']==pins[target],'immutable source target before edit')
            original=(WORK/target).read_bytes();require(sha(original)==item['base_sha256'],'WORK target preimage')
            changed=payload_bytes(item);expected={**pristine,target:sha(changed)}
            ids=[n for n in baseline_ids if any(node_matches(n,s) for s in item['tests'])]
            require(ids and all(any(node_matches(n,s) for n in ids) for s in item['tests']),'mutant selector baseline subset')
            record={'id':item['id'],'killed':False,'restored':False,'mutated_files':{target:sha(changed)}};result['mutations'].append(record)
            name=f'{number:02d}-'+item['id']
            try:
                (WORK/target).write_bytes(changed)
                record['trial']=trial(name,item['tests'],expected,ids,contracts['mutations'][item['id']]);record['killed']=True
            finally:
                (WORK/target).write_bytes(original);identity(pristine);record['restored']=True
                write_json(OUT/'result.json',result)
            record['restored_baseline']=trial(name+'-restored',item['tests'],pristine,ids)
            write_json(OUT/'result.json',result)
            print('P5-STRICT-MUTATION '+item['id']+' qualified and fresh-restored',flush=True)
        require(result['native_trials_executed']==27 and len(set(child_pids))==27 and len(result['mutations'])==14 and result['retained_processes']==2 and all(x['killed'] and x['restored'] and x.get('restored_baseline') for x in result['mutations']),'incomplete 2retained+27missing campaign')
        result['qualified_total_processes']=29;result['status']='STRICT_LINUX_P5_14_B_GREEN';code=0
    except BaseException as exc:
        result.update(status='RED_OR_UNQUALIFIED',failure_type=type(exc).__name__,failure=str(exc));(OUT/'controller-failure.log').write_text(traceback.format_exc(),encoding='utf-8')
    finally:
        try:
            bundle_identity(HERE,controls);archive_identity(ARCHIVE,plan,members=True)
            require(scan(PRIOR,frozenset())==(retention['artifacts'],[]),'retained raw artifacts final drift')
            require(scan(SOURCE,gate.PRUNED_DIRECTORIES)==(pins,expected_dirs(pins)),'final all SOURCE identity')
            if pristine is not None:require(scan(WORK,gate.PRUNED_DIRECTORIES)==(pristine,directories),'final all WORK restoration')
            result['final_SOURCE_WORK_ZIP_controls_identity_exact']=True
        except BaseException as exc:result.update(status='RED_OR_UNQUALIFIED',identity_failure=str(exc));code=1
        result['child_pids']=child_pids;write_json(OUT/'result.json',result)
    return code
if __name__=='__main__':raise SystemExit(main())
