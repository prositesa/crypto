from pathlib import Path
import subprocess

ROOT=Path('C:/Users/NSDAA/.codex/worktrees/d4ff/CRYPTO')
OUT=Path(__file__).resolve().parent
BASE='8af284e31358597e91eb886271cb89da0bec6fd0'
for rel in ['scripts/linux_gate.py','scripts/linux_si9_root_control.py']:
    raw=subprocess.check_output(['git','show',BASE+':'+rel],cwd=ROOT)
    for group in ('before','candidate'):
        path=OUT/group/rel;path.parent.mkdir(parents=True,exist_ok=True);path.write_bytes(raw)
helper='tests/unit/service/paper_gate_native_controls.py'
target=OUT/'candidate'/helper;target.parent.mkdir(parents=True,exist_ok=True)
target.write_bytes((OUT.parent/'candidate'/helper).read_bytes())

host=OUT/'candidate/scripts/linux_gate.py';s=host.read_text(encoding='utf-8')
# Existing Root workflow registration; no new runner, target, timer or arbitrary operation.
s=s.replace('"sbox-installed-role", "sbox-installed-metadata"','"sbox-installed-role", "sbox-installed-metadata", "sbox-installed-gate-read"')
needle='''def _role_fresh_artifacts(  # noqa: C901, PLR0912 -- Closed original packet plus fixed metadata extension.
    source: Mapping[str, bytes], cache: Path, *, metadata: bool = False
) -> dict[str, bytes]:'''
assert s.count(needle)==1
s=s.replace(needle,needle.replace('metadata: bool = False','metadata: bool = False, packet: Path | None = None'),1)
s=s.replace('''    packet = (
        cache
        / "p6-full-closure/sbox-role-installed-cohort-20261106/packet-arm-namespace-current-v1"
    )
    if metadata:
        packet = (
            cache
            / "p6-full-closure/sbox-role-installed-cohort-20261106/packet-arm-metadata-current-v1"
        )''','''    if packet is None:
        packet = cache / (
            "p6-full-closure/sbox-role-installed-cohort-20261106/"
            + ("packet-arm-metadata-current-v1" if metadata else "packet-arm-namespace-current-v1")
        )''',1)
