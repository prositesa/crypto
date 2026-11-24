"""CACHE-only contextual fixture constructor; original CLI/Root entry points stay held."""
import ast
import hashlib
from pathlib import Path

ROOT = Path("C:/Users/NSDAA/CRYPTO")
HERE = ROOT / ".cache/p7-claude-provider/continuation-20261124/b6-special-scenarios-r4"
R3 = HERE.parent / "b6-call-scenarios-r3"
name = "tests/unit/deploy/test_brain_spawn_helper.py"
s = (R3 / "source" / name).read_text(encoding="utf-8")

def once(a, b):
    global s
    assert s.count(a) == 1, a
    s = s.replace(a,b)

def replace_function(label, body):
    global s
    node=next(n for n in ast.parse(s).body if isinstance(n,(ast.FunctionDef,ast.AsyncFunctionDef)) and n.name==label)
    lines=s.splitlines(keepends=True)
    lines[node.lineno-1:node.end_lineno]=[body.rstrip()+"\n"]
    s="".join(lines)

once('    from trader_domain.brain_wire import BrainCallRequest, BrainCallResult', '    from trader_domain.brain_wire import BrainCallRequest, BrainCallResult, BrainInvocationV1')
once('from trader_harness.supervisor.invocation import _WorkPort', 'from trader_harness.supervisor.invocation import _WorkPort, context_of')
once('from tests.unit.brain.test_wire import call_request\n', '''from tests.unit.brain.test_wire import call_request
from tests.unit.deploy.brain_special_process import (
    CORE_CANCEL_ENDPOINT, CORE_CANCEL_NOTICE, PROCESS_SPECIAL_SCENARIOS,
    S18_REQUEST_BUDGET_MS, assert_process_result, cancel_hello,
    cancel_invocation, cancel_runner_session, core_cancel_peer, memory_preflight, process_fixture,
)
from tests.unit.deploy.brain_special_status import (
    STATUS_SCENARIOS, NoLegacyStatusCall, NoStatusAttestation, StatusCase,
    make_status_case, run_model_refusal, special_fixture, status_backend,
    status_current, status_helper_budget, status_remaining_budget, status_runner,
)
''')
once('    expected: Fixture\n', '''    expected: Fixture
    invocation: BrainInvocationV1 | None = None


@dataclass(frozen=True, slots=True)
class AdmissionCase:
    request: BrainCallRequest
    profiles: ProfileTable
    home: Path
    expected: Fixture


def _b6_stage_profile(
    scenario: str, profiles: ProfileTable, observation: Path
) -> tuple[ProfileTable, Path]:
    base = profiles.listed_peer(1131)
    tree = Path("/data/bin/claude_cli") / base.version
    binary_dir = tree / "bin"
    assert binary_dir.is_dir()
    if scenario == "S22":
        launcher = binary_dir / "fake-claude_cli-s22-exec-failure"
        with launcher.open("xb") as stream:
            stream.write(b"B6 synthetic invalid executable image\\n")
    else:
        launcher = write_fake(
            binary_dir, ProviderId.CLAUDE_CLI, scenario, observe=observation,
            ready_path=CORE_CANCEL_NOTICE if scenario == "S19" else None,
        )
        launcher.with_name(launcher.name + ".json").chmod(0o444)
    launcher.chmod(0o555)
    pin = image_policy.tree_sha256(tree)
    profile = replace(base, binary=str(launcher), tree_sha256=pin)
    table = replace(profiles, profiles=tuple(profile if row.provider == base.provider else row for row in profiles.profiles))
    table.__post_init__()
    return table, tree
''')
once('    assert scenario in REGULAR_CALL_SCENARIOS\n    expected = regular_fixture(scenario)', '    assert scenario in (*REGULAR_CALL_SCENARIOS, *PROCESS_SPECIAL_SCENARIOS)\n    expected = regular_fixture(scenario) if scenario in REGULAR_CALL_SCENARIOS else process_fixture(scenario)')
a=s.index('    base = profiles.listed_peer(1131)', s.index('def prepare_case('))
b=s.index('    assert profile.outer_timeout_ms is not None', a)
s=s[:a]+'''    table, tree = _b6_stage_profile(scenario, profiles, observation)
    profile = table.for_peer(1131)
'''+s[b:]
once('''    call = bind_call(
        decode_call(encode_call_payload(context, request)), peer_uid=1131, profiles=table
    )''', '''    invocation = cancel_invocation(request, SystemClock()) if scenario == "S19" else None
    if invocation is not None:
        context = context_of(invocation)
    call = bind_call(
        decode_call(encode_call_payload(context, request)), peer_uid=1131, profiles=table
    )''')
