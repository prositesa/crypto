import ast,json,pathlib,shutil
b=pathlib.Path(r'C:/Users/NSDAA/CRYPTO/.cache/integration/p6-core-trade-native-01a20b61/union-d9-v1');oldcore=b.parent/'proposal-v1/scripts/linux_core_trade_control.py';candidate=b/'candidate';stage=b/'stage-p7';shutil.copytree(candidate,stage,dirs_exist_ok=True)
log=[]
def replace(s,old,new,count=1):
 assert s.count(old)==count,(old,s.count(old),count)
 log.append({'old':old,'occurrences':count});return s.replace(old,new)
p=candidate/'scripts/linux_gate.py';s=p.read_text(encoding='utf-8')
# Only literal enum rows; the existing P7 B-only condition is untouched.
assert s.count('"cli-installed",\n')==7,s.count('"cli-installed",\n')
import re
s,count=re.subn(r'(?m)^(\s*)"cli-installed",\n',lambda m:m[0]+m[1]+'"core-trade",\n',s);assert count==7,count
s=replace(s,'        validate_router_pytest_args(self.args)','        if self.root_control == "core-trade" and (self.leg != "B" or self.target != "test"):\n            raise UsageError("Core Trade accepts only one closed B job on Phase6 target test")\n        validate_router_pytest_args(self.args)')
s=replace(s,'        cli: bool = False,\n        brain_cli: bool = False,','        cli: bool = False,\n        brain_cli: bool = False,\n        core_trade: bool = False,')
s=replace(s,'        if cli:\n            if scope.directory is None:','        if core_trade:\n            if scope.directory is None:\n                raise InfraError("Core Trade scope retired")\n            _core_trade_control_module().prove_removed(scope.directory)\n        if cli:\n            if scope.directory is None:')
s=replace(s,'            if cli\n            else (','            if cli or core_trade\n            else (')
s=replace(s,'    staging: Path, pack: Path, cache: Path, *, metadata: bool = False, cli: bool = False\n','    staging: Path, pack: Path, cache: Path, *, metadata: bool = False, cli: bool = False,\n    core_trade: bool = False,\n')
s=replace(s,'    if cli:\n        try:\n            artifacts = _cli_control_module()','    if core_trade:\n        try:\n            artifacts = _core_trade_control_module().fresh_artifacts(source, cache)\n        except (RuntimeError, ValueError, KeyError, TypeError) as error:\n            raise InfraError("closed native Core Trade source or wheel payload refused") from error\n    elif cli:\n        try:\n            artifacts = _cli_control_module()')
s=replace(s,'        "format": "linux-gate.cli-installed-payload.v1"\n        if cli','        "format": "linux-gate.core-trade-payload.v1"\n        if core_trade\n        else "linux-gate.cli-installed-payload.v1"\n        if cli')
s=replace(s,'    if cli:\n        return {\n            "binding_sha256":','    if cli or core_trade:\n        return {\n            "binding_sha256":')
s=replace(s,'    return (\n        _role_prepare_courier(staging, pack, _root_role_cache(), cli=True)','    return (\n        _role_prepare_courier(staging, pack, _root_role_cache(), core_trade=True)\n        if job.root_control == "core-trade"\n        else _role_prepare_courier(staging, pack, _root_role_cache(), cli=True)')
s=replace(s,'    if case == "cli-installed":','    if case == "core-trade":\n        report = cast("dict[str, Any]", _core_trade_control_module().run())\n        fence.retire(scope, core_trade=True)\n        return report\n    if case == "cli-installed":')
s=replace(s,'        if job.root_control == "cli-installed":\n            pins[','        if job.root_control == "core-trade":\n            pins["linux_core_trade_control.py"] = hashlib.sha256(\n                (ROOT / "scripts/linux_core_trade_control.py").read_bytes()\n            ).hexdigest()\n        if job.root_control == "cli-installed":\n            pins[')
s=replace(s,'    findings = (\n        _cli_control_module().findings(','    findings = (\n        _core_trade_control_module().findings(\n            result or {},\n            counts["role_inputs"],\n            {\n                name: hashlib.sha256((ROOT / "scripts" / name).read_bytes()).hexdigest()\n                for name in ("linux_gate.py", "linux_si9_root_control.py", "linux_core_trade_control.py")\n            },\n        )\n        if job.root_control == "core-trade"\n        else _cli_control_module().findings(')
s=replace(s,'                "NATIVE_INSTALLER_COMPONENT_ONLY"\n                if job.root_control','                "NATIVE_CORE_TRADE_COMPONENT_ONLY"\n                if job.root_control == "core-trade"\n                else "NATIVE_INSTALLER_COMPONENT_ONLY"\n                if job.root_control')
helper='''def _core_trade_control_module() -> Any:  # noqa: ANN401 - protected fixed helper
    """One additive closed Core Trade case; no caller module/path/command API."""
    path = ROOT / "scripts/linux_core_trade_control.py"
    name = "_closed_core_trade_control"
    spec = importlib.util.spec_from_file_location(name, path)
    if spec is None or spec.loader is None:
        raise InfraError("native Core Trade helper unavailable")
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


'''
s=replace(s,'def _cli_control_module() -> Any:',helper+'def _cli_control_module() -> Any:')
s=replace(s,'def retire(  # noqa: C901 -- One original native fence/retirement scope for the closed cases.','def retire(  # noqa: C901, PLR0912 -- One native fence/retirement scope for the closed cases.')
p.write_text(s,encoding='utf-8',newline='\n')
p=candidate/'scripts/linux_si9_root_control.py';s=p.read_text(encoding='utf-8');s=replace(s,'        # The installer owns only its random /run fixture, not the global role prefixes.','''        # Core Trade owns only its protected nonce subtree, not global role prefixes.
        "core-trade": (
            ("caps_drop", ("PRESENT",)),
            ("caps_required", ("PRESENT",)),
            ("container", ("TRADER_TEST",)),
            ("credentials", ("ROOT",)),
            ("prefix_parents", ("ROOT_SAFE",)),
        ),
        # The installer owns only its random /run fixture, not the global role prefixes.''');p.write_text(s,encoding='utf-8',newline='\n')
s=oldcore.read_text(encoding='utf-8');s=replace(s,'366a6a4fede9f106eca45c9987640df1583134f945c1dcff91c7ce2dcdf26f05','9bdd0135d628176c6373a390d9d37d8e90e2cafb59ca1acc9a6b9696fcdd1933');(candidate/'scripts/linux_core_trade_control.py').write_text(s,encoding='utf-8',newline='\n')
(b/'prep/CORE-CONTEXT-EDITS.json').write_text(json.dumps({'mode':'CACHE_ONLY_CONTEXTUAL_ADDITIONS_ON_D9_PLUS_P7','changes':log,'runtime':'UNRUN'},indent=2)+'\n',encoding='utf-8');print('Core additive source prepared over current d9+P7 contexts')
