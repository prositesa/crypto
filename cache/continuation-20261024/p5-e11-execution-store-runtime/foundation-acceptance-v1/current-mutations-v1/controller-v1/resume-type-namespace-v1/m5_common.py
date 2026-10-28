"""Finite P5 native mutation identity and exact CALL qualification. No product imports."""
import ast,base64,hashlib,importlib.util,json,os,re,stat,sys,zipfile
from pathlib import Path,PurePosixPath
BUNDLE=('controller.py','inner.py','m5_common.py','strict_plugin.py','payload.json','contracts.json','plan.json','proofs.json','selfcheck.py','retention.json')
SCHEMA='si2-r3-exact-causal-v1'
def require(condition, message):
    if not condition:
        raise ValueError(message)

def sha(data):
    return hashlib.sha256(data).hexdigest()

def write_json(path, value):
    path.write_text(json.dumps(value, indent=2, ensure_ascii=True) + "\n", encoding="utf-8")

def load(path):
    return json.loads(path.read_text(encoding="utf-8"))

def verify_pins(root, pins):
    for name, digest in pins.items():
        path = root / name
        require(path.is_relative_to(root) and not path.is_symlink() and path.is_file(), "invalid pinned file: " + name)
        require(sha(path.read_bytes()) == digest, "pin mismatch: " + name)

def selector_ast(source, selector):
    path, _, node = selector.partition("::")
    target = source / path
    require(target.is_relative_to(source) and target.is_file(), "unknown selected path: " + path)
    tree = ast.parse(target.read_text(encoding="utf-8"), filename=path)
    for function in ast.walk(tree):
        if not isinstance(function, (ast.FunctionDef, ast.AsyncFunctionDef)):
            continue
        for dec in function.decorator_list:
            if not (isinstance(dec, ast.Call) and isinstance(dec.func, ast.Attribute) and dec.func.attr == "parametrize"):
                continue
            names = dec.args[0] if dec.args else next((k.value for k in dec.keywords if k.arg == "argnames"), None)
            if isinstance(names, ast.Constant) and isinstance(names.value, str):
                values = [s.strip() for s in names.value.split(",")]
            elif isinstance(names, (ast.Tuple, ast.List)):
                values = [x.value for x in names.elts if isinstance(x, ast.Constant)]
            else:
                continue
            require("request" not in values, "pytest reserved parameter request: " + path)
    require(bool(node) and "::" not in node, "function-only SI2 selector expected")
    name = node.split("[", 1)[0]
    require(sum(isinstance(x, (ast.FunctionDef, ast.AsyncFunctionDef)) and x.name == name for x in tree.body) == 1,
            "unknown literal function: " + selector)