once('scenario, request, context, call, table, binding, rendered, observation, tree, expected\n', 'scenario, request, context, call, table, binding, rendered, observation, tree, expected, invocation\n')
once('''    assert_regular_result(case.expected, result, clock_reads)''', '''    if case.scenario in REGULAR_CALL_SCENARIOS:
        assert_regular_result(case.expected, result, clock_reads)
    else:
        assert_process_result(case.expected, result, clock_reads)''')
once('''    case: CorpusCase, listener: socket.socket, *, ready: asyncio.Event, finished: asyncio.Event''', '''    case: CorpusCase | StatusCase, listener: socket.socket, *, ready: asyncio.Event, finished: asyncio.Event''')
once('''    execution = HelperExecution(
        case.profiles,
        helper,
        clock,
        charter=FixtureCharter(case),
        accounts=FixtureAccounts(case),
    )
    server = AttestServer(
        case.profiles,
        slots,
        execution=execution,
        attestation=NoAttestation(),
        frame_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS,
    )''', '''    if isinstance(case, StatusCase):
        server = AttestServer(
            case.profiles, slots, execution=NoLegacyStatusCall(),
            attestation=NoStatusAttestation(),
            frame_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS,
            status=status_backend(case, slots, helper, clock),
        )
    else:
        execution = HelperExecution(
            case.profiles, helper, clock,
            charter=FixtureCharter(case), accounts=FixtureAccounts(case),
        )
        server = AttestServer(
            case.profiles, slots, execution=execution, attestation=NoAttestation(),
            frame_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS,
        )''')
once(') -> helper.Exit:\n    """One connection on the original role-owned helper listener; no new Root entry."""', ') -> helper.Exit | helper.SpawnFailedError:\n    """One connection on the original role-owned helper listener; no new Root entry."""')
once('''    result = helper.serve_connection(
        connection,
        policy=CorpusPolicy(case, fixture.clock),
        clock=fixture.clock,
        run_root=fixture.runs,
        request_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS,
    )''', '''    try:
        result = helper.serve_connection(
            connection, policy=CorpusPolicy(case, fixture.clock), clock=fixture.clock,
            run_root=fixture.runs, request_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS,
        )
    except helper.SpawnFailedError as error:
        assert case.scenario == "S22"
        assert error.child.wait_status is not None
        assert os.waitstatus_to_exitcode(error.child.wait_status) != 0
        assert not any(fixture.runs.iterdir())
        assert not case.observation.exists()
        return error''')
once('''    assert result.reason in ({"EXITED", "CANCELLED"} if case.scenario == "S09" else {"EXITED"})
    if case.scenario != "S09":''', '''    reasons = {
        "S18": {"TIMEOUT"}, "S19": {"CANCELLED"}, "S20": {"RSS_LIMIT"}, "S21": {"CANCELLED"},
    }.get(case.scenario, {"EXITED", "CANCELLED"} if case.scenario == "S09" else {"EXITED"})
    assert result.reason in reasons
    if case.scenario == "S20":
        assert result.peak_rss_bytes > helper.RSS_CAP_BYTES
    if case.scenario in REGULAR_CALL_SCENARIOS and case.scenario != "S09":''')

