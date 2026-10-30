"""Future genuine NEW Root scope only; metadata repair, no native action on import.

Original Source5/V3 and Source6b10 Root2 controls must not be replayed for this
inspector. Original flags/logs/false qualification remain immutable.
"""
from pathlib import Path
import hashlib,json,re,subprocess,time
IMAGE='sha256:b04f04597a1f5fc35beac8ef4b61a2d8080135fdaf3740d476cf50b22d3c70ba'

def normalize_inspected_mount_metadata(row):
    if type(row) is not dict:raise RuntimeError('OWNED_INSPECT_METADATA_REFUSED')
    if not {'mounts','tmpfs','configured_volumes','readonly_rootfs'}<=set(row):
        raise RuntimeError('OWNED_INSPECT_METADATA_REFUSED')
    normalized=dict(row)
    nulls=[]
    for name in ('tmpfs','configured_volumes'):
        if normalized[name] is None:
            normalized[name]={}
            nulls.append(name)
        if type(normalized[name]) is not dict or len(normalized[name])>64:
            raise RuntimeError('OWNED_INSPECT_METADATA_REFUSED')
        for destination,value in normalized[name].items():
            if type(destination) is not str or not destination.startswith('/')or len(destination)>1024:
                raise RuntimeError('OWNED_INSPECT_METADATA_REFUSED')
            if name=='tmpfs':
                if type(value) is not str or len(value)>1024:raise RuntimeError('OWNED_INSPECT_METADATA_REFUSED')
            elif value!={}:raise RuntimeError('OWNED_INSPECT_METADATA_REFUSED')
    mounts=normalized['mounts']
    if type(mounts) is not list or len(mounts)>64 or type(normalized['readonly_rootfs']) is not bool:
        raise RuntimeError('OWNED_INSPECT_METADATA_REFUSED')
    for mount in mounts:
        if type(mount) is not dict or set(mount)!={'destination','type','rw'}:
            raise RuntimeError('OWNED_INSPECT_METADATA_REFUSED')
        if (type(mount['destination']) is not str or not mount['destination'].startswith('/')
            or len(mount['destination'])>1024 or mount['type']not in {'bind','volume','tmpfs'}
            or type(mount['rw']) is not bool):raise RuntimeError('OWNED_INSPECT_METADATA_REFUSED')
    normalized['optional_nulls_normalized']=nulls
    return normalized