def normalize_recorders(report, observation, expected_inventory):
    """Bind relative pytest IDs to observed native item paths; never suffix-match."""
    root = observation.get("pytest_root")
    config = observation.get("pytest_config", {})
    allowed = {".": "pyproject.toml", "tests/safebox": "tests/safebox/pytest.ini"}
    require(root in allowed and config.get("path") == allowed[root], "unqualified pytest root/config")
    require(config["path"] in expected_inventory and bool(re.fullmatch("[0-9a-f]{64}", config.get("sha256", ""))) and config["sha256"] == expected_inventory[config["path"]], "pytest config source identity differs")
    collected = observation.get("collected", [])
    origins = observation.get("node_origins", {})
    require(isinstance(collected, list) and len(collected) == len(set(collected)) and set(origins) == set(collected), "raw node origin bijection differs")
    mapped = {}
    for raw in collected:
        origin = origins[raw]
        path = origin.get("path")
        require(isinstance(path, str) and "\\" not in path and not PurePosixPath(path).is_absolute() and ".." not in PurePosixPath(path).parts and PurePosixPath(path).as_posix() == path, "unsafe node source path")
        require(path in expected_inventory and path.startswith("tests/") and path.endswith(".py") and bool(re.fullmatch("[0-9a-f]{64}", origin.get("sha256", ""))) and origin["sha256"] == expected_inventory[path], "actual node file is not the exact trial source")
        prefix = "" if root == "." else root + "/"
        require(path.startswith(prefix), "actual test is outside observed pytest root")
        filename, sep, suffix = raw.partition("::")
        require(sep and suffix and filename == path[len(prefix):], "raw node path is not relative to actual observed root")
        mapped[raw] = path + "::" + suffix
    require(len(set(mapped.values())) == len(mapped), "canonical node identity collision")
    normal_observation = json.loads(json.dumps(observation))
    normal_observation["raw_to_canonical"] = mapped
    normal_observation["collected"] = [mapped[n] for n in collected]
    for group in ("calls", "phases", "phase_problems"):
        for call in normal_observation.get(group, []):
            require(call.get("id") in mapped, "event missing exact collected origin")
            call["id"] = mapped[call["id"]]
    for call in normal_observation.get("calls", []):
        event = call.get("exception")
        if event is None:
            continue
        frames = event.get("frames", [])
        require(event.get("terminal_frame") == (frames[-1] if frames else None), "terminal exception frame differs")
        for frame in frames:
            if "path" not in frame:
                require(frame.get("outside_work") is True, "unqualified outside-source frame")
                continue
            path = frame["path"]
            require(path in expected_inventory and frame.get("sha256") == expected_inventory[path]
                    and isinstance(frame.get("line"), int) and frame["line"] > 0
                    and isinstance(frame.get("function"), str), "exception source frame identity differs")
    normal_report = json.loads(json.dumps(report))
    for failure in normal_report.get("failures", []):
        require(failure.get("id") in mapped, "official failure missing exact collected origin")
        failure["id"] = mapped[failure["id"]]
    return normal_report, normal_observation

def gate_module(source,plan):
    require(sha((source/'scripts/linux_gate.py').read_bytes())==plan['gate_sha256'],'gate before import')
    name='p5_frozen_linux_gate';spec=importlib.util.spec_from_file_location(name,source/'scripts/linux_gate.py')
    require(spec is not None and spec.loader is not None,'gate spec')
    module=importlib.util.module_from_spec(spec);sys.modules[name]=module;spec.loader.exec_module(module)
    return module

def scan(root,pruned):
    require(stat.S_ISDIR(root.lstat().st_mode) and not root.is_symlink() and not root.is_junction(),'root must be a physical directory, not a file or link')
    found={};dirs=set()
    for current,children,names in os.walk(root,followlinks=False):
        children[:]=sorted(set(children)-set(pruned))
        for name in children:
            p=Path(current)/name
            require(stat.S_ISDIR(p.lstat().st_mode) and not p.is_symlink(),'nonregular directory')
            dirs.add(p.relative_to(root).as_posix())
        for name in sorted(names):
            p=Path(current)/name
            require(stat.S_ISREG(p.lstat().st_mode) and not p.is_symlink(),'nonregular file')
            found[p.relative_to(root).as_posix()]=sha(p.read_bytes())
    return found,sorted(dirs)

def expected_dirs(pins):
    return sorted({p.as_posix() for f in pins for p in PurePosixPath(f).parents if p.as_posix()!='.'})

def archive_identity(archive,plan,*,members=False):
    require(sha((archive/'manifest.json').read_bytes())==plan['manifest_sha256'],'manifest drift')
    m=load(archive/'manifest.json')
    require(m['head']==plan['source_head'] and len(m['files'])==plan['files'],'archive source binding')
    require(sha((archive/'source.zip').read_bytes())==plan['ZIP_sha256']==m['archive_sha256'],'ZIP drift')
    if members:
        with zipfile.ZipFile(archive/'source.zip') as z:
            entries=z.infolist();files=[x for x in entries if not x.is_dir()];dirs=[x for x in entries if x.is_dir()]
            require(len({x.filename for x in entries})==len(entries),'ZIP duplicate member')
            require(len(files)==len(m['files']) and {x.filename for x in files}==set(m['files']),'ZIP full file inventory')
            require({x.filename.rstrip('/') for x in dirs}==set(expected_dirs(m['files'])),'ZIP full directory inventory')
            for x in entries:
                require(not x.flag_bits&1 and stat.S_IFMT(x.external_attr>>16) in (0,stat.S_IFDIR if x.is_dir() else stat.S_IFREG),'ZIP member type')
                if not x.is_dir():require(sha(z.read(x))==m['files'][x.filename],'ZIP member hash')
    return m