# The root STATUS policy is explicitly synthetic DATA, matching the existing
# original fixture seam, with original tree/HOME/frozen command/time checks.
anchor='async def _b6_read_one(descriptor: int) -> bytes:'
once(anchor, '''@dataclass(frozen=True, slots=True)
class CorpusStatusPolicy:
    case: StatusCase
    clock: SystemClock
    tree: Path
    protocol_version: int = 1

    def resolve(self, data: bytes) -> helper.Launch:
        profile = self.case.profiles.for_peer(1131)
        timeout = status_helper_budget(self.case, data, self.clock)
        return helper.Launch(
            profile.provider, profile.cli_uid, Path(profile.binary), self.case.home,
            profile.tree_sha256, timeout, kind="STATUS", protocol_version=1,
        )

    def verify_tree(self, launch: helper.Launch) -> None:
        assert image_policy.tree_sha256(self.tree) == launch.tree_sha256

    def render(self, launch: helper.Launch, paths: helper.RunPaths) -> helper.Invocation:
        profile = self.case.profiles.for_peer(1131)
        command = profile.frozen_command("STATUS")
        return helper.Invocation(
            command.argv,
            profile.environment({"home": str(launch.home), "tmp": str(paths.temporary), "api_timeout_ms": str(launch.timeout_ms)}),
            b"", b"", b"",
        )

    def status_timeout(self, launch: helper.Launch) -> int:
        assert launch.timeout_ms is not None
        return status_remaining_budget(self.case, self.clock, launch.timeout_ms)

    def status_fence(self, _launch: helper.Launch) -> None:
        status_current(self.case, self.clock)


def _b6_status_connection(
    case: StatusCase, connection: socket.socket, fixture: _Fixture, tree: Path, observe: Path
) -> helper.Exit:
    result = helper.serve_connection(
        connection, policy=CorpusStatusPolicy(case, fixture.clock, tree), clock=fixture.clock,
        run_root=fixture.runs, request_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS,
    )
    assert isinstance(result, helper.Exit)
    assert result.reason == "EXITED"
    assert result.cleanup == "COMPLETE"
    assert result.protocol_version == 1
    assert os.waitstatus_to_exitcode(result.wait_status) == case.expected.exit_code
    assert not any(fixture.runs.iterdir())
    seen = read_observation(observe)
    assert seen["fds"] == [0, 1, 2]
    assert seen["cwd_empty"] is True
    assert seen["argv"] == list(case.profiles.for_peer(1131).frozen_command("STATUS").argv)
    assert seen["stdin_sha256"] == hashlib.sha256(b"").hexdigest()
    assert seen["pid"] == seen["pgid"] == seen["sid"]
    return result


''' + anchor)

once('''    case: CorpusCase,
    listener: socket.socket,
    report: int,''', '''    case: CorpusCase | StatusCase | AdmissionCase,
    listener: socket.socket,
    report: int,''')
once('''    assert role in {"attestd", "runner"}''', '''    assert role in {"attestd", "runner", "core-cancel"}''')
once('''    if role == "attestd":
        retained.update((listener.fileno(), finish))''', '''    if role in {"attestd", "core-cancel"}:
        retained.add(listener.fileno())
    if role == "attestd":
        retained.add(finish)''')
once('''    async def serve() -> None:
        ready, finished''', '''    async def serve() -> None:
        assert not isinstance(case, AdmissionCase)
        ready, finished''')
once('''        else:
            clock_reads: dict[str, int] = {}
            value = asyncio.run(runner_worker(case, clock_reads=clock_reads))
            result = regular_result_summary(value, clock_reads)''', '''        elif role == "core-cancel":
            assert isinstance(case, CorpusCase)
            assert case.invocation is not None
            result = asyncio.run(core_cancel_peer(case.invocation, cancel_hello(case.call.profile), listener, report))
        else:
            clock_reads: dict[str, int] = {}
            if isinstance(case, AdmissionCase):
                execution_observation: dict[str, bool] = {}
                value = asyncio.run(run_model_refusal(
                    case.request, case.profiles.for_peer(1131), case.home,
                    expected=case.expected, clock_reads=clock_reads,
                    execution_observation=execution_observation,
                ))
                result = {"result": regular_result_summary(value, clock_reads), "execution_observation": execution_observation}
            elif isinstance(case, StatusCase):
                status = asyncio.run(status_runner(case, clock_reads=clock_reads))
                result = {"result_type": "AccountStatusReportV1", "report": status.model_dump(mode="json"), "clock": clock_reads}
            elif case.scenario == "S19":
                assert case.invocation is not None
                result = asyncio.run(cancel_runner_session(case.invocation, cancel_hello(case.call.profile), case.call.profile, Path(case.binding.home)))
            else:
                value = asyncio.run(runner_worker(case, clock_reads=clock_reads))
                result = regular_result_summary(value, clock_reads)''')
once('role: str, case: CorpusCase, listener: socket.socket, finish: int', 'role: str, case: CorpusCase | StatusCase | AdmissionCase, listener: socket.socket, finish: int')