new_host='''def _role_gate_current_packet(source: Mapping[str, bytes], cache: Path) -> Path:
    """Actual current builder verification binds raw82 bytes to this exact source.

    The raw build's head stays82da in its immutable origin. Only after ORIGINAL
    distribution/source/ARM/metadata validation on the actual current snapshot is
    a NEW current-producer record published. The original admission guard below
    still requires exact current HEAD, complete archive, inventory and inputs.
    """
    raw = cache / "integration/p5-current-sbox-bootstrap-20261126/raw-build-82da06"
    origin_raw = _role_host_artifact(raw / "build-result.json", 2 * 1024 * 1024)
    origin = json.loads(origin_raw, object_pairs_hook=_role_record_pairs)
    if origin.get("head") != "82da06718ec5bebda3b52beab6e2b6b924910e08":
        raise InfraError("Gate raw producer origin changed")
    names = {"safebox.lock", "source.json", "trader_safebox_bootstrap-0-py3-none-any.whl", "core-builder-subsets.json", *_ROLE_ARM_WHEELS}
    if type(origin.get("artifacts")) is not dict or set(origin["artifacts"]) != names:
        raise InfraError("Gate raw producer artifact cohort changed")
    artifacts: dict[str, bytes] = {}
    for name in sorted(names):
        data = _role_host_artifact(raw / name, 32 * 1024 * 1024)
        row = origin["artifacts"][name]
        if len(data) != row["bytes"] or hashlib.sha256(data).hexdigest() != row["sha256"]:
            raise InfraError("Gate raw producer bytes changed")
        artifacts[name] = data
    # This invokes the captured public ORIGINAL builder on current source.
    _role_verify_distributions(source, {name: data for name, data in artifacts.items() if name != "core-builder-subsets.json"})
    if artifacts["safebox.lock"] != source["deps/locks/safebox.lock"] or artifacts["core-builder-subsets.json"] != _role_metadata_artifact(source):
        raise InfraError("Gate raw outputs differ from actual current builders")
    head = _role_git_bytes("rev-parse", "HEAD").decode("ascii").strip()
    archive = _role_git_bytes("archive", "--format=zip", head)
    with zipfile.ZipFile(io.BytesIO(archive)) as frozen:
        original = {member.filename: frozen.read(member) for member in frozen.infolist() if not member.is_dir()}
    if {name: data for name, data in original.items() if snapshot_refusal(name) is None} != source:
        raise InfraError("Gate current producer source is not the committed snapshot")
    inventory = {"head": head, "files": {name: hashlib.sha256(data).hexdigest() for name, data in original.items()}, "archive_sha256": hashlib.sha256(archive).hexdigest()}
    inputs = {name for name in source if name.startswith("src/trader_safebox/")} | {"scripts/deploy/build_sbox_bootstrap.py", "deploy/router/release_manifest.py", "deps/locks/safebox.lock", "scripts/deploy/build_image_context.py", *["src/trader/adapters/" + venue + "/trade_endpoints.py" for venue in ("binance", "bybit", "okx")]}
    record = {
        "format": "trader.sbox-role-artifacts.v2", "source_head": head,
        "source_zip_sha256": inventory["archive_sha256"],
        "source_inventory_sha256": hashlib.sha256(json.dumps(inventory, indent=2).encode("utf-8")).hexdigest(),
        "source_files": len(original), "inputs": {name: hashlib.sha256(source[name]).hexdigest() for name in sorted(inputs)},
        "target": {"python": "cp314", "platform": "manylinux_2_41_aarch64"},
        "files": {name: {"sha256": hashlib.sha256(data).hexdigest(), "size": len(data)} for name, data in sorted(artifacts.items())},
    }
    packet = cache / "integration/p5-current-sbox-bootstrap-20261126" / ("validated-current-" + head)
    if packet.exists():
        if _role_host_artifact(packet / "ARTIFACT_PACKET.json", 2 * 1024 * 1024) != _role_canonical(record):
            raise InfraError("Gate existing current producer record differs")
        return packet  # Original admission re-reads and verifies every byte.
    packet.mkdir(parents=True)
    for name, data in artifacts.items():
        (packet / name).write_bytes(data)
    (packet / "RAW-ORIGIN.json").write_bytes(origin_raw)
    (packet / "ARTIFACT_PACKET.json").write_bytes(_role_canonical(record))
    return packet


'''
at=s.index('def _role_pack_inputs(');s=s[:at]+new_host+s[at:]
s=s.replace('''    staging: Path, pack: Path, cache: Path, *, metadata: bool = False
) -> dict[str, Any]:''','''    staging: Path, pack: Path, cache: Path, *, metadata: bool = False, gate_read: bool = False
) -> dict[str, Any]:''',1)
s=s.replace('''    artifacts = (
        _role_fresh_artifacts(source, cache, metadata=True)
        if metadata
        else _role_fresh_artifacts(source, cache)
    )''','''    artifacts = (
        _role_fresh_artifacts(source, cache, metadata=True, packet=_role_gate_current_packet(source, cache))
        if gate_read else (
            _role_fresh_artifacts(source, cache, metadata=True)
            if metadata else _role_fresh_artifacts(source, cache)
        )
    )''',1)
s=s.replace('''        "format": "linux-gate.sbox-metadata-payload.v1"
        if metadata
        else "linux-gate.sbox-role-payload.v1",''','''        "format": "linux-gate.sbox-gate-read-payload.v1" if gate_read else (
            "linux-gate.sbox-metadata-payload.v1" if metadata else "linux-gate.sbox-role-payload.v1"
        ),''',1)
s=s.replace('+ (7 if metadata else 3)', '+ (7 if metadata or gate_read else 3)',1)
s=s.replace('''    inputs = (
        _role_prepare_courier(staging, pack, _root_role_cache(), metadata=True)''','''    inputs = (
        _role_prepare_courier(staging, pack, _root_role_cache(), gate_read=True)
        if job.root_control == "sbox-installed-gate-read" else
        _role_prepare_courier(staging, pack, _root_role_cache(), metadata=True)''',1)