def bundle_identity(root,pins):
    require(set(pins)==set(BUNDLE),'exact bundle fields')
    verify_pins(root,pins)
    require({p.name for p in root.glob('*.py')}=={p for p in BUNDLE if p.endswith('.py')},'unbound control Python file')

def payload_bytes(item):
    data=base64.b64decode(item['data_base64'],validate=True)
    require(sha(data)==item['payload_sha256'] and item['payload_sha256']!=item['base_sha256'],'payload hash')
    require(PurePosixPath(item['path']).as_posix()==item['path'] and not PurePosixPath(item['path']).is_absolute() and '..' not in PurePosixPath(item['path']).parts,'payload traversal')
    return data

def node_matches(node,selector):
    return node==selector or ('[' not in selector and node.startswith(selector+'['))

def frame_matches(frame,expected):
    return all(frame.get(k)==expected[k] for k in ('path','sha256','function')) and type(frame.get('line')) is int and expected['line_start']<=frame['line']<=expected['line_end']

def causal_failures(failed,contract,semantic):
    problems=[]
    if not any(any(node_matches(c['id'],s) for s in contract['primary_nodes']) for c in failed):problems.append('named primary witness did not fail')
    for c in failed:
        e=c.get('exception') or {};frames=e.get('frames',[])
        matching=[o for s,o in contract['test_origins'].items() if node_matches(c['id'],s)]
        if len(matching)!=1 or not any(frame_matches(f,matching[0]) for f in frames):problems.append('original named test frame missing');continue
        if contract['policy']=='EXACT_M5_85_SEMANTIC_CALL':
            if e.get('fqcn')!=semantic['fqcn'] or e.get('semantics')!=semantic['semantics']:problems.append('M5-85 exact SQLite type/args mismatch')
            if not all(any(frame_matches(f,want) for f in frames) for want in semantic['required_frames']):problems.append('M5-85 exact original native source frames missing')
            if not frame_matches(e.get('terminal_frame') or {},semantic['terminal_frame']):problems.append('M5-85 first native bad result frame differs')
        else:
            if not c.get('assertion_failure') or e.get('fqcn') not in ('builtins.AssertionError','builtins.Failed'):problems.append('generic nonassertion cannot kill')
            if e.get('fqcn')=='builtins.AssertionError' and not frame_matches(e.get('terminal_frame') or {},matching[0]):problems.append('product/internal assertion cannot replace named test assertion')
    return problems

def qualify(report,observed,code,expected,*,contract=None,semantic=None):
    kill=contract is not None;problems=[];out=report.get('outcomes',{});calls=observed.get('calls',[]);collected=observed.get('collected',[])
    if code!=(1 if kill else 0) or report.get('exit_status')!=code or observed.get('exit_status')!=code:problems.append('exit mismatch')
    if any(type(v) is not int or v<0 or (k not in ('passed','failed') and v) for k,v in out.items()):problems.append('nonpass outcome/invalid counts')
    if report.get('deselected')!=0 or report.get('skips'):problems.append('skip/deselection')
    if len(collected)!=len(set(collected)) or set(collected)!=set(expected):problems.append('collection identity')
    if len(calls)!=len(expected) or {c.get('id') for c in calls}!=set(expected):problems.append('call identity')
    if any(c.get('outcome') not in ('passed','failed') for c in calls):problems.append('nonterminal call')
    required={(n,p) for n in expected for p in ('setup','call','teardown')};phases=observed.get('phases',[])
    if observed.get('telemetry_schema')!=SCHEMA or len(phases)!=len(required) or {(p.get('id'),p.get('when')) for p in phases}!=required:problems.append('complete three phases missing')
    if observed.get('phase_problems') or any(p.get('outcome')!='passed' for p in phases if p.get('when')!='call'):problems.append('setup/teardown not green')
    if {p.get('id'):p.get('outcome') for p in phases if p.get('when')=='call'}!={c.get('id'):c.get('outcome') for c in calls}:problems.append('phase/call parity')
    failed=[c for c in calls if c.get('outcome')=='failed'];official=report.get('failures',[])
    if out.get('passed',0)!=sum(c.get('outcome')=='passed' for c in calls) or out.get('failed',0)!=len(failed):problems.append('outcome parity')
    if len(official)!=len(failed) or {x.get('id') for x in official}!={x.get('id') for x in failed} or any(x.get('kind')!='failed' for x in official):problems.append('official failure parity')
    if type(observed.get('pid')) is not int or observed['pid']<=0:problems.append('actual child PID missing')
    if kill:
        if not failed:problems.append('mutant survived')
        problems+=causal_failures(failed,contract,semantic)
    elif failed or out.get('passed',0)!=len(expected):problems.append('positive not fully green')
    return problems


