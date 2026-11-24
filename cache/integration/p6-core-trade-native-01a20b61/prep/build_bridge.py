import difflib,hashlib,json,pathlib,re
b=pathlib.Path(r'C:/Users/NSDAA/CRYPTO/.cache/integration/p6-core-trade-native-01a20b61');infra=pathlib.Path(r'C:/Users/NSDAA/CRYPTO/.cache/integration/p7-native55-source-81dd-20261124');out=b/'proposal-v1/scripts';(b/'before/scripts').mkdir(parents=True,exist_ok=True)
pins={};mutations=[]
def replace(s,old,new,count=1):
    assert s.count(old)==count,(old,s.count(old),count)
    mutations.append({'before':old,'occurrences':count});return s.replace(old,new)
name='linux_gate.py';data=(infra/'scripts'/name).read_bytes();(b/'before/scripts'/name).write_bytes(data);s=data.decode();pins['scripts/'+name]=hashlib.sha256(data).hexdigest()
s=replace(s,'"cli-installed",','"cli-installed",\n'+ ' '*16 +'"core-trade",',6)
s=replace(s,'"sbox-installed-adv12", "cli-installed"}', '"sbox-installed-adv12", "cli-installed", "core-trade"}')
s=replace(s,'        validate_router_pytest_args(self.args)', '        if self.root_control == "core-trade" and (self.leg != "B" or self.target != "test"):\n            raise UsageError("Core Trade accepts only one closed B job on Phase6 target test")\n        validate_router_pytest_args(self.args)')
s=replace(s,'        cli: bool = False,\n    ) -> None:', '        cli: bool = False,\n        core_trade: bool = False,\n    ) -> None:')
s=replace(s,'        if cli:\n            if scope.directory is None:', '        if core_trade:\n            if scope.directory is None:\n                raise InfraError("Core Trade scope retired")\n            _core_trade_control_module().prove_removed(scope.directory)\n        if cli:\n            if scope.directory is None:')
s=replace(s,'            if cli\n            else (', '            if cli or core_trade\n            else (')
s=replace(s,'    staging: Path, pack: Path, cache: Path, *, metadata: bool = False, cli: bool = False\n', '    staging: Path, pack: Path, cache: Path, *, metadata: bool = False, cli: bool = False,\n    core_trade: bool = False,\n')
s=replace(s,'    if cli:\n        try:\n            artifacts = _cli_control_module()', '    if core_trade:\n        try:\n            artifacts = _core_trade_control_module().fresh_artifacts(source, cache)\n        except (RuntimeError, ValueError, KeyError, TypeError) as error:\n            raise InfraError("closed native Core Trade source or wheel payload refused") from error\n    elif cli:\n        try:\n            artifacts = _cli_control_module()')
s=replace(s,'        "format": "linux-gate.cli-installed-payload.v1"\n        if cli', '        "format": "linux-gate.core-trade-payload.v1"\n        if core_trade\n        else "linux-gate.cli-installed-payload.v1"\n        if cli')
s=replace(s,'    if cli:\n        return {\n            "binding_sha256":', '    if cli or core_trade:\n        return {\n            "binding_sha256":')
s=replace(s,'    return (\n        _role_prepare_courier(staging, pack, _root_role_cache(), cli=True)', '    return (\n        _role_prepare_courier(staging, pack, _root_role_cache(), core_trade=True)\n        if job.root_control == "core-trade"\n        else _role_prepare_courier(staging, pack, _root_role_cache(), cli=True)')
s=replace(s,'    if case == "cli-installed":', '    if case == "core-trade":\n        report = _core_trade_control_module().run()\n        fence.retire(scope, core_trade=True)\n        return report\n    if case == "cli-installed":')
s=replace(s,'        if job.root_control == "cli-installed":\n            pins[', '        if job.root_control == "core-trade":\n            pins["linux_core_trade_control.py"] = hashlib.sha256(\n                (ROOT / "scripts/linux_core_trade_control.py").read_bytes()\n            ).hexdigest()\n        if job.root_control == "cli-installed":\n            pins[')
s=replace(s,'    findings = (\n        _cli_control_module().findings(', '    findings = (\n        _core_trade_control_module().findings(\n            result or {},\n            counts["role_inputs"],\n            {\n                name: hashlib.sha256((ROOT / "scripts" / name).read_bytes()).hexdigest()\n                for name in ("linux_gate.py", "linux_si9_root_control.py", "linux_core_trade_control.py")\n            },\n        )\n        if job.root_control == "core-trade"\n        else _cli_control_module().findings(')
s=replace(s,'                "NATIVE_INSTALLER_COMPONENT_ONLY"\n                if job.root_control', '                "NATIVE_CORE_TRADE_COMPONENT_ONLY"\n                if job.root_control == "core-trade"\n                else "NATIVE_INSTALLER_COMPONENT_ONLY"\n                if job.root_control')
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
(out/name).write_text(s,encoding='utf-8',newline='\n')
name='linux_si9_root_control.py';data=(infra/'scripts'/name).read_bytes();(b/'before/scripts'/name).write_bytes(data);s=data.decode();pins['scripts/'+name]=hashlib.sha256(data).hexdigest()
s=replace(s,'        # The installer owns only its random /run fixture, not the global role prefixes.', '''        # Core Trade owns only its protected nonce subtree, not global role prefixes.
        "core-trade": (
            ("caps_drop", ("PRESENT",)),
            ("caps_required", ("PRESENT",)),
            ("container", ("TRADER_TEST",)),
            ("credentials", ("ROOT",)),
            ("prefix_parents", ("ROOT_SAFE",)),
        ),
        # The installer owns only its random /run fixture, not the global role prefixes.''')
(out/name).write_text(s,encoding='utf-8',newline='\n')
(b/'prep/base-pins.json').write_text(json.dumps({'base':'81dd5fdb01092ad4d593bc51253680e5f6a1044a','pins':pins,'mutations':mutations,'runtime':'UNRUN'},indent=2)+'\n',encoding='utf-8')
print('Prepared gate/declaration adapter from exact81dd; no tracked writes')