s=s.replace('''    def run_installed_role(self, *, metadata: bool = False) -> dict[str, Any]: ...''','''    def run_installed_role(self, *, metadata: bool = False, gate_read: bool = False, app_python: Path | None = None) -> dict[str, Any]: ...''',1)
s=s.replace('''    def retire(self, scope: _RootRoleScope, *, metadata: bool = False) -> None:''','''    def retire(self, scope: _RootRoleScope, *, metadata: bool = False, gate_read: bool = False) -> None:''',1)
s=s.replace('''        if metadata:
            try:
                Path("/run/trader-sbox-channel").lstat()''','''        if gate_read:
            try:
                Path("/run/trader-sbox").lstat()
            except FileNotFoundError:
                pass
            else:
                raise InfraError("installed Gate prefix is not proven retired")
        if metadata or gate_read:
            try:
                Path("/run/trader-sbox-channel").lstat()''',1)
at=s.index('def router_role_inner_main(')
s=s[:at]+'''def _root_role_cached_app(key: str) -> Path:
    """Only reuse the original complete official App venv; never build/install."""
    if venv_key(ROOT) != key:
        raise InfraError("Gate App venv key differs from the actual source locks")
    home = Path(ROUTER_VENVS) / validate_venv_key(key)
    if _read_json_object(home / VENV_MARKER) != venv_marker(key, sys.version.split()[0]):
        raise InfraError("Gate requires the existing complete official cached App venv")
    python = home / "bin/python"
    if not python.is_file() or not os.access(python, os.X_OK):
        raise InfraError("Gate cached App interpreter is unavailable")
    return python


'''+s[at:]
s=s.replace('''        report = (
            module.run_installed_role(metadata=True)''','''        report = (
            module.run_installed_role(gate_read=True, app_python=_root_role_cached_app(_key))
            if job.root_control == "sbox-installed-gate-read" else
            module.run_installed_role(metadata=True)''',1)
s=s.replace('''        if job.root_control == "sbox-installed-metadata":
            fence.retire(scope, metadata=True)''','''        if job.root_control == "sbox-installed-gate-read":
            fence.retire(scope, gate_read=True)
        elif job.root_control == "sbox-installed-metadata":
            fence.retire(scope, metadata=True)''',1)
s=s.replace('''    result: Mapping[str, Any], inputs: Mapping[str, Any], *, metadata: bool = False
) -> list[str]:''','''    result: Mapping[str, Any], inputs: Mapping[str, Any], *, metadata: bool = False, gate_read: bool = False
) -> list[str]:''',1)
at=s.index('    if _role_canonical(report) != _role_canonical(expected):',s.index('def root_role_findings('))
s=s[:at]+'''    if gate_read:
        expected.update(format="linux-gate.root-control.sbox-installed-gate-read.v1", case="sbox-installed-gate-read", payload_files=8)
        for name in ("oracle_ast_sha256", "oracle_assertions", "oracle_wait_status"):
            expected.pop(name)
        expected["gate_read"] = {
            "server": {"mode": "serve", "uid": [1010]*3, "gid": [1010]*3},
            "ordinary": {"mode": "ordinary", "uid": [1000]*3, "policy_read": "REFUSED"},
            "core": {"mode": "core", "uid": [1001]*3, "outcome": "NOT_READY", "reason": "KEY_MISSING", "wrong_purpose": "REFUSED_BEFORE_FRAME_SEND"},
            "revoked": {"mode": "revoked", "uid": [1001]*3, "policy_read": "REFUSED"},
        }
        expected["removed_prefixes"] = ["/run/trader-sbox", "/run/trader-sbox-channel", *expected["removed_prefixes"]]
'''+s[at:]
s=s.replace('''result or {}, counts["role_inputs"], metadata=job.root_control == "sbox-installed-metadata"''','''result or {}, counts["role_inputs"], metadata=job.root_control == "sbox-installed-metadata", gate_read=job.root_control == "sbox-installed-gate-read"''',1)
host.write_text(s,encoding='utf-8',newline='\n')