def prior_data(prior,retention,plan,source_pins,payload,contracts,gate):
    """Requalify only the two finalized actual raw trials. No pytest, no imports of tests."""
    require(scan(prior,frozenset())==(retention['artifacts'],[]),'all prior raw artifacts/type/inventory seal')
    ext={}
    for name,item in retention['external'].items():
        raw=base64.b64decode(item['raw_base64'],validate=True)
        require(sha(raw)==item['sha256'],'prior external evidence raw hash')
        ext[name]=json.loads(raw)
    old_release=ext['ROOT-native-release.json'];old_prepared=ext['prepared.json'];old_review=ext['independent-review-by-si4-v2.json'];old_binding=ext['ROOT-release-binding.json']
    require(old_release['status']=='ROOT_RELEASED_EXACT_P5_14_B' and old_review['status']=='CLOSED0','actual old reviewed/released scope')
    require(old_release['controls']==old_prepared['controls']==retention['old_controls'],'old bundle release identity')
    require(old_release['prepared_sha256']==retention['external']['prepared.json']['sha256'] and old_release['review_sha256']==retention['external']['independent-review-by-si4-v2.json']['sha256'],'old prepared/review references')
    require(old_binding['release_sha256']==retention['external']['ROOT-native-release.json']['sha256'] and old_binding['all_nine_controls_verified'] is True,'old Root release binding')
    for k in ('source_head','manifest_sha256','ZIP_sha256','image_id'):
        require(old_release[k]==old_prepared[k]==plan[k],'old/current execution input '+k)
    require(old_release['M5_85_adjudication_sha256']==contracts['M5-85']['adjudication_sha256'],'old/new semantic contract unchanged')
    here=Path(__file__).resolve().parent
    for name in ('payload.json','contracts.json','strict_plugin.py'):
        require(sha((here/name).read_bytes())==retention['old_controls'][name],'prior/current witness/payload/observer drift')
    host=load(prior/'host-result.json');inner=load(prior/'result.json')
    require(host['status']==inner['status']=='RED_OR_UNQUALIFIED' and host['exit']==1 and host['timed_out'] is False,'prior must be finalized RED, no running/timeout')
    require(host['host_final_SOURCE_ZIP_image_controls_review_release_exact'] is True and inner['final_SOURCE_WORK_ZIP_controls_identity_exact'] is True,'prior final complete identity/restoration missing')
    require(host['controls']==inner['controls']==retention['old_controls'],'prior actual control bundle')
    require(host['release_sha256']==retention['external']['ROOT-native-release.json']['sha256'] and host['review_sha256']==retention['external']['independent-review-by-si4-v2.json']['sha256'] and host['prepared_sha256']==retention['external']['prepared.json']['sha256'],'prior actual review/release references')
    require(host['source_head']==inner['source_head']==plan['source_head'] and host['image_id']==inner['image_id']==plan['image_id'],'prior actual source/image')
    require(inner['manifest_sha256']==plan['manifest_sha256'] and inner['ZIP_sha256']==plan['ZIP_sha256'],'prior actual archive')
    require(inner['python']==plan['python'] and inner['machine']==plan['machine'] and inner['platform']=='linux' and inner['uid']==inner['euid']==1000,'prior native runtime/UID')
    summary=host['summary'];require(summary['python']==plan['python'] and summary['machine']==plan['machine'],'prior original prepare runtime')
    require(set(summary['steps'])=={'snapshot','install','run'} and summary['steps']['snapshot']['files']==plan['files'] and summary['steps']['snapshot']['skipped']==0 and summary['steps']['snapshot']['exit']==summary['steps']['install']['exit']==0 and summary['steps']['run']['exit']==1,'prior original prepare/attempt status')
    require(inner['native_trials_executed']==2 and len(inner['mutations'])==1 and inner['child_pids']==[15,37],'only actual finalized prior2 allowed')
    first=payload['mutations'][0];old=inner['mutations'][0]
    require(first['id']==old['id']=='M5-07' and old['killed'] is False and old['restored'] is True and old['mutated_files']=={first['path']:first['payload_sha256']},'only exact namespace-refused M507 allowed')
    require(inner['failure']=='01-M5-07: generic nonassertion cannot kill','unrelated old failure cannot be resumed')
    baseline=load(prior/'baseline.qualified.json');mutant=load(prior/'01-M5-07.qualified.json')
    require(baseline==inner['baseline'] and baseline['problems']==[] and mutant['problems']==['generic nonassertion cannot kill'],'old exact qualifier dispositions')
    require(baseline['identity_before_after'] is True and mutant['identity_before_after'] is True,'old exact per-trial identity')
    union=list(dict.fromkeys(s for x in payload['mutations'] for s in x['tests']))
    def requalify(name,selectors,expected_inventory,record,contract=None):
        official=prior/(name+'.official.json');observation=prior/(name+'.observation.json');log=prior/(name+'.log')
        require(record['official_sha256']==sha(official.read_bytes()) and record['observation_sha256']==sha(observation.read_bytes()) and record['log_sha256']==sha(log.read_bytes()),'old raw/report/log links')
        raw_report,raw_observed=load(official),load(observation)
        canonical_report,canonical_observed=normalize_recorders(raw_report,raw_observed,expected_inventory)
        require(load(prior/(name+'.canonical.official.json'))==canonical_report and load(prior/(name+'.canonical.observation.json'))==canonical_observed,'old canonical/raw exact parity')
        ids=record['expected_node_ids']
        require(ids and all(any(node_matches(n,s) for s in selectors) for n in ids) and all(any(node_matches(n,s) for n in ids) for s in selectors),'old exact selector coverage')
        prefix='/scratch/p5-fresh-'+name
        cmd=gate.leg_command('/p5-evidence/'+name+'.official.json',['-p','strict_plugin','--p5-observation=/p5-evidence/'+name+'.observation.json',*selectors]);cmd[1:1]=['-B','-X','pycache_prefix='+prefix]
        env=gate.child_environment({**gate.LEG_ENVIRONMENTS['B'],'PYTHONPATH':'/p5-control','PYTHONDONTWRITEBYTECODE':'1','PYTHONPYCACHEPREFIX':prefix})
        require(record['command']==cmd and record['environment']==env and record['selectors']==selectors,'prior exact original B command/env/profile')
        require(not qualify(canonical_report,canonical_observed,record['pytest_exit'],ids,contract=contract,semantic=contracts['M5-85']),'prior current strict requalification failed')
        return {**record,'problems':[],'retained_requalified':True,'old_problems_preserved':record['problems']}
    retained_baseline=requalify('baseline',union,source_pins,baseline)
    expected={**source_pins,first['path']:first['payload_sha256']}
    retained_mutant=requalify('01-M5-07',first['tests'],expected,mutant,contracts['mutations']['M5-07'])
    return {'baseline':retained_baseline,'M5-07':retained_mutant,'original_processes':2,'qualified_case_counts':{'baseline_passed':16,'mutant_failed':1},'retained_original_status':'RED_OR_UNQUALIFIED','raw_artifacts':retention['artifacts'],'old_controls':retention['old_controls'],'fresh_processes_missing':27}
