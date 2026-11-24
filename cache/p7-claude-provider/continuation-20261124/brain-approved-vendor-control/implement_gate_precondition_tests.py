from pathlib import Path
p=Path('C:/Users/NSDAA/CRYPTO/.cache/p7-claude-provider/continuation-20261124/brain-approved-vendor-control')
f=p/'candidate/scripts/linux_gate.py';lines=f.read_text(encoding='utf-8').splitlines(keepends=True);out=[];i=0
while i<len(lines):
 line=lines[i];out.append(line);i+=1
 if line.strip()=='BRAIN_CLI_NATIVE_CASE,':
  while i<len(lines) and lines[i].strip()=='BRAIN_CLI_APPROVED_NATIVE_CASE,':i+=1
  out.append(line.replace('BRAIN_CLI_NATIVE_CASE','BRAIN_CLI_APPROVED_NATIVE_CASE'))
f.write_text(''.join(out),encoding='utf-8',newline='\n')
f=p/'candidate/tests/unit/scaffold/test_linux_gate_precondition.py';s=f.read_text(encoding='utf-8')
s=s.replace('    gate.BRAIN_CLI_NATIVE_CASE,\n','    gate.BRAIN_CLI_NATIVE_CASE,\n    gate.BRAIN_CLI_APPROVED_NATIVE_CASE,\n')
s=s.replace('def _fixture_retirement_label(*, metadata: bool, cli: bool, brain_cli: bool) -> str:\n    if brain_cli:','def _fixture_retirement_label(*, metadata: bool, cli: bool, brain_cli: bool, brain_cli_approved: bool = False) -> str:\n    if brain_cli_approved:\n        return "retire brain_cli_approved=True"\n    if brain_cli:')
s=s.replace('                brain_cli: bool = False,\n            ) -> None:','                brain_cli: bool = False,\n                brain_cli_approved: bool = False,\n            ) -> None:')
s=s.replace('_fixture_retirement_label(metadata=metadata, cli=cli, brain_cli=brain_cli)','_fixture_retirement_label(metadata=metadata, cli=cli, brain_cli=brain_cli, brain_cli_approved=brain_cli_approved)')
s=s.replace('        module.run_brain_cli_install = partial(_brain_cli_fixture_run, events)','        module.run_brain_cli_install = partial(_brain_cli_fixture_run, events)\n        module.run_brain_cli_approved_install = partial(_brain_cli_approved_fixture_run, events)')
s=s.replace('def _brain_cli_fixture_run(events: list[str]) -> dict[str, Any]:','def _brain_cli_approved_fixture_run(events: list[str]) -> dict[str, Any]:\n    events.append("run_brain_cli_approved_install")\n    return {}\n\n\ndef _brain_cli_fixture_run(events: list[str]) -> dict[str, Any]:')
s=s.replace('{"cli-installed": "B", gate.BRAIN_CLI_NATIVE_CASE: "B"}.get(case, "A")','{"cli-installed": "B", gate.BRAIN_CLI_NATIVE_CASE: "B", gate.BRAIN_CLI_APPROVED_NATIVE_CASE: "B"}.get(case, "A")')
s=s.replace('    assert "run_brain_cli_install" not in env.events','    assert "run_brain_cli_install" not in env.events\n    assert "run_brain_cli_approved_install" not in env.events')
needle='''        "brain-cli-installed": (
            ("caps_drop", ("PRESENT",)),
            ("caps_required", ("PRESENT",)),
            ("container", ("TRADER_TEST",)),
            ("credentials", ("ROOT",)),
            ("prefix_parents", ("ROOT_SAFE",)),
            ("prefixes", ("ABSENT",)),
        ),'''
assert s.count(needle)==1;s=s.replace(needle,needle+'\n'+needle.replace('brain-cli-installed','brain-cli-approved-installed'))
s+='''

def test_approved_brain_cli_s3_declares_then_runs_one_original_runner(
    s3_env: Callable[..., _S3], capsys: pytest.CaptureFixture[str]
) -> None:
    env = s3_env("brain-cli-approved-installed", _module())
    assert gate.router_role_inner_main(env.run) == EXIT_GREEN
    record = _printed(capsys)
    assert record["case"] == "brain-cli-approved-installed"
    assert env.events.count("run_brain_cli_approved_install") == 1
    assert env.events.count("retire brain_cli_approved=True") == 1
    assert env.events.index("module") < env.events.index("fence") < env.events.index("run_brain_cli_approved_install")


def test_approved_brain_cli_missing_declaration_refuses_before_fence(
    s3_env: Callable[..., _S3], capsys: pytest.CaptureFixture[str]
) -> None:
    table = dict(control.ROLE_PRECONDITIONS)
    del table["brain-cli-approved-installed"]
    env = s3_env("brain-cli-approved-installed", _module(ROLE_PRECONDITIONS=table))
    _, refused = _refused_before_the_fence(env, capsys, ["DECLARATION"])
    assert refused.words == ("DECLARATION",)
'''
f.write_text(s,encoding='utf-8',newline='\n')
print('Normalized closed sets and extended existing S3 causal fixture')