control=OUT/'candidate/scripts/linux_si9_root_control.py';s=control.read_text(encoding='utf-8')
s=s.replace('METADATA_CASE = "sbox-installed-metadata"','''METADATA_CASE = "sbox-installed-metadata"
GATE_READ_CASE = "sbox-installed-gate-read"
GATE_READ_FORMAT = "linux-gate.root-control.sbox-installed-gate-read.v1"
GATE_READ_PAYLOAD_FORMAT = "linux-gate.sbox-gate-read-payload.v1"
GATE_READ_PREFIX = "/run/trader-sbox"
GATE_READ_HELPER = "tests/unit/service/paper_gate_native_controls.py"''',1)
s=s.replace('def role_payload_document(raw: bytes, *, metadata: bool = False)', 'def role_payload_document(raw: bytes, *, metadata: bool = False, gate_read: bool = False)',1)
s=s.replace('''    require(body["format"] == (METADATA_PAYLOAD_FORMAT if metadata else ROLE_PAYLOAD_FORMAT))''','''    require(not (metadata and gate_read))
    require(body["format"] == (GATE_READ_PAYLOAD_FORMAT if gate_read else (METADATA_PAYLOAD_FORMAT if metadata else ROLE_PAYLOAD_FORMAT)))''',1)
s=s.replace('''    require(set(sources) >= ROLE_REQUIRED_SOURCE)''','''    require(set(sources) >= ROLE_REQUIRED_SOURCE)
    if gate_read:
        require({GATE_READ_HELPER, "tests/unit/config/support.py", "tests/__init__.py", "tests/unit/__init__.py", "tests/unit/service/__init__.py", "tests/unit/config/__init__.py"} <= set(sources))''',1)
s=s.replace('(ROLE_PAYLOAD_NAMES | {METADATA_ARTIFACT} if metadata else ROLE_PAYLOAD_NAMES)', '(ROLE_PAYLOAD_NAMES | {METADATA_ARTIFACT} if metadata or gate_read else ROLE_PAYLOAD_NAMES)',1)
s=s.replace('''    def __init__(self, *, metadata: bool = False) -> None:
        self.metadata = metadata
        self.names = (*ROLE_PREFIXES, METADATA_PREFIX) if metadata else ROLE_PREFIXES''','''    def __init__(self, *, metadata: bool = False, gate_read: bool = False) -> None:
        self.metadata = metadata
        self.names = ((*ROLE_PREFIXES, METADATA_PREFIX, GATE_READ_PREFIX) if gate_read else ((*ROLE_PREFIXES, METADATA_PREFIX) if metadata else ROLE_PREFIXES))''',1)
s=s.replace('''            elif raw == "/run/sbox-local":''','''            elif raw == GATE_READ_PREFIX:
                os.fchown(prefix.fd, ROLE_UID, ROLE_UID)
                os.fchmod(prefix.fd, 0o755)
            elif raw == "/run/sbox-local":''',1)
