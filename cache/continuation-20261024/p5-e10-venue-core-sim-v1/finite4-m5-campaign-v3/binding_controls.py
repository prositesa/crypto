"""Pure actual-receipt binding controls, not pytest/native execution."""
import copy,json,sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parent))
import controller as ctl
C=Path(__file__).resolve().parent;D=C.parent/'negative-cash-reduce-v1';A=Path(ctl.load(D/'source-ready.json')['archive']);original=ctl.load
prepared=ctl.preflight(A)
assert prepared['required_mutation_processes']==4 and prepared['required_fresh_processes']==9
runtime=(C/'runtime-source-binding.json').resolve();currentB=(D/'native-B-qualified.json').resolve();currentBoth=(D/'native-qualified.json').resolve();oldB=C.parent/'funding-bankruptcy-model-v1/native-B-qualified.json';oldspec={'path':str(oldB),'sha256':ctl.sha(oldB.read_bytes())}
retained=original(D/'retained-14-input-qualification.json');assert retained['status']=='RETAINED_PRIOR_SOURCE_14_EACH_BY_EXACT_INPUT_QUALIFICATION_NOT_FRESH_CURRENT' and retained['retained_cases_per_leg']==14 and retained['current_target_source_head']==prepared['source_head'] and retained['prior_source_head']!=prepared['source_head']
cases=[
 ('foreign_runtime_source',runtime,lambda d:d.update(source_head='0'*40),'current runtime source'),
 ('foreign_runtime_ZIP',runtime,lambda d:d.update(source_zip_sha256='0'*64),'current runtime source'),
 ('foreign_runtime_manifest',runtime,lambda d:d.update(source_manifest_sha256='0'*64),'current runtime source'),
 ('wrong_python',runtime,lambda d:d['runtime'].update(python='3.13.0'),'actual pinned native environment'),
 ('wrong_image',runtime,lambda d:d.update(image_full_id='sha256:'+'0'*64),'actual pinned native environment'),
 ('fresh4_cannot_become14',currentB,lambda d:d.update(actual_passed=14),'actual B qualified receipt'),
 ('old14_cannot_substitute_current4',runtime,lambda d:d.update(qualified_B=oldspec),'actual B qualified receipt'),
 ('foreign_raw_digest',runtime,lambda d:d['raw'].update(sha256='0'*64),'actual raw B bytes'),
 ('old_component_status_not_current',currentBoth,lambda d:d.update(status='GREEN_ONLY_NEW_AND_CONCRETELY_AFFECTED_FUNDING_MODEL'),'source-qualified functional repair'),
 ('A_count14_not_current4',currentBoth,lambda d:d['results'][0].update(actual_passed=14),'source-qualified functional repair'),
]
negatives=[]
for name,target,change,reason in cases:
    def altered(path):
        data=original(path)
        if Path(path).resolve()==target:
            data=copy.deepcopy(data);change(data)
        return data
    ctl.load=altered
    try:
        ctl.preflight(A)
    except ValueError as error:
        assert str(error)==reason,(name,str(error));negatives.append(name)
    else:raise AssertionError('binding accepted '+name)
    finally:ctl.load=original
report={'status':'GREEN_PURE_BINDING_CONTROLS_NO_NATIVE','positive':['actual_current_A4_B4_source_runtime_preflight','separate_retained14_not_fresh_current'], 'negative':negatives,'positive_count':2,'negative_count':len(negatives),'no_evidence_or_source_writes_during_models':True,'native':0}
ctl.write_json(C/'binding-controls.json',report);print(json.dumps(report))