def run_owned_slot(spec, log: Path, timeout_s: int, gate, label: str, *, expected_step: str = "native-root2-version-control"):
    """Same six semaphore names; create/start/cleanup ONLY our returned full ID."""
    assert gate.SLOT_COUNT == 6 and gate.SLOT_PREFIX == "trader-linux-slot-"
    assert gate.SLOT_WAIT_S == 7200 and gate.SLOT_POLL_S == 10
    expected_owner = label
    assert type(expected_step) is str and re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,79}",expected_step)
    assert dict(spec.labels).get(gate.LABEL_KEY+".step")==expected_step
    inspect_format = ('{"id":{{json .Id}},"name":{{json .Name}},"image":{{json .Image}},'
                      '"state":{{json .State.Status}},"running":{{json .State.Running}},'
                      '"exit_code":{{json .State.ExitCode}},"oom":{{json .State.OOMKilled}},'
                      '"user":{{json .Config.User}},"owner":{{json (index .Config.Labels "trader.root-audit.owner")}},'
                      '"label":{{json (index .Config.Labels "trader.linux-gate.label")}},'
                      '"step":{{json (index .Config.Labels "trader.linux-gate.step")}},'
                      '"network":{{json .HostConfig.NetworkMode}},"memory":{{json .HostConfig.Memory}},'
                      '"privileged":{{json .HostConfig.Privileged}},"cap_add":{{json .HostConfig.CapAdd}},'
                      '"security_opt":{{json .HostConfig.SecurityOpt}},"auto_remove":{{json .HostConfig.AutoRemove}},'
                      '"mounts":[{{range $i,$m := .Mounts}}{{if $i}},{{end}}{"destination":{{json $m.Destination}},"type":{{json $m.Type}},"rw":{{json $m.RW}}}{{end}}],'
                      '"tmpfs":{{json (index .HostConfig "Tmpfs")}},"configured_volumes":{{json (index .Config "Volumes")}},'
                      '"readonly_rootfs":{{json .HostConfig.ReadonlyRootfs}}}')
    ownership = {"owner":expected_owner,"owned_id":None,"slot":None,"created":False,
                 "started_immediately":False,"removed":False,"cleanup_completed":False,
                 "foreign_touches":0,"same_official_slots":6,"native_timeout_s":timeout_s,
                 "slot_wait_bound_s":gate.SLOT_WAIT_S,"auto_remove":False}
    report = log.parent / "owned-container.json"
    started = time.monotonic()
    deadline = started + gate.SLOT_WAIT_S
    owned_id = None
    slot = None
    process = None
    exit_code = None
    timed_out = False
    stdout_handle = None

    def docker(argv, timeout=30):
        return subprocess.run(argv,capture_output=True,text=True,encoding="utf-8",
                              errors="replace",check=False,timeout=timeout)

    def inspect_owned():
        assert owned_id is not None and re.fullmatch(r"[0-9a-f]{64}",owned_id)
        done = docker(["docker","inspect","--format",inspect_format,owned_id])
        if done.returncode != 0:
            # Closed diagnostics only; do not persist arbitrary Docker stderr.
            ownership['inspect_failure']={'exit':done.returncode,
                'stderr_utf8_bytes':len(done.stderr.encode('utf-8')),
                'stderr_utf8_sha256':hashlib.sha256(done.stderr.encode('utf-8')).hexdigest()}
            raise RuntimeError("OWNED_CONTAINER_INSPECT_UNAVAILABLE")
        if len(done.stdout.encode('utf-8'))>65536:
            raise RuntimeError("OWNED_CONTAINER_INSPECT_METADATA_LIMIT")
        row = json.loads(done.stdout)
        row = normalize_inspected_mount_metadata(row)
        assert row["id"] == owned_id and row["name"] == "/" + slot
        assert row["owner"] == expected_owner and row["label"] == label
        assert row["step"] == expected_step
        assert row["image"] == IMAGE and row["user"] == "0:0"
        assert row["network"] == "none" and row["memory"] == 4*1024**3
        assert row["privileged"] is False and row["auto_remove"] is False
        assert row["cap_add"] in (None,[]) and row["security_opt"] in (None,[])
        return row

    try:
        # Docker create is the atomic semaphore; busy foreign names are never
        # inspected, stopped, removed, or passed to a stale-lock sweeper here.
        stdout_handle = log.open("wb")
        while owned_id is None:
            for index in range(6):
                if time.monotonic() >= deadline:
                    raise RuntimeError("ROOT_AUDIT_ALL_SLOTS_BUSY_WINDOW_EXHAUSTED")
                candidate = "trader-linux-slot-" + str(index)
                argv = gate.create_args(spec,candidate)
                assert argv.count("--rm") == 1
                argv.remove("--rm")  # retain for immediate exited-ID inspect+rm
                created = docker(argv)
                if created.returncode == 0:
                    value = created.stdout.strip()
                    if re.fullmatch(r"[0-9a-f]{64}",value) is None:
                        raise RuntimeError("ROOT_AUDIT_CREATE_ID_UNAVAILABLE")
                    owned_id,slot = value,candidate
                    # Start immediately, before receipt writes or other probes.
                    process = subprocess.Popen(["docker","start","--attach",owned_id],
                                               stdout=stdout_handle,stderr=subprocess.STDOUT)
                    ownership.update(owned_id=owned_id,slot=slot,created=True,
                                     started_immediately=True,create_argv=argv)
                    report.write_text(json.dumps(ownership,indent=2)+"\n",encoding="utf-8",newline="\n")
                    break
                if "already in use" not in created.stderr:
                    raise RuntimeError("ROOT_AUDIT_CREATE_REFUSED")
            if owned_id is None:
                elapsed = int((time.monotonic()-started)*1000)
                (log.parent/"slot-progress.json").write_text(json.dumps({"status":"WAITING_SAME_SIX_OFFICIAL_SLOTS","elapsed_ms":elapsed,"wait_bound_s":7200,"foreign_touches":0})+"\n",encoding="utf-8",newline="\n")
                time.sleep(min(10,max(0,deadline-time.monotonic())))
        try:
            exit_code = process.wait(timeout=timeout_s)
        except subprocess.TimeoutExpired:
            timed_out = True
            row = inspect_owned()
            ownership["timeout_observation"] = row
            if row["running"]:
                docker(["docker","kill",owned_id])
            try:exit_code = process.wait(timeout=30)
            except subprocess.TimeoutExpired:
                process.terminate()
                try:process.wait(timeout=5)
                except subprocess.TimeoutExpired:
                    process.kill();process.wait(timeout=5)
                raise RuntimeError("OWNED_ATTACH_DID_NOT_FINISH") from None
    finally:
        # Capture/inspect/remove our full ID immediately, BEFORE caller's slow
        # all-source/ZIP hashes. A foreign stale sweeper race is not success.
        if owned_id is not None:
            try:
                observed = inspect_owned()
                ownership["immediate_inspect"] = observed
                if observed["running"]:
                    docker(["docker","kill",owned_id])
                    if process is not None:
                        try:process.wait(timeout=30)
                        except subprocess.TimeoutExpired:
                            process.terminate()
                            try:process.wait(timeout=5)
                            except subprocess.TimeoutExpired:
                                process.kill();process.wait(timeout=5)
                    observed = inspect_owned()
                    ownership["after_owned_kill_inspect"] = observed
                assert observed["state"] in {"created","exited","dead"} and not observed["running"]
                removed = docker(["docker","rm","--volumes",owned_id])
                ownership["remove_exit"] = removed.returncode
                assert removed.returncode == 0
                absent = docker(["docker","inspect",owned_id])
                ownership["removed"] = (
                    absent.returncode == 1
                    and absent.stdout.strip() == "[]"
                    and absent.stderr.strip().endswith(owned_id)
                    and absent.stderr.strip().casefold()
                    == ("error: no such object: " + owned_id).casefold()
                )
                ownership["cleanup_completed"] = ownership["removed"]
            except BaseException as cleanup_error:
                ownership["cleanup_error_type"] = type(cleanup_error).__name__
                ownership["cleanup_completed"] = False
        if stdout_handle is not None:
            stdout_handle.close()
        ownership["attach_exit"] = exit_code
        ownership["timed_out"] = timed_out
        ownership["slot_wait_elapsed_ms"] = int((time.monotonic()-started)*1000)
        report.write_text(json.dumps(ownership,indent=2)+"\n",encoding="utf-8",newline="\n")
    if not ownership["cleanup_completed"]:
        raise RuntimeError("OWNED_ROOT_AUDIT_CLEANUP_UNCONFIRMED")
    text = log.read_text(encoding="utf-8",errors="replace")
    try:result = gate.find_result(text)
    except ValueError:result = None
    return gate.ContainerOutcome(slot,exit_code,log,result,timed_out),ownership