at=s.index('def _role_readonly(')
s=s[:at]+'''def _role_gate_cohort(source: dict[str, bytes], prefixes: _RolePrefixes, timer: int) -> None:
    """Readable Root-owned current source, no pip, venv creation or alternate package."""
    root = prefixes.prefixes["/opt/sbox-bootstrap"]
    selected = {
        "core-source/" + name: data for name, data in source.items()
        if name.startswith("src/") or name in {
            GATE_READ_HELPER, "tests/unit/config/support.py", "tests/__init__.py", "tests/unit/__init__.py", "tests/unit/service/__init__.py", "tests/unit/config/__init__.py"
        }
    }
    selected.update({"package/" + name.removeprefix("src/"): data for name, data in source.items() if name.startswith("src/trader_safebox/")})
    for relative, data in sorted(selected.items()):
        _role_active(timer)
        parts = PurePosixPath(relative).parts
        fd = os.dup(root.fd)
        try:
            for component in parts[:-1]:
                try:
                    os.mkdir(component, 0o755, dir_fd=fd)
                except FileExistsError:
                    pass
                following = os.open(component, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW | os.O_CLOEXEC, dir_fd=fd)
                os.close(fd)
                fd = following
            _role_write(fd, parts[-1], data, 0o444, timer)
        finally:
            os.close(fd)
    os.fchmod(root.fd, 0o555)
    info = os.fstat(root.fd)
    root.root_attributes = (info.st_mode, info.st_uid, info.st_gid)
    root.check_root()


def _gate_read_oracle(work: Path, timer: int, prefix: _OwnedPrefix, app_python: Path) -> dict[str, Any]:
    """Actual original IMAGE/ServiceSpec plus the fixed stdlib native component."""
    _role_active(timer)
    image_path = Path("/usr/local/lib/trader-vps/supervisor_image.py")
    image_raw = _role_source_data(image_path)
    require(image_raw == (work / "deploy/router/supervisor_image.py").read_bytes())
    image_name = "_governed_installed_gate_read_image"
    helper_name = "_governed_native_gate_read_control"
    spec = importlib.util.spec_from_file_location(image_name, image_path)
    require(spec is not None)
    image = importlib.util.module_from_spec(spec)
    sys.modules[image_name] = image
    try:
        exec(compile(image_raw, str(image_path), "exec"), image.__dict__)  # noqa: S102 -- Actual owned installed IMAGE, same original loader contract.
        helper_path = Path("/opt/sbox-bootstrap/core-source") / GATE_READ_HELPER
        helper_raw = _role_source_data(helper_path)
        helper_spec = importlib.util.spec_from_file_location(helper_name, helper_path)
        require(helper_spec is not None)
        helper = importlib.util.module_from_spec(helper_spec)
        sys.modules[helper_name] = helper
        exec(compile(helper_raw, str(helper_path), "exec"), helper.__dict__)  # noqa: S102 -- Captured protected stdlib shell; App imports only after UID drop.
        result = helper.run_native_gate_controls(image, app_python, timer)
        _role_active(timer)
        prefix.seal(lambda: _role_active(timer))
        _metadata_retirement(prefix, timer)
        require(type(result) is dict)
        return cast("dict[str, Any]", result)
    finally:
        sys.modules.pop(helper_name, None)
        sys.modules.pop(image_name, None)


'''+s[at:]
s=s.replace('''def run_installed_role(*, metadata: bool = False) -> dict[str, Any]:''','''def run_installed_role(*, metadata: bool = False, gate_read: bool = False, app_python: Path | None = None) -> dict[str, Any]:''',1)
s=s.replace('''    directory = payload = -1
    prefixes:''','''    require(not (metadata and gate_read))
    if gate_read:
        require(type(app_python) is Path and app_python.is_absolute())
    gate_facts: dict[str, Any] = {}
    directory = payload = -1
    prefixes:''',1)
s=s.replace('''            _role_file_bytes(directory, "role-payload.json", ROLE_MANIFEST_LIMIT), metadata=metadata
        )''','''            _role_file_bytes(directory, "role-payload.json", ROLE_MANIFEST_LIMIT), metadata=metadata, gate_read=gate_read
        )''',1)
s=s.replace('''        payload_names = ROLE_PAYLOAD_NAMES | {METADATA_ARTIFACT} if metadata else ROLE_PAYLOAD_NAMES''','''        payload_names = ROLE_PAYLOAD_NAMES | {METADATA_ARTIFACT} if metadata or gate_read else ROLE_PAYLOAD_NAMES''',1)
s=s.replace('''        prefixes = _RolePrefixes(metadata=metadata)''','''        prefixes = _RolePrefixes(metadata=metadata, gate_read=gate_read)''',1)
s=s.replace('''        if metadata:
            _role_write(
                prefixes.prefixes["/opt/sbox-bootstrap"].fd,''','''        if metadata or gate_read:
            _role_write(
                prefixes.prefixes["/opt/sbox-bootstrap"].fd,''',1)
s=s.replace('''        _role_install(base, prefixes, timer)
        prefixes.check_parents()
        if metadata:''','''        if gate_read:
            _role_gate_cohort(source, prefixes, timer)
        else:
            _role_install(base, prefixes, timer)
        prefixes.check_parents()
        if gate_read:
            gate_facts = _gate_read_oracle(work, timer, prefixes.prefixes[METADATA_PREFIX], cast("Path", app_python))
        elif metadata:''',1)
start=s.index('    return {\n        "format": METADATA_FORMAT',s.index('def run_installed_role('))
end=s.index('\n\n\ndef _child(',start)
block=s[start:end].replace('    return {','    result = {',1)
block+='''
    if gate_read:
        result.update(format=GATE_READ_FORMAT, case=GATE_READ_CASE, gate_read=gate_facts)
        for name in ("oracle_ast_sha256", "oracle_assertions", "oracle_wait_status"):
            result.pop(name)
    return result'''
s=s[:start]+block+s[end:]
control.write_text(s,encoding='utf-8',newline='\n')
print('Authored current-producer + existing Role Gate caller proposal; tracked tree untouched')
