"""Pure synthetic acceptance/namespace negative controls; never pytest or Docker."""
import copy,tempfile
from m5_common import *

def controls_test():
    checks={'positive':0,'negative':0,'namespace_positive':0,'namespace_negative':0,'native_runs':0}
    node='tests/unit/test_control.py::test_control';path='tests/unit/test_control.py';digest='a'*64
    origin={'path':path,'sha256':digest,'function':'test_control','line_start':10,'line_end':20}
    frame={'path':path,'sha256':digest,'function':'test_control','line':15}
    contract={'policy':'NAMED_TEST_ASSERTION_ONLY','primary_nodes':[node],'test_origins':{node:origin}}
    def model(kill=False):
        outcome='failed' if kill else 'passed';code=int(kill)
        report={'exit_status':code,'outcomes':{outcome:1},'deselected':0,'failures':[{'id':node,'kind':'failed'}] if kill else [],'skips':{}}
        event={'fqcn':'builtins.AssertionError','semantics':None,'frames':[frame],'terminal_frame':frame} if kill else None
        observed={'exit_status':code,'collected':[node],'calls':[{'id':node,'outcome':outcome,'assertion_failure':kill,'exception':event}],'phases':[{'id':node,'when':w,'outcome':outcome if w=='call' else 'passed'} for w in ('setup','call','teardown')],'phase_problems':[],'telemetry_schema':SCHEMA,'pid':1234}
        return copy.deepcopy(report),copy.deepcopy(observed),code
    r,o,c=model();require(not qualify(r,o,c,[node]),'baseline positive');checks['positive']+=1
    r,o,c=model(True);require(not qualify(r,o,c,[node],contract=contract),'assertion positive');checks['positive']+=1
    r,o,c=model(True);o['calls'][0]['exception']['fqcn']='builtins.Failed';o['calls'][0]['exception']['terminal_frame']={'outside_work':True,'function':'fail','line':1};require(not qualify(r,o,c,[node],contract=contract),'DIDNOTRAISE observed flag positive');checks['positive']+=1
    mutations=[
        lambda r,o:r.update(exit_status=2),lambda r,o:o.update(exit_status=0),
        lambda r,o:r.update(outcomes={'failed':1,'error':1}),lambda r,o:r.update(outcomes={'failed':1,'collect':1}),
        lambda r,o:r.update(outcomes={'failed':1,'skipped':1}),lambda r,o:r.update(outcomes={'failed':1,'xfailed':1}),
        lambda r,o:r.update(deselected=1),lambda r,o:r.update(skips={'reason':1}),
        lambda r,o:o.update(collected=[]),lambda r,o:o['collected'].append(node),
        lambda r,o:o.update(calls=[]),lambda r,o:o['calls'].append(copy.deepcopy(o['calls'][0])),
        lambda r,o:r.update(failures=[]),lambda r,o:r.update(failures=[{'id':'tests/other.py::test_control','kind':'failed'}]),
        lambda r,o:o['calls'][0].update(assertion_failure=False),lambda r,o:o['calls'][0]['exception'].update(fqcn='builtins.RuntimeError'),lambda r,o:o['calls'][0]['exception'].update(fqcn='_pytest.outcomes.Failed'),lambda r,o:o['calls'][0]['exception'].update(fqcn='builtins.FailedOther'),
        lambda r,o:o.update(phases=[]),lambda r,o:o['phases'][0].update(outcome='failed'),
        lambda r,o:o['phases'][1].update(outcome='passed'),lambda r,o:o.update(phase_problems=[{'id':node,'when':'teardown','outcome':'failed'}]),
        lambda r,o:o.update(pid=0),lambda r,o:o['calls'][0]['exception'].update(frames=[]),
        lambda r,o:o['calls'][0]['exception'].update(terminal_frame={'path':'src/internal.py','sha256':digest,'function':'assert_internal','line':15}),
        lambda r,o:r.update(outcomes={'passed':99,'failed':1}),
    ]
    for change in mutations:
        r,o,c=model(True);change(r,o);require(qualify(r,o,c,[node],contract=contract),'invalid named-kill accepted');checks['negative']+=1
    r,o,c=model();require(qualify(r,o,c,[node],contract=contract),'survivor accepted');checks['negative']+=1
    bad=copy.deepcopy(contract);bad['primary_nodes']=['tests/other.py::test_other'];r,o,c=model(True);require(qualify(r,o,c,[node],contract=bad),'foreign primary accepted');checks['negative']+=1
    # Exact pre-reviewed SQLite semantics are a separate acceptance branch.
    native={'path':'src/trader/store/connection.py','sha256':'b'*64,'function':'execute','line_start':30,'line_end':40}
    nf={**{k:native[k] for k in ('path','sha256','function')},'line':35}
    semantic={'fqcn':'sqlite3.IntegrityError','semantics':{'args':['audit was late']},'required_frames':[origin,native],'terminal_frame':native}
    sc=copy.deepcopy(contract);sc['policy']='EXACT_M5_85_SEMANTIC_CALL'
    def semantic_model():
        r,o,c=model(True);o['calls'][0]['assertion_failure']=False;o['calls'][0]['exception']={'fqcn':semantic['fqcn'],'semantics':copy.deepcopy(semantic['semantics']),'frames':[copy.deepcopy(frame),copy.deepcopy(nf)],'terminal_frame':copy.deepcopy(nf)};return r,o,c
    r,o,c=semantic_model();require(not qualify(r,o,c,[node],contract=sc,semantic=semantic),'semantic positive');checks['positive']+=1
    for change in [lambda e:e.update(fqcn='builtins.AssertionError'),lambda e:e.update(fqcn='sqlite3.OperationalError'),lambda e:e.update(semantics={'args':['other failure']}),lambda e:e.update(semantics=None),lambda e:e.update(frames=[copy.deepcopy(frame)]),lambda e:e['frames'][-1].update(sha256='c'*64),lambda e:e['frames'][-1].update(line=99),lambda e:e.update(terminal_frame=copy.deepcopy(frame))]:
        r,o,c=semantic_model();change(o['calls'][0]['exception']);require(qualify(r,o,c,[node],contract=sc,semantic=semantic),'bad semantic accepted');checks['negative']+=1
    # Exact origin/root bijection; raw data must remain byte-for-byte unchanged.
    for root in ('.','tests/safebox'):
        file='tests/safebox/test_x.py';raw=(file if root=='.' else 'test_x.py')+'::test_x'
        inventory={file:digest,'pyproject.toml':'1'*64,'tests/safebox/pytest.ini':'2'*64}
        config='pyproject.toml' if root=='.' else 'tests/safebox/pytest.ini'
        observed={'pytest_root':root,'pytest_config':{'path':config,'sha256':inventory[config]},'collected':[raw],'node_origins':{raw:{'path':file,'sha256':digest}},'calls':[{'id':raw}],'phases':[],'phase_problems':[]}
        report={'failures':[{'id':raw}]};before=json.dumps([report,observed],sort_keys=True)
        a,b=normalize_recorders(report,observed,inventory);require(b['collected']==[file+'::test_x'] and json.dumps([report,observed],sort_keys=True)==before,'namespace positive/raw immutability');checks['namespace_positive']+=1
    for change in [lambda r,o,p:o.update(pytest_root='tests'),lambda r,o,p:o['pytest_config'].update(sha256='3'*64),lambda r,o,p:o.update(node_origins={}),lambda r,o,p:o['node_origins'][raw].update(path='tests/foreign/test_x.py'),lambda r,o,p:o['node_origins'][raw].update(path='tests/safebox/../foreign/test_x.py'),lambda r,o,p:o['node_origins'][raw].update(sha256='4'*64),lambda r,o,p:o['collected'].append(raw),lambda r,o,p:o['calls'][0].update(id='test_y.py::test_x'),lambda r,o,p:r['failures'][0].update(id='test_y.py::test_x')]:
        r=copy.deepcopy(report);o=copy.deepcopy(observed);p=copy.deepcopy(inventory);change(r,o,p)
        try:normalize_recorders(r,o,p)
        except ValueError:checks['namespace_negative']+=1
        else:raise ValueError('bad namespace accepted')
    data=b'original';item={'path':'src/test.py','data_base64':base64.b64encode(data).decode(),'payload_sha256':sha(data),'base_sha256':'f'*64}
    require(payload_bytes(item)==data,'payload positive');checks['positive']+=1
    for key,value in [('path','../outside.py'),('path','/absolute.py'),('payload_sha256','e'*64),('data_base64','INVALID BASE64')]:
        bad={**item,key:value}
        try:payload_bytes(bad)
        except (ValueError,base64.binascii.Error):checks['negative']+=1
        else:raise ValueError('bad payload accepted')
    # Real filesystem controls: the root itself must be physical, not merely its children.
    parent=Path(__file__).resolve().parent
    with tempfile.TemporaryDirectory(prefix='root-identity-control-',dir=parent) as tmp:
        root=Path(tmp);require(root.resolve().is_relative_to(parent),'temporary control outside owned folder')
        physical=root/'physical';physical.mkdir();(physical/'sample.txt').write_bytes(b'identity')
        require(scan(physical,frozenset())==({'sample.txt':sha(b'identity')},[]),'physical directory positive');checks['positive']+=1
        ordinary_file=root/'not-directory';ordinary_file.write_bytes(b'identity')
        try:scan(ordinary_file,frozenset())
        except ValueError:checks['negative']+=1
        else:raise ValueError('root regular file accepted')
        # This Windows token cannot create symlinks (WinError1314 preserved).
        # Model only root lstat/link metadata; os.walk and bytes use the real target.
        # Without the entry guard, the old scan accepts that identical backing tree.
        class ModeledLinkedRoot:
            def __fspath__(self):return str(physical)
            def lstat(self):
                actual=list(physical.lstat());actual[0]=stat.S_IFLNK|0o777
                return os.stat_result(actual)
            def is_symlink(self):return True
            def is_junction(self):return False
        linked=ModeledLinkedRoot()
        require(list(os.walk(linked))[0][0]==str(physical),'modeled root has actual traversable identical backing')
        try:scan(linked,frozenset())
        except ValueError:checks['negative']+=1
        else:raise ValueError('root symlink accepted')
    checks['root_controls']={'physical_directory':'actual filesystem','regular_file':'actual filesystem','symlink':'modeled lstat/link root, actual identical physical backing; Windows creation privilege absent, no actual symlink claim'}
    return checks
if __name__=='__main__':print(json.dumps(controls_test(),sort_keys=True))
