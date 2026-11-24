from pathlib import Path
import ast,hashlib,json
A=Path('C:/Users/NSDAA/CRYPTO/.cache/p7-claude-provider/continuation-20261124/brain-role-native-control')
p=A/'candidate/scripts/linux_gate.py';s=p.read_text(encoding='utf-8')
s=s.replace('"derived_installer_sha256", "artifact_sha256", "installed_tree_sha256")','"derived_installer_sha256", "artifact_sha256", "installed_tree_sha256", "fixture_tar_sha256", "fixture_context_sha256")')
s=s.replace('or replies[0]["observation"]["tar_sha256"] != replies[1]["observation"]["tar_sha256"]','or replies[0]["observation"]["tar_sha256"] != report["fixture_tar_sha256"]\n        or replies[1]["observation"]["tar_sha256"] != report["fixture_tar_sha256"]')
s=s.replace('"fixture_approval_only": True, "fixture_artifact_bytes": 128,','"fixture_approval_only": True, "fixture_artifact_bytes": 128, "approval_row_replacements": 1,')
ast.parse(s);p.write_text(s,encoding='utf-8',newline='\n')
p=A/'candidate/tests/unit/scaffold/test_linux_gate_precondition.py';s=p.read_text(encoding='utf-8')
s=s.replace('CASES = (control.ROLE_CASE, control.METADATA_CASE, control.ADV12_CASE, "cli-installed")','CASES = (control.ROLE_CASE, control.METADATA_CASE, control.ADV12_CASE, "cli-installed", gate.BRAIN_CLI_NATIVE_CASE)')
s=s.replace('        control.ROLE_CASE,\n        control.ADV12_CASE,\n    }','        control.ROLE_CASE,\n        control.ADV12_CASE,\n        gate.BRAIN_CLI_NATIVE_CASE,\n    }',1)
s=s.replace('RouterJob("pytest", "A", (), case), s2.link','RouterJob("pytest", "B" if case == gate.BRAIN_CLI_NATIVE_CASE else "A", (), case), s2.link')
s=s.replace('def retire(self, _scope: object, *, metadata: bool = False, cli: bool = False) -> None:\n                events.append(f"retire cli={cli}" if cli else f"retire metadata={metadata}")','''def retire(self, _scope: object, *, metadata: bool = False, cli: bool = False, brain_cli: bool = False) -> None:
                events.append("retire brain_cli=True" if brain_cli else f"retire cli={cli}" if cli else f"retire metadata={metadata}")''')
s=s.replace('        module.run_cli_install = partial(_cli_fixture_run, events)','''        module.run_cli_install = partial(_cli_fixture_run, events)
        module.run_brain_cli_install = lambda: events.append("run_brain_cli_install") or {}''')
s=s.replace('{"cli-installed": "B"}.get(case, "A")','{"cli-installed": "B", gate.BRAIN_CLI_NATIVE_CASE: "B"}.get(case, "A")')
s=s.replace('    assert "run_cli_install" not in env.events','    assert "run_cli_install" not in env.events\n    assert "run_brain_cli_install" not in env.events')
s=s.replace('    expected_run = "run_cli_install" if case == "cli-installed" else "run_installed_role"','''    expected_run = (
        "run_brain_cli_install" if case == gate.BRAIN_CLI_NATIVE_CASE else
        "run_cli_install" if case == "cli-installed" else "run_installed_role"
    )''')
