"""Prepare source bytes only; never import product code or execute tests."""

from pathlib import Path
import ast
import hashlib
import json
import subprocess

ROOT = Path("C:/Users/NSDAA/CRYPTO")
AREA = Path(__file__).parent
BASE = "81dd5fdb01092ad4d593bc51253680e5f6a1044a"
PATHS = (
    "deploy/router/supervisor.py",
    "deploy/router/supervisor_image.py",
    "tests/unit/deploy/test_cli_release_transport.py",
    "tests/unit/deploy/test_brain_helper_barrier.py",
    "tests/unit/deploy/test_brain_runtime_policy.py",
    "tests/unit/deploy/test_brain_clock_daemon_relay.py",
)


def replace_once(text: str, old: str, new: str) -> str:
    assert text.count(old) == 1, (old[:100], text.count(old))
    return text.replace(old, new, 1)


before = {
    path: subprocess.check_output(["git", "show", BASE + ":" + path], cwd=ROOT)
    for path in PATHS
}
source = {path: body.decode("utf-8") for path, body in before.items()}

p = "deploy/router/supervisor.py"
source[p] = replace_once(
    source[p],
    "        self._release_enabled = False\n",
    "        self._release_enabled = False\n        self._release_cli_only = False\n",
)
source[p] = replace_once(
    source[p],
    '    def bind_release_channel(self) -> None:\n        """IMAGE binds one closed L10 purpose before this original listener starts."""\n',
    '    def bind_release_channel(self, *, cli_only: bool = False) -> None:\n'
    '        """IMAGE binds the original VPS channel or a brain CLI-only channel."""\n',
)
source[p] = replace_once(
    source[p],
    '            or self._release_enabled\n'
    '            or set(self.services) - {"sshd", "core", "portal"}\n',
    '            or self._release_enabled\n'
    '            or (\n'
    '                not _brain_role_shape(tuple(row.spec for row in self.services.values()))\n'
    '                if cli_only\n'
    '                else bool(set(self.services) - {"sshd", "core", "portal"})\n'
    '            )\n',
)
source[p] = replace_once(
    source[p],
    "        self._release_enabled = True\n",
    "        self._release_enabled = True\n        self._release_cli_only = cli_only\n",
)
source[p] = replace_once(
    source[p],
    '            not self._release_enabled\n            or self.stopping_at is not None\n',
    '            not self._release_enabled\n'
    '            or (self._release_cli_only and key[1] != "cli-install")\n'
    '            or self.stopping_at is not None\n',
)
kernel_sha = hashlib.sha256(source[p].encode("utf-8")).hexdigest()

p = "deploy/router/supervisor_image.py"
source[p] = replace_once(
    source[p],
    'KERNEL_SHA: Final = "451d0d9889f42418ae6c72f4cdd15e00f14da5708accd74842bff56e4a58926b"',
    'KERNEL_SHA: Final = "' + kernel_sha + '"',
)
source[p] = replace_once(
    source[p],
    '            installation_owner=configuration.installation_owner,\n        )\n'
    '        instance.listen(SUPCTL_GID)\n',
    '            installation_owner=configuration.installation_owner,\n        )\n'
    '        instance.bind_release_channel(cli_only=True)\n'
    '        instance.listen(SUPCTL_GID)\n',
)

p = "tests/unit/deploy/test_brain_clock_daemon_relay.py"
source[p] = replace_once(
    source[p],
    '_KERNEL_SHA = "451d0d9889f42418ae6c72f4cdd15e00f14da5708accd74842bff56e4a58926b"',
    '_KERNEL_SHA = "' + kernel_sha + '"',
)

p = "tests/unit/deploy/test_brain_helper_barrier.py"
source[p] = replace_once(
    source[p],
    '        return SimpleNamespace(listen=lambda _group: None, serve=lambda: None, close=lambda: None)\n',
    '        return SimpleNamespace(\n'
    '            bind_release_channel=lambda *, cli_only: None,\n'
    '            listen=lambda _group: None,\n'
    '            serve=lambda: None,\n'
    '            close=lambda: None,\n'
    '        )\n',
)

