"""Pure finite causal controls; no imports of product/tests, Docker or native trials."""
import copy,json,sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parent))
from common import *
C=Path(__file__).resolve().parent;cat=load(C/'catalogue.json');positives=[];negatives=[]
def model(item=None):
    ids=item['expected_ids'] if item else [n for x in cat['mutations'] for n in x['expected_ids']]
    calls=[]
    for n in ids:
        witness=next(w for w in item['witnesses'] if w['id']==n) if item else None
        calls.append({'id':n,'outcome':'failed' if item else 'passed','assertion_failure':bool(item),'exception':{'fqcn':witness['fqcn'],'terminal_frame':copy.deepcopy(witness['terminal_frame'])} if item else None})
    report={'exit_status':1 if item else 0,'outcomes':{'failed' if item else 'passed':len(ids)},'deselected':0,'failures':[{'id':n,'kind':'failed'} for n in ids] if item else [],'skips':{}}
    obs={'exit_status':1 if item else 0,'collected':ids[:],'calls':calls,'phases':[{'id':n,'when':p,'outcome':'failed' if p=='call' and item else 'passed'} for n in ids for p in ('setup','call','teardown')],'phase_problems':[],'telemetry_schema':'si2-r3-exact-causal-v1'}
    return report,obs,ids
for item in [None,*cat['mutations']]:
    r,o,ids=model(item);require(not strict_qualify(r,o,1 if item else 0,ids,witnesses=item['witnesses'] if item else ()),'positive causal model');positives.append(item['id'] if item else 'baseline')
item=cat['mutations'][0]
changes={
'wrong_exception':lambda r,o:o['calls'][0]['exception'].update(fqcn='builtins.ValueError'),
'wrong_terminal_line':lambda r,o:o['calls'][0]['exception']['terminal_frame'].update(line=1),
'wrong_terminal_hash':lambda r,o:o['calls'][0]['exception']['terminal_frame'].update(sha256='0'*64),
'wrong_terminal_path':lambda r,o:o['calls'][0]['exception']['terminal_frame'].update(path='tests/foreign.py'),
'foreign_node':lambda r,o:o['collected'].append('tests/foreign.py::test_foreign'),
'skip':lambda r,o:r.update(skips={'intentional':1}),
'error':lambda r,o:r['outcomes'].update(error=1),
'missing_phase':lambda r,o:o['phases'].pop(),
'duplicate_phase':lambda r,o:o['phases'].append(copy.deepcopy(o['phases'][0])),
'setup_failure':lambda r,o:o['phases'][0].update(outcome='failed'),
'wrong_exit':lambda r,o:r.update(exit_status=0),
'deselection':lambda r,o:r.update(deselected=1),
'nonassertion':lambda r,o:o['calls'][0].update(assertion_failure=False),
'missing_official_failure':lambda r,o:r['failures'].clear(),
'outcome_parity':lambda r,o:r['outcomes'].update(failed=2),
}
for name,change in changes.items():
    r,o,ids=model(item);change(r,o);require(bool(strict_qualify(r,o,1,ids,witnesses=item['witnesses'])),'negative:'+name);negatives.append(name)
try:directories(C/'catalogue.json',())
except ValueError:negatives.append('non_directory_root')
else:raise ValueError('root type refusal missing')

manifest=load(Path('C:\\Users\\NSDAA\\CRYPTO\\.cache\\continuation-20261024\\linux-archives\\P5-E10-VENUE-SIM-FUNCTIONAL-R3-VALID-SOURCE-20261028')/'manifest.json')['files']
r,o,ids=model();o.update(pytest_root='.',pytest_config={'path':'pyproject.toml','sha256':manifest['pyproject.toml']},node_origins={n:{'path':n.split('::')[0],'sha256':manifest[n.split('::')[0]]} for n in ids})
nr,no=normalize_recorders(r,o,manifest);require(not strict_qualify(nr,no,0,ids),'exact native origin normalization');positives.append('native_root_config_source_normalization')
for key in ('config','origin'):
    bad=copy.deepcopy(o)
    if key=='config':bad['pytest_config']['sha256']='0'*64
    else:bad['node_origins'][ids[0]]['sha256']='0'*64
    try:normalize_recorders(r,bad,manifest)
    except ValueError:negatives.append('wrong_native_'+key+'_hash')
    else:raise ValueError('normalizer source guard missing')
r,o,ids=model(next(x for x in cat['mutations'] if x['id']=='M5-75'));r['failures'][1]['id']=r['failures'][0]['id'];require(bool(strict_qualify(r,o,1,ids,witnesses=next(x for x in cat['mutations'] if x['id']=='M5-75')['witnesses'])),'duplicate official failure must refuse');negatives.append('duplicate_official_failure_id')
report={'status':'GREEN_PURE_CONTROLS_NO_NATIVE','positive':positives,'negative':negatives,'positive_count':len(positives),'negative_count':len(negatives),'native':0,'scope':'finite E10 exact assertion/phase/source class failures; no generic exception allowance'}
write_json(C/'pure-controls.json',report);print(json.dumps(report))
