import pathlib,json
b=pathlib.Path(r'C:/Users/NSDAA/CRYPTO/.cache/integration/p6-core-trade-native-01a20b61/union-d9-v1');p=b/'candidate/tests/unit/scaffold/test_linux_gate_precondition.py';s=p.read_text(encoding='utf-8')
def rep(old,new,count=1):
 global s
 assert s.count(old)==count,(old,s.count(old),count)
 s=s.replace(old,new)
rep('    "cli-installed",\n    gate.BRAIN_CLI_NATIVE_CASE,','    "cli-installed",\n    "core-trade",\n    gate.BRAIN_CLI_NATIVE_CASE,')
rep('        gate.BRAIN_CLI_NATIVE_CASE,\n    }\n    declared, digest', '        gate.BRAIN_CLI_NATIVE_CASE,\n        "core-trade",\n    }\n    declared, digest')
rep('"B" if case == gate.BRAIN_CLI_NATIVE_CASE else "A"','"B" if case in {gate.BRAIN_CLI_NATIVE_CASE, "core-trade"} else "A"')
rep('def _fixture_retirement_label(*, metadata: bool, cli: bool, brain_cli: bool) -> str:\n    if brain_cli:', 'def _fixture_retirement_label(\n    *, metadata: bool, cli: bool, brain_cli: bool, core_trade: bool\n) -> str:\n    if core_trade:\n        return "retire core_trade=True"\n    if brain_cli:')
rep('            (*PACKED, "scripts/linux_cli_install_control.py") if case == "cli-installed" else PACKED','            (*PACKED, "scripts/linux_core_trade_control.py")\n            if case == "core-trade"\n            else (*PACKED, "scripts/linux_cli_install_control.py")\n            if case == "cli-installed"\n            else PACKED')
rep('                brain_cli: bool = False,\n            ) -> None:', '                brain_cli: bool = False,\n                core_trade: bool = False,\n            ) -> None:')
rep('_fixture_retirement_label(metadata=metadata, cli=cli, brain_cli=brain_cli)', '_fixture_retirement_label(\n                        metadata=metadata, cli=cli, brain_cli=brain_cli, core_trade=core_trade\n                    )')
rep('        module.run_brain_cli_install = partial(_brain_cli_fixture_run, events)','''        module.run_brain_cli_install = partial(_brain_cli_fixture_run, events)
        # Bookkeeping simulation only; this deliberately is not a native report.
        def core_trade_dispatch_data() -> dict[str, object]:
            events.append("run_core_trade")
            return {"unit_dispatch_only": True}

        monkeypatch.setattr(
            gate, "_core_trade_control_module", lambda: SimpleNamespace(run=core_trade_dispatch_data)
        )''')
rep('{"cli-installed": "B", gate.BRAIN_CLI_NATIVE_CASE: "B"}.get(case, "A")','{"cli-installed": "B", gate.BRAIN_CLI_NATIVE_CASE: "B", "core-trade": "B"}.get(case, "A")')
rep('    expected_run = (\n        "run_brain_cli_install"','    expected_run = (\n        "run_core_trade"\n        if case == "core-trade"\n        else "run_brain_cli_install"')
rep('    if case == "cli-installed":\n        assert env.events.count("run_cli_install") == 1','    if case == "core-trade":\n        assert env.events.count("run_core_trade") == 1\n        assert env.events.count("retire core_trade=True") == 1\n    if case == "cli-installed":\n        assert env.events.count("run_cli_install") == 1')
p.write_text(s,encoding='utf-8',newline='\n')
p=b/'candidate/tests/unit/scaffold/test_linux_gate_router.py';s=p.read_text(encoding='utf-8');s+='''


def test_core_trade_is_one_closed_b_case_on_the_phase6_target() -> None:
    """Only the fixed ten-scenario component case, never a command/selector/UID API."""
    args = gate._parser().parse_args([
        "router-pytest", "--leg", "B", "--root-control", "core-trade", "--target", "test"
    ])
    job = gate._router_job_of(args)
    assert job == RouterJob("pytest", "B", (), "core-trade", "test")
    assert job.step == "root-control-core-trade"
    for mode, leg, selectors, case, target in (
        ("pytest", "A", (), "core-trade", "test"),
        ("pytest", "B", ("tests/unit",), "core-trade", "test"),
        ("legs", "", (), "core-trade", "test"),
        ("pytest", "B", (), "core-trade-shell", "test"),
        ("pytest", "B", (), "core-trade", "test2"),
        ("pytest", "B", (), "core-trade", "test3"),
    ):
        with pytest.raises(UsageError):
            RouterJob(mode, leg, selectors, case, target)


def test_core_trade_dispatch_simulation_cannot_be_native_evidence() -> None:
    from scripts import linux_core_trade_control

    assert linux_core_trade_control.findings(
        {"complete": True, "root_control": {"unit_dispatch_only": True}}, {}, {}
    )
''';p.write_text(s,encoding='utf-8',newline='\n')
print('Core case scaffold extended without native report fabrication; adapter stays separate')