p = "tests/unit/deploy/test_brain_runtime_policy.py"
source[p] = replace_once(
    source[p],
    '        return SimpleNamespace(\n            listen=ssh_control,\n',
    '        def bind_release(*, cli_only: bool) -> None:\n'
    '            assert cli_only is True\n'
    '            events.append("CLI-only release binding")\n\n'
    '        return SimpleNamespace(\n'
    '            bind_release_channel=bind_release,\n'
    '            listen=ssh_control,\n',
)
source[p] = replace_once(
    source[p],
    '        "SSH construction",\n        "SSH control",\n',
    '        "SSH construction",\n        "CLI-only release binding",\n        "SSH control",\n',
)

p = "tests/unit/deploy/test_cli_release_transport.py"
source[p] += '''


@pytest.mark.parametrize("ssh_only", [False, True])
def test_brain_cli_channel_binds_the_existing_brain_role_graph(
    runtime: kernel.Supervisor,
    monkeypatch: pytest.MonkeyPatch,
    *,
    ssh_only: bool,
) -> None:
    """Role/admission DATA only; actual Root and IMAGE execution remain native duties."""
    from tests.unit.deploy.test_brain_helper_barrier import (  # noqa: PLC0415 -- Existing IMAGE declaration contract.
        _declared_brain_specs,
    )

    specs = _declared_brain_specs()
    if ssh_only:
        specs = specs[:1]
    runtime.services = {spec.name: kernel.Runtime(spec) for spec in specs}
    monkeypatch.setattr(os, "getresuid", lambda: (0, 0, 0))
    # Causal old-source control: the VPS-only binder cannot bind either genuine brain graph.
    runtime.bind_release_channel(cli_only=True)
    sentinel = OSError("synthetic original fork boundary")
    calls: list[tuple[str, ...]] = []

    def fork(
        argv: tuple[str, ...], _cwd: Path, _environment: object, keypipe: object, **options: object
    ) -> NoReturn:
        calls.append(argv)
        assert keypipe is None
        assert options["track_pidfd"] is True
        raise sentinel

    monkeypatch.setattr(kernel, "_fork_exec", fork)
    with pytest.raises(OSError, match="synthetic original fork boundary") as caught:
        runtime._release_request(FRAME, 19)
    assert caught.value is sentinel
    assert calls == [
        (
            "/usr/local/bin/python3",
            "-I",
            "-B",
            "/usr/local/lib/trader-vps/supervisor_image.py",
            "--release-job",
            "cli-install",
            "claude_cli",
            "2.1.292",
            "a" * 32,
        )
    ]
    assert runtime._release_run is None


def test_brain_cli_binding_refuses_a_vps_graph_before_enabling_release(
    runtime: kernel.Supervisor, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(os, "getresuid", lambda: (0, 0, 0))
    with pytest.raises(kernel.SupervisorError, match="release binding stage refused"):
        runtime.bind_release_channel(cli_only=True)
    assert runtime._release_enabled is False


@pytest.mark.parametrize("operation", ["observe", "selfcheck"])
def test_brain_cli_channel_never_grants_vps_release_operations(
    runtime: kernel.Supervisor, monkeypatch: pytest.MonkeyPatch, operation: str
) -> None:
    from tests.unit.deploy.test_brain_helper_barrier import (  # noqa: PLC0415 -- Existing IMAGE declaration contract.
        _declared_brain_specs,
    )

    runtime.services = {spec.name: kernel.Runtime(spec) for spec in _declared_brain_specs()}
    monkeypatch.setattr(os, "getresuid", lambda: (0, 0, 0))
    runtime.bind_release_channel(cli_only=True)

    def forbidden(*_args: object, **_kwargs: object) -> NoReturn:
        raise AssertionError("foreign operation reached the original child owner")

    fields: dict[str, object] = {
        "verb": "release." + operation,
        "request_id": "b" * 32,
        "operation": operation,
        "candidate": "1.0.0",
        "bundle_sha256": "c" * 64,
    }
    monkeypatch.setattr(kernel, "_fork_exec", forbidden)
    # Mutant: omit CLI-only operation admission; this reaches forbidden() instead.
    with pytest.raises(kernel.SupervisorError, match="release channel unavailable"):
        runtime._release_request(fields, 19)
    assert runtime._release_run is None


def test_brain_cli_channel_reuses_its_existing_owned_request_and_poll(
    runtime: kernel.Supervisor, monkeypatch: pytest.MonkeyPatch
) -> None:
    from tests.unit.deploy.test_brain_helper_barrier import (  # noqa: PLC0415 -- Existing IMAGE declaration contract.
        _declared_brain_specs,
    )

    runtime.services = {spec.name: kernel.Runtime(spec) for spec in _declared_brain_specs()}
    monkeypatch.setattr(os, "getresuid", lambda: (0, 0, 0))
    runtime.bind_release_channel(cli_only=True)
    pending = _run()  # Existing metadata-only owner fixture, not a native-child witness.
    runtime._release_run = pending

    def forbidden(*_args: object, **_kwargs: object) -> NoReturn:
        raise AssertionError("duplicate original child launch")

    monkeypatch.setattr(kernel, "_fork_exec", forbidden)
    try:
        first = runtime._release_request(FRAME, 19)
        assert first == runtime._release_request({**FRAME, "verb": "release.poll"}, 20)
        assert first["state"] == "PENDING"
        assert first["request_id"] == "a" * 32
        assert runtime._release_run is pending
        with pytest.raises(kernel.SupervisorError, match="release slot busy"):
            runtime._release_request({**FRAME, "request_id": "b" * 32}, 21)
    finally:
        runtime._release_run = None
'''