s=s.replace('    assert dict(control.ROLE_PRECONDITIONS) == {\n','''    assert dict(control.ROLE_PRECONDITIONS) == {
        "brain-cli-installed": (
            ("caps_drop", ("PRESENT",)),
            ("caps_required", ("PRESENT",)),
            ("container", ("TRADER_TEST",)),
            ("credentials", ("ROOT",)),
            ("prefix_parents", ("ROOT_SAFE",)),
            ("prefixes", ("ABSENT",)),
        ),
''')
s+='''

def test_brain_cli_s3_uses_declared_native_readers_then_one_closed_runner(
    s3_env: Callable[..., _S3], capsys: pytest.CaptureFixture[str]
) -> None:
    """Mutant: dispatch the brain case before its declaration/census or twice."""
    env = s3_env("brain-cli-installed", _module())
    assert gate.router_role_inner_main(env.run) == EXIT_GREEN
    record = _printed(capsys)
    assert record["case"] == "brain-cli-installed"
    assert env.events.count("run_brain_cli_install") == 1
    assert env.events.count("retire brain_cli=True") == 1
    assert env.events.index("module") < env.events.index("fence") < env.events.index("run_brain_cli_install")


def test_brain_cli_missing_declaration_refuses_before_any_fence_or_child(
    s3_env: Callable[..., _S3], capsys: pytest.CaptureFixture[str]
) -> None:
    """Mutant: omit the new case's mandatory S3 declaration check."""
    table = dict(control.ROLE_PRECONDITIONS)
    del table["brain-cli-installed"]
    env = s3_env("brain-cli-installed", _module(ROLE_PRECONDITIONS=table))
    _record, refused = _refused_before_the_fence(env, capsys, ["DECLARATION"])
    assert refused.words == ("DECLARATION",)
'''
ast.parse(s);p.write_text(s,encoding='utf-8',newline='\n')
p=A/'candidate/tests/unit/scaffold/test_linux_gate_router.py';s=p.read_text(encoding='utf-8')
s+='''

# Brain-role CLI fixture: closed DATA grammar, not a native result or provider approval.
def _brain_cli_report_data() -> tuple[dict[str, Any], dict[str, Any], str]:
    run = "BRAIN--role-" + "f" * 32
    inputs = {
        "head": "a" * 40, "source_sha256": "b" * 64, "source_files": 17,
        "root_control_source": {"linux_gate.py": "c" * 64, "linux_si9_root_control.py": "d" * 64},
        "original_installer_sha256": "3" * 64,
    }
    def consumer(pid: int) -> dict[str, Any]:
        return {"pid": pid, "start_ticks": pid * 2, "uid": [1003] * 4, "gid": [1004] * 4,
                "groups": [], "caps": dict.fromkeys(("CapInh", "CapPrm", "CapEff", "CapBnd", "CapAmb"), 0),
                "no_new_privs": True, "wait_status": 0}
    def image(pid: int) -> dict[str, Any]:
        return {"pid": pid, "start_ticks": pid * 2, "uid": [0] * 4, "wait_status": 0, "eof": True, "reaped": True}
    def reply(token: str, status: str) -> dict[str, Any]:
        return {"format": "trader.native-release.v1", "request_id": token * 32,
                "operation": "cli-install", "provider": "claude_cli", "version": "2.1.292", "state": "PASS", "reason": status,
                "observation": {"status": status, "provider": "claude_cli", "version": "2.1.292",
                    "target_root": "/data/bin/claude_cli/2.1.292", "tar_sha256": "9" * 64,
                    "installed_tree_format": "brain.cli.tree.v1", "installed_tree_sha256": "7" * 64,
                    "installed_tree_measured": True, "activated": False, "executed": False}}
    report = {
        "format": "linux-gate.root-control.brain-cli-installed.v1", "case": "brain-cli-installed",
        "root_uid": [0,0,0], "root_gid": [0,0,0], "root_pid": 7, "machine": "aarch64", "python_version": "3.14.8",
        "source_head": inputs["head"], "source_sha256": inputs["source_sha256"], "source_files": 17,
        "source_before_after_held": True, "fixture_approval_only": True, "fixture_artifact_bytes": 128,
        "approval_row_replacements": 1, "original_installer_sha256": "3" * 64,
        "derived_installer_sha256": "5" * 64, "artifact_sha256": "6" * 64,
        "installed_tree_sha256": "7" * 64, "fixture_tar_sha256": "9" * 64, "fixture_context_sha256": "8" * 64,
        "root_replies": [reply("a", "CLI_TREE_INSTALLED"), reply("b", "CLI_TREE_ALREADY_INSTALLED")],
        "consumer_children": [consumer(11), consumer(12)], "image_children": [image(21), image(22)],
        "baseline_unbound": {"stage": "unbound", "first": {"accepted": False}}, "baseline_consumer": consumer(13),
        "duplicate_same_job": True, "restart_without_install": True, "physical_tree_unchanged": True,
        "foreign_operations_refused": True, "cleanup": "COMPLETE",
        "removed_prefixes": ["/scratch/brain-cli-installed-" + "f" * 32, "/data/bin", "/data/releases", "/run/trader-vps", "/opt/trader",
                             "/usr/local/lib/python3.14/site-packages/deploy", "/usr/local/lib/trader-vps"],
        "production_release_accepted": False, "tree_pin_published": False, "activated": False, "executed": False, "phase_accepted": False,
    }
    result = {"machine": "aarch64", "root_control": report, "complete": True,
              "root_control_source": inputs["root_control_source"],
              "steps": {"snapshot": {"exit":0,"files":17}, "root-control": {"exit":0}, "snapshot-after": {"exit":0,"files":17}}}
    return result, inputs, run


def test_brain_cli_job_is_one_closed_b_case_on_its_explicit_target() -> None:
    """Mutant: permit an A leg, caller selector, foreign case or default another target."""
    args = gate._parser().parse_args(["router-pytest", "--leg", "B", "--root-control", "brain-cli-installed", "--target", "test2"])
    job = gate._router_job_of(args)
    assert job == RouterJob("pytest", "B", (), "brain-cli-installed", "test2")
    assert job.step == "root-control-brain-cli-installed"
    for mode, leg, selectors, case in (
        ("pytest", "A", (), "brain-cli-installed"),
        ("pytest", "B", ("tests/unit",), "brain-cli-installed"),
        ("legs", "", (), "brain-cli-installed"),
        ("pytest", "B", (), "brain-cli-installed-shell"),
    ):
        with pytest.raises(UsageError):
            RouterJob(mode, leg, selectors, case, "test2")


def test_brain_cli_courier_reuses_public_recipe_and_current_source_pins(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Mutant: send the old case, an external payload, or omit an admitted IMAGE file."""
    names = {name: ("public " + name).encode() for name in (
        "scripts/linux_gate.py", "scripts/linux_si9_root_control.py",
        "scripts/deploy/build_claude_bundle.py", "scripts/deploy/verify_claude_bundle.py",
        "deps/locks/safebox.lock", "deploy/router/supervisor.py", "deploy/router/supervisor_image.py",
        "deploy/router/trader_release.py", "deploy/router/release_manifest.py", "deploy/router/brain_cli_install.py",
        "deploy/router/brain_root_policy.py", "deploy/router/brain_spawn_helper.py", "deploy/router/brain_account_homes.py",
        "requirements.lock", "requirements-dev.lock",
    )}
    seen, _blobs = _public_git_data(monkeypatch, names)
    pack = tmp_path / "router-pack.tar.gz"
    job = RouterJob("pytest", "B", (), "brain-cli-installed", "test2")
    _counts, sealed, source = gate._release_public_pack(tmp_path, pack, LABEL, job)
    monkeypatch.setattr(gate, "_role_prepare_courier", lambda *_args, **_kwargs: pytest.fail("OLD_COURIER"))
    inputs = gate._role_courier_inputs(tmp_path, pack, job, sealed, source)
    document = json.loads((tmp_path / "role-payload.json").read_bytes())
    binding = json.loads((tmp_path / "binding.json").read_bytes())
    with tarfile.open(tmp_path / "payload.tar.gz", "r:gz") as archive:
        assert archive.getnames() == ["release-inputs.json"]
        reader = archive.extractfile("release-inputs.json")
        assert reader is not None
        with reader:
            recipe = json.load(reader)
    assert document["case"] == recipe["case"] == "brain-cli-installed"
    assert document["format"] == "linux-gate.release-native-payload.v1"
    assert binding["format"] == "linux-gate.release-native-bootstrap-binding.v1"
    assert document["artifacts"].keys() == {"release-inputs.json"}
    assert inputs["original_installer_sha256"] == hashlib.sha256(names["deploy/router/brain_cli_install.py"]).hexdigest()
    assert recipe["source_files"] == document["source_files"]
    assert recipe["metadata"] == [list(row) for row in sealed.rows]
    assert not any(args[0] == "archive" for args in seen)


@pytest.mark.parametrize("missing", ["deploy/router/brain_account_homes.py", "scripts/deploy/verify_claude_bundle.py", "deps/locks/safebox.lock"])
def test_brain_cli_missing_public_closure_refuses_before_any_blob(
    missing: str, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Mutant: drop the closed metadata closure check and read/build from incomplete input."""
    names = {name: b"public DATA" for name in gate._BRAIN_CLI_REQUIRED_SOURCE if name != missing}
    seen, _blobs = _public_git_data(monkeypatch, names)
    with pytest.raises(gate.InfraError, match="brain CLI required public source closure"):
        gate._release_public_pack(tmp_path, tmp_path / "pack", LABEL, RouterJob("pytest", "B", (), "brain-cli-installed", "test2"))
    assert not any(args[0] in {"cat-file", "archive", "show"} for args in seen)


def test_brain_cli_native_report_is_component_only_with_optional_resource_metadata() -> None:
    """Mutant: omit a real role/restart/provenance judgment or use diagnostics as admission."""
    result, inputs, run = _brain_cli_report_data()
    assert gate.brain_cli_native_findings(result, inputs, run) == []
    result["root_control"]["resource_observations"] = [{"loadavg": None, "error_kind": "OSError"}]
    assert gate.brain_cli_native_findings(result, inputs, run) == []


@pytest.mark.parametrize(("path", "value"), [
    (("source_head",), "e" * 40), (("source_before_after_held",), False),
    (("fixture_approval_only",), False), (("fixture_artifact_bytes",), 129), (("approval_row_replacements",), 2),
    (("original_installer_sha256",), "e" * 64), (("derived_installer_sha256",), "3" * 64),
    (("baseline_unbound", "first", "accepted"), True), (("baseline_consumer", "uid"), [0] * 4),
    (("consumer_children", 0, "caps", "CapEff"), 1), (("consumer_children", 1, "wait_status"), 256),
    (("image_children", 0, "uid"), [1003] * 4), (("image_children", 1, "eof"), False),
    (("image_children", 1, "reaped"), False), (("image_children", 1, "wait_status"), 256),
    (("root_replies", 0, "request_id"), "b" * 32), (("root_replies", 1, "reason"), "CLI_TREE_INSTALLED"),
    (("root_replies", 1, "observation", "installed_tree_sha256"), "e" * 64),
    (("root_replies", 0, "observation", "tar_sha256"), "e" * 64),
    (("root_replies", 0, "observation", "activated"), True),
    (("restart_without_install",), False), (("duplicate_same_job",), False),
    (("physical_tree_unchanged",), False), (("foreign_operations_refused",), False),
    (("cleanup",), "UNKNOWN"), (("removed_prefixes",), []),
    (("production_release_accepted",), True), (("tree_pin_published",), True),
    (("activated",), True), (("executed",), True), (("phase_accepted",), True),
])
def test_brain_cli_native_report_rejects_unproven_native_or_promoted_facts(
    path: tuple[str | int, ...], value: Any
) -> None:
    result, inputs, run = _brain_cli_report_data()
    current: Any = result["root_control"]
    for key in path[:-1]:
        current = current[key]
    current[path[-1]] = value
    assert gate.brain_cli_native_findings(result, inputs, run)


def test_brain_cli_native_report_requires_exact_current_sources_and_steps() -> None:
    result, inputs, run = _brain_cli_report_data()
    result["root_control_source"]["linux_gate.py"] = "e" * 64
    assert gate.brain_cli_native_findings(result, {**inputs, "root_control_source": {"linux_gate.py": "c"*64,"linux_si9_root_control.py":"d"*64}}, run)
    result, inputs, run = _brain_cli_report_data()
    del result["steps"]["snapshot-after"]
    assert gate.brain_cli_native_findings(result, inputs, run)
    result, inputs, run = _brain_cli_report_data()
    result["root_control"]["image_children"][1] = result["root_control"]["image_children"][0].copy()
    assert gate.brain_cli_native_findings(result, inputs, run)


def test_brain_cli_retirement_proves_data_bin_absent(
    monkeypatch: pytest.MonkeyPatch
) -> None:
    """Mutant: reuse old release-only retirement and miss the installed CLI prefix."""
    original = Path.lstat
    def observed(path: Path) -> os.stat_result:
        if str(path) == "/data/bin":
            return cast("os.stat_result", object())
        if str(path).startswith(("/scratch/", "/opt/", "/run/trader-vps", "/data/releases", "/usr/local/")):
            raise FileNotFoundError(path)
        return original(path)
    monkeypatch.setattr(Path, "lstat", observed)
    run = "BRAIN--role-" + "f" * 32
    gate._release_prefix_absence(run)
    with pytest.raises(gate.InfraError, match="prefix is not proven retired"):
        gate._release_prefix_absence(run, brain_cli=True)
'''
ast.parse(s);p.write_text(s,encoding='utf-8',newline='\n')
print('prepared direct tests and extended fixture provenance')