from pathlib import Path
import ast
root=Path(r'C:/Users/NSDAA/CRYPTO/.cache/p7-claude-provider/continuation-20261124/s1')
s=(root/'before/tests/unit/deploy/test_release_tool_cli.py').read_text(encoding='utf-8')
tree=ast.parse(s)
lines=s.splitlines(keepends=True)
changes=[]
for n in tree.body:
    if not isinstance(n,ast.FunctionDef):
        continue
    name=n.name
    start=n.lineno-1
    body=''.join(lines[start:n.end_lineno])
    if name=='_intake_debt':
        body=''
    elif name=='test_failed_intake_cleanup_keeps_both_errors_and_debt':
        body=body.replace(name,'test_failed_intake_cleanup_keeps_both_errors_and_owned_stage')
        body=body[:body.index('    debt = _intake_debt(primary)')]+'''    stages = list(target(root).parent.glob("stage-*"))
    assert len(stages) == 1
    assert sorted(item.name for item in stages[0].iterdir()) == [
        release.CLI_BUNDLE, release.CLI_RECORD
    ]
    assert not target(root).exists()
'''
    elif name=='test_postrename_fsync_failure_keeps_published_identity_and_reports_unknown':
        body=body.replace(name,'test_postrename_fsync_failure_keeps_published_bytes_and_original_error')
        a=body.index('    debt = _intake_debt(failure)')
        b=body.index('    assert (target(root) / release.CLI_BUNDLE)',a)
        body=body[:a]+body[b:]
    elif name=='test_intake_cleanup_never_removes_a_replaced_stage':
        a=body.index('    debt = _intake_debt(failure)')
        body=body[:a]+'''    stages = list(target(root).parent.glob("stage-*"))
    assert len(stages) == 1
    assert (stages[0] / "foreign").read_bytes() == b"preserve replacement"
    retained = target(root).parent / "retained-original"
    assert (retained / release.CLI_BUNDLE).read_bytes() == PAYLOAD
    cause = failure.__cause__
    assert isinstance(cause, BaseExceptionGroup)
    assert any(str(error) == "CLI_STAGE_MEMBERS_REFUSED" for error in cause.exceptions)
'''
    elif name=='test_main_intake_failure_retains_closed_cleanup_or_publication_evidence':
        body=body.replace(name,'test_main_intake_failure_refuses_without_secret_or_path_output')
        a=body.index('    assert response == _intake_debt(primary)')
        b=body.index('    assert "secret-looking" not in output',a)
        body=body[:a]+'''    assert response == {"state": "REFUSED", "reason": "RELEASE_COMMAND_REFUSED"}
    assert target(root).exists() is after_rename
'''+body[b:]
    elif name=='test_intake_descriptor_close_failure_is_attempted_once_and_reported_unknown':
        body=body.replace(name,'test_intake_descriptor_close_failure_is_attempted_once_and_preserved')
    elif name=='test_cli_outer_retirement_preserves_first_failure_and_each_close_once':
        a=body.index('    debt = _intake_debt(primary)')
        b=body.index('    cause = primary.__cause__',a)
        body=body[:a]+body[b:]
    elif name=='test_cli_stage_first_metadata_failure_keeps_unknown_identity_and_original_error':
        body='''def test_cli_stage_first_metadata_failure_cleans_its_own_empty_stage(
    root: release.Directory, monkeypatch: pytest.MonkeyPatch
) -> None:
    failure = OSError(errno.EIO, "synthetic first stage metadata")
    original_child = release._CliDirectory.child
    original_fstat = os.fstat
    checking_stage = False
    failed = False

    def fstat(fd: int) -> os.stat_result:
        nonlocal failed
        if checking_stage and not failed:
            failed = True
            raise failure
        return original_fstat(fd)

    def child(
        directory: release._CliDirectory, name: str, *, group: int | None = None
    ) -> release._CliDirectory:
        nonlocal checking_stage
        checking_stage = name.startswith("stage-")
        try:
            return original_child(directory, name, group=group)
        finally:
            checking_stage = False

    # Causal control: the first metadata error occurs AFTER mkdir, before any stage identity.
    # Mutant: setting created only after versions.child(name) leaves this owned stage behind.
    monkeypatch.setattr(os, "fstat", fstat)
    monkeypatch.setattr(release._CliDirectory, "child", child)
    with pytest.raises(OSError, match="synthetic first stage metadata") as caught:
        release.Receiver(root, NoCommands(), None, None).cli_install(PROVIDER, VERSION, PAYLOAD)
    assert failed
    assert caught.value is failure
    assert list(target(root).parent.iterdir()) == []
    assert not target(root).exists()
'''
    elif name=='test_cli_stage_creation_failure_and_cleanup_failure_retain_both':
        a=body.index('    debt = _intake_debt(primary)')
        body=body[:a]+'''    retained = list(target(root).parent.glob("stage-*"))
    assert len(retained) == 1
    assert retained[0].is_dir()
    assert not target(root).exists()
'''
    elif name=='test_main_waits_for_root_retirement_before_any_cli_result':
        a=body.index('    assert row == _intake_debt(failure)')
        b=body.index('    assert output.count',a)
        body=body[:a]+'''    assert row == {"state": "REFUSED", "reason": "RELEASE_COMMAND_REFUSED"}
    assert target(root).exists()
'''+body[b:]
    if body:
        body=body.replace('    assert _intake_debt(failure)["intake"] == "REMOVED"\n','')
        body=body.replace('    assert _intake_debt(cancelled)["intake"] == "REMOVED"\n','')
        body=body.replace('    assert _intake_debt(failure)["descriptor"] == "CLOSE_UNKNOWN"\n','')
        body=body.replace('release._remove','release._cli_remove_stage')
        body=body.replace('_directory: release.Directory, _name: str, _identity: tuple[int, int]','_directory: release._CliDirectory, _name: str')
        body=body.replace('directory: release.Directory, name: str, identity: tuple[int, int]','directory: release._CliDirectory, name: str')
        body=body.replace('original_remove(directory, name, identity)','original_remove(directory, name)')
        body=body.replace('setattr(release, "_remove",','setattr(release, "_cli_remove_stage",')
        body=body.replace('_cli_session(root, VERSION)','_cli_session(root)')
    changes.append((start,n.end_lineno,body))
for a,b,value in reversed(changes):
    lines[a:b]=[value]
s=''.join(lines)
s=s.replace('{"provider": PROVIDER, "name": crashed, "state": "HOLD", "reason": "UNPUBLISHED_INTAKE"}','{"provider": PROVIDER, "name": crashed, "reason": "UNPUBLISHED_INTAKE"}')
assert '_intake_debt' not in s
assert '_remove"' not in s
f=root/'candidate/tests/unit/deploy/test_release_tool_cli.py'
f.parent.mkdir(parents=True,exist_ok=True)
f.write_text(s,encoding='utf-8',newline='\n')
print('candidate test AST nodes',len(ast.parse(s).body))
