"""Finite E10 identity and named assertion control. No product imports."""
import ast,hashlib,importlib.util,json,os,re,stat,sys,zipfile
from pathlib import Path,PurePosixPath
def require(condition, message):
    if not condition:
        raise ValueError(message)

def sha(data):
    return hashlib.sha256(data).hexdigest()

def write_json(path, value):
    path.write_text(json.dumps(value, indent=2, ensure_ascii=True) + "\n", encoding="utf-8")

def load(path):
    return json.loads(path.read_text(encoding="utf-8"))

def gate_module(source):
    name = "si2_frozen_linux_gate"
    spec = importlib.util.spec_from_file_location(name, source / "scripts/linux_gate.py")
    require(spec is not None and spec.loader is not None, "gate import spec")
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module

def inventory(root, pruned):
    result = {}
    for current, directories, names in os.walk(root, followlinks=False):
        directories[:] = sorted(set(directories) - set(pruned))
        for name in directories:
            require(not (Path(current) / name).is_symlink(), "source directory symlink")
        for name in sorted(names):
            path = Path(current) / name
            require(stat.S_ISREG(path.lstat().st_mode) and not path.is_symlink(), "nonregular source")
            result[path.relative_to(root).as_posix()] = sha(path.read_bytes())
    return result

def verify_pins(root, pins):
    for name, digest in pins.items():
        path = root / name
        require(path.is_relative_to(root) and not path.is_symlink() and path.is_file(), "invalid pinned file: " + name)
        require(sha(path.read_bytes()) == digest, "pin mismatch: " + name)

def node_matches(node, selector):
    return node == selector or node.startswith(selector + "[")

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

BUNDLE=('controller.py','inner.py','common.py','strict_plugin.py','catalogue.json')

def directories(root,pruned):
    require(root.is_dir() and not root.is_symlink(),'root must be regular directory')
    result=set()
    for current,ds,names in os.walk(root,followlinks=False):
        ds[:]=sorted(set(ds)-set(pruned))
        for name in ds:
            p=Path(current)/name
            require(p.is_dir() and not p.is_symlink(),'directory type/symlink')
            result.add(p.relative_to(root).as_posix())
    return result

def archive_identity(archive,catalogue):
    require(archive.is_dir() and not archive.is_symlink(),'archive directory type')
    require(sha((archive/'manifest.json').read_bytes())==catalogue['source_manifest_sha256'],'manifest bytes')
    m=load(archive/'manifest.json')
    require(m['head']==catalogue['source_head'] and len(m['files'])==catalogue['source_files']==1595,'source head/files')
    require(sha((archive/'source.zip').read_bytes())==m['archive_sha256']==catalogue['source_zip_sha256'],'archive bytes')
    with zipfile.ZipFile(archive/'source.zip') as z:
        members=[x for x in z.infolist() if not x.is_dir()]
        require(len(members)==len(m['files']) and {x.filename for x in members}==set(m['files']),'ZIP exact members')
        for x in members:
            require(not stat.S_ISLNK(x.external_attr>>16) and sha(z.read(x))==m['files'][x.filename],'ZIP source pin')
    require(m['files']['scripts/linux_gate.py']==catalogue['gate_sha256'],'gate manifest pin')
    return m

def target_bytes(root,item):
    require(item['target']=='src/trader_domain/venue_core.py','one exact target only')
    require(root.is_dir() and not root.is_symlink(),'source root type')
    path=root/item['target'];require(path.is_relative_to(root),'target outside source')
    for parent in path.parents:
        if parent==root:break
        require(parent.is_dir() and not parent.is_symlink(),'target parent type')
    require(path.is_file() and not path.is_symlink() and stat.S_ISREG(path.lstat().st_mode),'target regular type')
    original=path.read_bytes();require(sha(original)==item['before_sha256'],'source target pristine hash')
    text=original.decode('utf-8');require(text.count(item['old'])==1,'one complete mutation anchor')
    changed=text.replace(item['old'],item['new']).encode('utf-8');ast.parse(changed)
    require(sha(changed)==item['mutated_sha256'] and changed!=original,'complete mutated target hash')
    return original,changed

def strict_qualify(report,observation,code,ids,*,witnesses=()):
    problems=[];calls=observation.get('calls',[]);kill=bool(witnesses);expected=set(ids)
    if code!=(1 if kill else 0) or report.get('exit_status')!=code or observation.get('exit_status')!=code:problems.append('exact pytest exit')
    if report.get('deselected')!=0 or report.get('skips'):problems.append('skip/deselection')
    outcomes=report.get('outcomes',{})
    if any(v for k,v in outcomes.items() if k not in {'passed','failed'}):problems.append('error/skip/xfail outcome')
    collected=observation.get('collected',[])
    if len(collected)!=len(expected) or set(collected)!=expected or len(calls)!=len(expected) or {c.get('id') for c in calls}!=expected:problems.append('foreign/missing/duplicate node')
    if any(c.get('outcome') not in {'passed','failed'} for c in calls):problems.append('nonterminal call')
    phases=observation.get('phases',[]);triples={(x.get('id'),x.get('when')) for x in phases}
    if observation.get('telemetry_schema')!='si2-r3-exact-causal-v1' or len(phases)!=3*len(expected) or triples!={(n,p) for n in expected for p in ('setup','call','teardown')}:problems.append('exact three phases')
    if observation.get('phase_problems') or any(x.get('outcome')!='passed' for x in phases if x.get('when')!='call'):problems.append('setup/teardown failure')
    if {x.get('id'):x.get('outcome') for x in phases if x.get('when')=='call'}!={x.get('id'):x.get('outcome') for x in calls}:problems.append('call/phase parity')
    failed=[c for c in calls if c.get('outcome')=='failed'];recorded=report.get('failures',[])
    if outcomes.get('passed',0)!=sum(c.get('outcome')=='passed' for c in calls) or outcomes.get('failed',0)!=len(failed):problems.append('official outcome parity')
    if kill:
        if len(witnesses)!=len(failed) or {w['id'] for w in witnesses}!={c.get('id') for c in failed}:problems.append('all exact named assertion witnesses required')
        for c in failed:
            e=c.get('exception') or {};matches=[w for w in witnesses if c.get('id')==w['id'] and e.get('fqcn')==w['fqcn']=='builtins.AssertionError' and e.get('terminal_frame')==w['terminal_frame']]
            if c.get('assertion_failure') is not True or len(matches)!=1:problems.append('wrong assertion class/frame/source')
        if len(recorded)!=len(failed) or {x.get('id') for x in recorded}!={c.get('id') for c in failed} or any(x.get('kind')!='failed' for x in recorded):problems.append('official failure identity')
    elif failed or recorded or outcomes.get('passed')!=len(expected):problems.append('baseline/restored not all GREEN')
    return problems