replace_function('native_composed_case', '''def native_composed_case(fixture: _Fixture, scenario: str) -> dict[str, object]:  # noqa: C901, PLR0912, PLR0915 -- One original Root-owned fixed cell lifetime.
    """The original fixture owns each finite cell and every actual worker/receipt."""
    custody = sys.modules["_governed_installed_role_control"]
    assert scenario in (*REGULAR_CALL_SCENARIOS, *PROCESS_SPECIAL_SCENARIOS, *STATUS_SCENARIOS, "S16")
    budget = S18_REQUEST_BUDGET_MS if scenario == "S18" else FUNCTIONAL_JOURNAL_WAIT_MS
    request = call_request(deadline_utc_ns=fixture.clock.now_utc_ns() + budget * 1_000_000)
    home = Path("/home/ai/claude/accounts") / request.account_id / "home"
    observe = home / (scenario + ".json")
    tree = Path("/data/bin/claude_cli/2.1.292")
    (tree / "bin").mkdir(parents=True, exist_ok=True)
    for directory in (tree.parent, tree, tree / "bin"):
        directory.chmod(0o755)
    home.mkdir(parents=True, mode=0o700, exist_ok=True)
    for directory in (home.parents[2], home.parents[1], home.parent):
        directory.chmod(0o711)
    home.chmod(0o700)
    os.chown(home, 1101, 1101)
    table = load_profiles((Path(__file__).parents[3] / "src/trader_safebox/attestd/data/deciders.toml").read_bytes())
    case: CorpusCase | StatusCase | AdmissionCase
    if scenario in STATUS_SCENARIOS or scenario == "S16":
        expected = special_fixture(scenario)
        table, tree = _b6_stage_profile("S01" if scenario == "S16" else scenario, table, observe)
        if scenario == "S16":
            assert expected.model is not None
            request = call_request(model_id=expected.model, deadline_utc_ns=request.deadline_utc_ns)
            case = AdmissionCase(request, table, home, expected)
        else:
            case = make_status_case(
                expected, table, home, clock=fixture.clock,
                boot_id=Path("/proc/sys/kernel/random/boot_id").read_text(encoding="ascii").strip(),
                time_namespace=os.readlink("/proc/self/ns/time"),
            )
    else:
        if scenario == "S19":
            CORE_CANCEL_NOTICE.parent.mkdir(mode=0o733)
            CORE_CANCEL_NOTICE.parent.chmod(0o733)
        case = prepare_case(scenario, request, table, home, observe, charter=b"Synthetic B6 non-attested fixture charter")
    resources = memory_preflight(fixture.clock) if scenario == "S20" else None
    finish_read = finish_write = -1
    children: list[tuple[int, int, int, int, dict[str, object]]] = []
    helper_listener: socket.socket | None = None
    attest_listener: socket.socket | None = None
    core_listener: socket.socket | None = None
    sockets: list[tuple[Path, os.stat_result]] = []
    try:
        finish_read, finish_write = os.pipe2(os.O_CLOEXEC)
        helper_listener = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        attest_listener = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        helper_listener.bind(str(HELPER_SOCKET))
        os.chown(HELPER_SOCKET, 0, 1120)
        HELPER_SOCKET.chmod(0o660)
        helper_listener.listen(1)
        sockets.append((HELPER_SOCKET, HELPER_SOCKET.lstat()))
        attest_listener.bind(str(LISTEN_PATH))
        os.chown(LISTEN_PATH, 0, 1110)
        LISTEN_PATH.chmod(0o660)
        attest_listener.listen(16)
        sockets.append((LISTEN_PATH, LISTEN_PATH.lstat()))
        if isinstance(case, AdmissionCase):
            runner = _b6_start_worker("runner", case, attest_listener, -1)
            children.append(runner)
            assert custody._wait(runner[0], 3) == 0
            runner[4]["wait_status"] = 0
            assert not select.select([helper_listener, attest_listener], [], [], 0)[0]
            assert not observe.exists()
            assert not any(fixture.runs.iterdir())
            data = json.loads(os.read(runner[2], 4096))
            return {"scenario": scenario, "runner": data["result"], "execution_observation": {**data["execution_observation"], "helper_listener_received": False, "attest_listener_received": False, "cli_observation_present": False}, "workers": [runner[4]]}
        attester = _b6_start_worker("attestd", case, attest_listener, finish_read)
        children.append(attester)
        closing, finish_read = finish_read, -1
        os.close(closing)
        ready = select.select([attester[2], attester[1], 3], [], [], None)[0]
        custody._role_active(3)
        assert attester[2] in ready
        assert os.read(attester[2], 1) == b"L"
        core = None
        if scenario == "S19":
            core_listener = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
            core_listener.bind(str(CORE_CANCEL_ENDPOINT))
            os.chown(CORE_CANCEL_ENDPOINT, 0, 1110)
            CORE_CANCEL_ENDPOINT.chmod(0o660)
            core_listener.listen(16)
            sockets.append((CORE_CANCEL_ENDPOINT, CORE_CANCEL_ENDPOINT.lstat()))
            core = _b6_start_worker("core-cancel", case, core_listener, -1)
            children.append(core)
            ready = select.select([core[2], core[1], 3], [], [], None)[0]
            custody._role_active(3)
            assert core[2] in ready
            assert os.read(core[2], 1) == b"L"
        runner = _b6_start_worker("runner", case, attest_listener, -1)
        children.append(runner)
        ready = select.select([helper_listener.fileno(), runner[1], attester[1], 3], [], [], None)[0]
        custody._role_active(3)
        assert helper_listener.fileno() in ready
        connection, _ = helper_listener.accept()
        if isinstance(case, StatusCase):
            image = _b6_status_connection(case, connection, fixture, tree, observe)
        else:
            image = helper_connection(case, connection, fixture=fixture)
        core_data = None
        if core is not None:
            assert custody._wait(core[0], 3) == 0
            core[4]["wait_status"] = 0
            core_data = json.loads(os.read(core[2], 4096))
        assert custody._wait(runner[0], 3) == 0
        runner[4]["wait_status"] = 0
        assert os.write(finish_write, b"F") == 1
        assert custody._wait(attester[0], 3) == 0
        attester[4]["wait_status"] = 0
        runner_data = json.loads(os.read(runner[2], 4096))
        assert json.loads(os.read(attester[2], 4096)) == {"retired": True}
        result: dict[str, object] = {"scenario": scenario, "runner": runner_data, "workers": [child[4] for child in children]}
        if isinstance(image, helper.SpawnFailedError):
            result["exec_failure"] = {"result_type": "SpawnFailedError", "pid": image.child.pid, "wait_status": image.child.wait_status, "peak_rss_bytes": image.child.peak_rss_bytes, "cleanup": "COMPLETE", "notice_sequence": "READY_THEN_FAILED"}
        else:
            result["image_exit"] = {"reason": image.reason, "wait_status": image.wait_status, "peak_rss_bytes": image.peak_rss_bytes, "cleanup": image.cleanup, "protocol_version": image.protocol_version}
            seen = read_observation(observe)
            result["observation"] = {key: seen[key] for key in ("pid", "pgid", "sid", "fds", "cwd_empty", "argv", "env_names", "stdin_sha256")}
        if core_data is not None:
            assert runner_data == {"original_invocation_session_closed": True, "active_call_retired": True}
            result["runner"] = core_data["result"]
            result["core_cancel"] = core_data
        if resources is not None:
            result["resource_preflight"] = resources
        return result
    finally:
        # Original Root retirement still owns descendant uncertainty and prefix removal.
        # Socket identities are removed only after this successful case's real reaps.
        primary = sys.exception()
        failures: list[BaseException] = []
        if primary is None:
            for path, identity in sockets:
                try:
                    current = path.lstat()
                    assert (current.st_dev, current.st_ino) == (identity.st_dev, identity.st_ino)
                    path.unlink()
                except BaseException as error:  # noqa: BLE001 -- Retire every owned endpoint independently.
                    failures.append(error)
        try:
            _b6_close_owned((finish_read, finish_write, *(fd for child in children for fd in child[1:4])), (helper_listener, attest_listener, core_listener))
        except BaseException as error:  # noqa: BLE001 -- Preserve original owner cleanup failures.
            failures.append(error)
        if failures:
            if primary is not None:
                raise primary from BaseExceptionGroup("B6 endpoint retirement", failures)
            raise BaseExceptionGroup("B6 endpoint retirement", failures)
''')

p=HERE/"source"/name
p.parent.mkdir(parents=True,exist_ok=True)
p.write_text(s,encoding="utf-8",newline="\n")
print("Original fixture dispatch wired to eight special scenarios in CACHE")