rows = []
chunks = []
for path in PATHS:
    old = before[path]
    new = source[path].encode("utf-8")
    ast.parse(new, filename=path)
    before_path = AREA / "before" / path
    candidate_path = AREA / "candidate" / path
    before_path.parent.mkdir(parents=True, exist_ok=True)
    candidate_path.parent.mkdir(parents=True, exist_ok=True)
    for destination, body in ((before_path, old), (candidate_path, new)):
        if destination.exists():
            assert destination.read_bytes() == body, destination
        else:
            destination.write_bytes(body)
    old_blob = subprocess.check_output(["git", "hash-object", "--stdin"], input=old, cwd=ROOT).decode().strip()
    new_blob = subprocess.check_output(["git", "hash-object", "--stdin"], input=new, cwd=ROOT).decode().strip()
    import difflib
    diff = ''.join(difflib.unified_diff(old.decode().splitlines(keepends=True), new.decode().splitlines(keepends=True), fromfile="a/"+path, tofile="b/"+path))
    chunks.append("diff --git a/" + path + " b/" + path + "\nindex " + old_blob + ".." + new_blob + " 100644\n" + diff)
    rows.append({"path":path,"base_blob":old_blob,"target_blob":new_blob,"base_sha256":hashlib.sha256(old).hexdigest(),"target_sha256":hashlib.sha256(new).hexdigest()})
patch = ''.join(chunks).encode()
packet = {"format":"p7.brain-role-admission.proposal.v1","base":BASE,"status":"CACHE_SOURCE_ONLY_UNRUN_PENDING_LINUX_OWNER_ADOPTION_REVIEW","actual_source_edited":False,"native55_source_inputs_changed":False,"kernel_sha256":kernel_sha,"paths":rows,"patch_sha256":hashlib.sha256(patch).hexdigest(),"validation":"AST_PARSE_ONLY"}
for destination,body in ((AREA / "brain-role-cli-only.full-index.patch",patch),(AREA/"SOURCE_PACKAGE.json",(json.dumps(packet,indent=2)+"\n").encode())):
    if destination.exists():
        assert destination.read_bytes()==body,destination
    else:
        destination.write_bytes(body)
print(json.dumps(packet,indent=2))
