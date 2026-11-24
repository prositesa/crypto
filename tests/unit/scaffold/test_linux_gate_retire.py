"""Governed disposition of the retained d856 ADV-12 layout (scripts/linux_gate.py,
``router-role-retire``; Root ACK Q5-Q9 of 2026-11-09).

Nothing here reaches the router: the ssh/scp runner is a fake that answers as trader-test would,
and the router program is checked statically (its literal grammar, its exact copies of the
_ROOT_ROLE_CLEAN helpers, its closed words and fences) plus in-process up to its credential
refusal. A synthetic failure-evidence directory stands in for the real one; the real raw-log
sha256 stays the production pin and only its fixture copy is substituted. These are DATA and
grammar checks, never a native census, deletion or acceptance.
"""

import ast
import hashlib
import json
import os
import shlex
import stat
import subprocess
import sys
import time
from collections.abc import Callable, Sequence
from pathlib import Path
from types import MappingProxyType
from typing import Any

import pytest
from scripts import linux_gate as gate
from scripts import linux_si9_root_control as control
from scripts.linux_gate import EXIT_GREEN, EXIT_INFRA, RouterLink, RouterTarget, UsageError

RUN = "ROOT-SI9-ADV12-D856-R2-ARM-A--role-b9a7bf04603a4c8d4fe0b20efac2b0cb"
TARGET = RouterTarget("root@172.31.0.3", 22, "")


def _forged_target(host: object, port: object) -> RouterTarget:
    """A target the closed selector's constructor refuses (Root 2026-11-09), built field by field
    so the retirement's own link check is still exercised on it (defence in depth)."""
    target = object.__new__(RouterTarget)
    for name, value in (("host", host), ("port", port), ("identity", ""), ("name", "test")):
        object.__setattr__(target, name, value)
    return target


TEST_CONTAINER = f"{gate.TARGET_MARKER}trader-test 0\n"
PREFIX = f"export PATH={gate.ROUTER_SYSTEM_PATH} && "
# The measured C-SB-ADV12-1 custody line of the d856 raw log (root-role.log 881d2060...).
D856_CUSTODY: dict[str, list[Any]] = {
    "keys": [0, 0, 457, ["sbgk"]],
    "keys/sbgk": [0, 1011, 488, ["sbgk.key"]],
    "sb": [0, 0, 493, ["keys", "trust"]],
    "sbgk.identity": [0, 0, 256, 1, 149, "ENCODED"],
    "sbgk.key": [1011, 1011, 384, 1, 32],
    "trust": [0, 0, 448, ["sbgk.identity"]],
}
TREE: dict[str, tuple[Any, ...]] = {
    "adv12": ("d", 0, 0, 0o700, ("data",)),
    "adv12/data": ("d", 0, 0, 0o755, ("sb",)),
    "adv12/data/sb": ("d", 0, 0, 0o755, ("keys", "trust")),
    "adv12/data/sb/keys": ("d", 0, 0, 0o711, ("sbgk",)),
    "adv12/data/sb/keys/sbgk": ("d", 0, 1011, 0o750, ("sbgk.key",)),
    "adv12/data/sb/keys/sbgk/sbgk.key": ("f", 1011, 1011, 0o600, 32),
    "adv12/data/sb/trust": ("d", 0, 0, 0o700, ("sbgk.identity",)),
    "adv12/data/sb/trust/sbgk.identity": ("f", 0, 0, 0o400, 149),
}
ORDER = [
    "adv12/data/sb/keys/sbgk/sbgk.key",
    "adv12/data/sb/keys/sbgk",
    "adv12/data/sb/trust/sbgk.identity",
    "adv12/data/sb/keys",
    "adv12/data/sb/trust",
    "adv12/data/sb",
    "adv12/data",
    "adv12",
]
# Source segments at d85690a4d (the failed run's source): none of these may change here.
UNCHANGED = {
    "_ROOT_NATIVE_NAMESPACE_SOURCE": (
        "691bb052a6a9a01879f8cc46139d45136d2857d76eef98f8328b4658da2e21f5"
    ),
    "_ROOT_ROLE_MKRUN": "aa648ba50640ea9b21beff8d9853575097bceb45c8ff1bc1f8fc06254271a632",
    # p6-version (PR201; coordinator decision 2026-11-19, option B), the four rows below
    # that name PR201 moved from their train56 bytes by exactly the stated delta.
    # d856 freeze: the run these segments were frozen for is RETIRED (.cache/p6-full-closure/
    # claude-si9-operating-inventory-20261109/native-adv12-d856-retire/retire-report.json:
    # verdict RETIRED, retained [], root_census_ack_sha256 b47d7131...).
    # Approved vendor case: exact case+leaf+size+SHA permits its one large payload row.
    # Source rows32MiB, outer payload128MiB, namespaces, native timers and writes stay fixed.
    "_ROOT_ROLE_START": "ddcde7441df7326944c1a47d65bbf219e9111cab5c39b3993d99ac20fa786835",
    "_ROOT_ROLE_CLEAN": "88d9478a100adf39fff02a9ddae8bfe764110534d3f96ce6ced622139c73514d",
    "root_role_clean_command": "6211364fc9febbe5ebfba1ae688a9664cb271c3cd81e2b85d25546fb33f28fae",
    "root_role_start_command": "f82d2d54ea7fe34f49cc9ee3922896961ec973e3a5105d9bc1a26ed0f952b7d1",
    "root_role_mkrun_command": "539e62b53781251261072eb435638a7ffb0ecd3d55b89bd6af2d8ee0c10b097b",
    "_root_role_host_cleanup": "191685f933deed706efe7ebb162f65ac616865f92cdaa0e33b6ce54a2ab895c5",
    "_root_role_fetch": "d253b25dc703fbda3472b9f8262371ec83534d131abefe8849550b53ea26b430",
    # The two reviewed precondition-census sites (Root Q8 lease, R1/R2): S2 before the remote
    # mkrun and S3 before the fence; test_linux_gate_precondition.py pins their order.
    # Train56 integration: both sites carry exactly main's closed-target-selector change (PR206:
    # check_link first; the target check after the job read names the target), nothing else.
    # New approved case checks its fixed artifact metadata before source capture; one live
    # courier byte read still owns its complete custody/hash validation. Other cases keep order.
    # _router_role_run (PR201, was 6fa5d589): closed-case check; every case packs the immutable
    # public Git objects (_public_source_metadata/_release_public_pack; role cases all_public)
    # through _role_courier_inputs; metadata recheck before upload; after = the same OIDs'
    # bytes. A case outside _ROOT_ROLE_CASES (release) refuses at the S2 site before mkrun.
    "_router_role_run": "a51864af6442fd05c540b52a7bbfe1f059810d7cadcdfecbea8d1051c6761d08",
    # router_role_inner_main (PR201, was 03040af7): admits RELEASE_NATIVE_CASE, dispatches
    # through _root_role_case; a case outside _ROOT_ROLE_CASES refuses at the S3 site before
    # the fence (no reviewed declaration); the PLR0915 noqa is gone (shorter body).
    "router_role_inner_main": "0cf2c0d42bf8b8eb8042e137bf0a706113d73c23cde9b711f4b2945b79296a1c",
    "_root_role_remove_marker": "1370e5960b0d28910470892bc98ab0e0e3eeac914c699557fb714b86f66f9f1d",
    "_root_role_uncertain": "702f1612c2c9da8ac52f5264e2f04bdf38cf820275eec000e2220c8647d6dc94",
    "_root_role_release": "00e66b452619b202c33fc754ea885b9b07404958c32c0a39215eb9082f5ee09e",
    "_root_role_namespace_census": (
        "63c7d9425c6661d1d4220f551aba1ede0bd8be65fbd2cbe5dd80b25c004dc0ab"
    ),
    "_root_role_capture_namespace": (
        "18e7d7a582d21fc993d1b4fd8acfb7709851934d4f363c7893fc74877aa89752"
    ),
    "_root_role_inner_retire": "a6f586049ff51b5351de6a74541020c1608cc29ebe4930280f3d9789f0b32f13",
    # _RootRoleFence (PR201, was 88d1272e): retire() gains release=False; release=True adds
    # _release_prefix_absence(self.run) before the final verify; nothing else changed.
    "_RootRoleFence": "b555062ad6672ed6ba800f7c95a4148b24ad36748fe7e0486517c808bd01846d",
    "_RootRoleScope": "f56d5f3bc9eb98a0e96077c3ce7162db5a62fe0ff3d8918b4b896e0e758c04b1",
    "RouterLock": "27858bb76e4cf0bd87f02fd4c4cea4e3f4f22b99f117c602c5c4f19f70fc01c9",
    "ROUTER_SIDE": "63673f02f7d5e5754c404c722981c6fd610ab67c1c9d2e9c3fd264ae220fe3cc",
    "validate_root_role_run": "37ed087172771406451025404f6493237df9f8cebf9e8b8cca34f4d2b3dcf48f",
    # PR206: the expected host name is the link target's own (test, test2 or test3).
    "check_target": "3043cd6bfc48060f98e9c790743f11c6d69d3d38eb724a31ddd4fde3dce8ef09",
}
# The executed bytes of the unchanged cleanup courier at d85690a4d.
CLEAN_SHA256 = "173d4865383a46f731d06fa954909311df822f7cf4372874e68ddbdd1ca5ea51"
PROGRAM_SHA256 = hashlib.sha256(gate._ROOT_ROLE_RETIRE.encode("utf-8")).hexdigest()
SOURCE = {
    "head": "a" * 40,
    "tree": "b" * 40,
    "status_sha256": "c" * 64,
    "index_sha256": "d" * 64,
    "linux_gate_sha256": "e" * 64,
    "program_sha256": PROGRAM_SHA256,
}
REPORT_KEYS = {
    "format",
    "phase",
    "run",
    "creation",
    "failed_run",
    "recovery_source",
    "recovery_source_held",
    "phase1",
    "root_census_ack_sha256",
    "root_census_ack_record",
    "phase2",
    "clean",
    "layout_regular_files_opened",
    "census_is_birth_proof",
    "runtime_authority",
    "verdict",
    "refusal",
    "retained",
    "qualification",
    "d856_grade_unchanged",
}


def _canonical(document: object) -> bytes:
    return json.dumps(document, sort_keys=True, separators=(",", ":")).encode("ascii")


def _program_tree() -> ast.Module:
    return ast.parse(gate._ROOT_ROLE_RETIRE)


def _program_literal(name: str) -> Any:
    for node in _program_tree().body:
        if (
            isinstance(node, ast.Assign)
            and len(node.targets) == 1
            and isinstance(node.targets[0], ast.Name)
            and node.targets[0].id == name
        ):
            return ast.literal_eval(node.value)
    raise AssertionError(name)


def _functions(source: str) -> dict[str, list[str]]:
    found: dict[str, list[str]] = {}
    for node in ast.parse(source).body:
        if isinstance(node, ast.FunctionDef):
            segment = ast.get_source_segment(source, node)
            assert segment is not None
            found.setdefault(node.name, []).append(segment)
    return found


def _calls(tree: ast.AST) -> list[ast.Call]:
    return [node for node in ast.walk(tree) if isinstance(node, ast.Call)]


def _attribute(call: ast.Call, owner: str, name: str) -> bool:
    return (
        isinstance(call.func, ast.Attribute)
        and call.func.attr == name
        and isinstance(call.func.value, ast.Name)
        and call.func.value.id == owner
    )


def _program_body() -> list[ast.stmt]:
    """The retirement program without the shared, separately pinned namespace observer."""
    body = _program_tree().body
    assert isinstance(body[0], ast.FunctionDef)
    assert body[0].name == "_native_namespace_view"
    return body[1:]


# --- the command, its arguments and the router program ------------------------------------------


def test_retire_subcommand_is_closed_to_the_d856_run_and_two_phases(tmp_path: Path) -> None:
    args = gate._parser().parse_args(
        ["router-role-retire", "--phase", "census", "--run", RUN, "--evidence", str(tmp_path)]
    )
    assert (args.phase, args.run, args.evidence, args.census_sha256) == (
        "census",
        RUN,
        tmp_path,
        None,
    )
    for argv in (
        ["router-role-retire", "--phase", "clean", "--run", RUN, "--evidence", "x"],
        [
            "router-role-retire",
            "--phase",
            "census",
            "--run",
            "L1--role-" + "d" * 32,
            "--evidence",
            "x",
        ],
        ["router-role-retire", "--phase", "census", "--run", RUN],
    ):
        with pytest.raises(SystemExit):
            gate._parser().parse_args(argv)


@pytest.mark.parametrize(
    ("phase", "digest"),
    [("census", "e" * 64), ("retire", None), ("retire", "E" * 64), ("retire", "e" * 63)],
)
def test_retire_main_refuses_an_unpaired_or_malformed_census_hash(
    phase: str, digest: str | None, tmp_path: Path
) -> None:
    with pytest.raises(UsageError):
        gate.router_role_retire_main(phase, RUN, tmp_path, digest)
    with pytest.raises(UsageError):
        gate.router_role_retire_main("census", "L1--role-" + "d" * 32, tmp_path, None)
    assert not (tmp_path.parent / gate._RETIRE_DIRECTORY).exists()


def test_retire_command_is_the_fixed_python_and_the_closed_program() -> None:
    for phase, digest, tail in (
        ("census", None, ["census"]),
        ("retire", "e" * 64, ["retire", "e" * 64]),
    ):
        argv = shlex.split(gate.root_role_retire_command(phase, digest))
        assert argv[:6] == ["exec", gate.ROUTER_PYTHON, "-I", "-S", "-B", "-c"]
        assert argv[6] == gate._ROOT_ROLE_RETIRE
        assert argv[7:] == tail
    compile(gate._ROOT_ROLE_RETIRE, "<closed-role-retire>", "exec")


@pytest.mark.parametrize(
    ("phase", "digest"),
    [("census", "e" * 64), ("retire", None), ("retire", "e" * 65), ("clean", None), ("", None)],
)
def test_retire_command_refuses_other_phases(phase: str, digest: str | None) -> None:
    with pytest.raises(UsageError):
        gate.root_role_retire_command(phase, digest)


def test_retire_command_fits_the_windows_command_line_without_quote_expansion() -> None:
    assert "'" not in gate._ROOT_ROLE_RETIRE
    argv = gate.ssh_argv(
        TARGET, "ssh", gate.remote_command(gate.root_role_retire_command("retire", "e" * 64))
    )
    assert len(subprocess.list2cmdline(argv)) < 32000


def test_retire_program_literals_are_the_exact_d856_binding() -> None:
    assert _program_literal("RUN") == gate._RETIRE_RUN == RUN
    assert (_program_literal("DEV"), _program_literal("INO")) == (27, 27399923)
    assert dict(gate._RETIRE_CREATION) == {
        "dev": 27,
        "format": "linux-gate.role-staging.v1",
        "ino": 27399923,
        "run": RUN,
    }
    assert _program_literal("BINDING_SHA") == gate._RETIRE_FAILED["binding_sha256"]
    assert _program_literal("PACK_SHA") == gate._RETIRE_FAILED["source_pack_sha256"]
    assert dict(gate._RETIRE_FAILED) == {
        "head": "d85690a4d2616d9f32f6f43169dc632eb55cfcda",
        "binding_sha256": "a768e55ed7e9a89e6c960ec65aa7cbcc000296a5c35cd17258497913b518e483",
        "source_pack_sha256": "e6c1523be0550d70ee6a54a334659286de65cfbc250eb72ec8e0c21fd6d81d69",
        "raw_log_sha256": "881d206004eb450672801805cc498dfaea11c4e4e16952a257a561c20ae60bf5",
        "native_case": "sbox-installed-adv12",
        "grade": "ACTUAL_NATIVE_ARM_INFRA_CLEAN_SOURCE_LAYOUT_RETAINED_UNQUALIFIED",
    }
    assert set(_program_literal("UIDS")) == control.ADV12_UIDS
    assert len(_program_literal("UIDS")) == len(control.ADV12_UIDS)
    assert _program_literal("PREFIXES") == (*control.ROLE_PREFIXES, control.METADATA_PREFIX)


def test_retire_grammar_is_the_measured_eight_entry_sbgk_tree() -> None:
    assert _program_literal("TREE") == TREE == dict(gate._RETIRE_TREE)
    assert len(TREE) == 8
    assert sorted(TREE, key=lambda value: (-value.count("/"), value)) == ORDER
    assert gate._retire_expected_custody() == D856_CUSTODY
    names = {path.rpartition("/")[2] for path in TREE}
    assert not any(name.startswith(".") or "bench" in name or name == "si" for name in names)
    for path, (kind, *_state, extra) in TREE.items():
        if kind == "d":
            assert list(extra) == sorted(extra)
            assert {f"{path}/{name}" for name in extra} == {
                child for child in TREE if child.rpartition("/")[0] == path
            }


def test_retire_program_copies_the_clean_helpers_byte_for_byte() -> None:
    assert gate._ROOT_ROLE_RETIRE.startswith(gate._ROOT_NATIVE_NAMESPACE_SOURCE)
    clean, retire = _functions(gate._ROOT_ROLE_CLEAN), _functions(gate._ROOT_ROLE_RETIRE)
    assert clean["_native_namespace_view"] == retire["_native_namespace_view"]
    for name in gate._RETIRE_COPIED_HELPERS:
        assert len(clean[name]) == len(retire[name]) == 1
        assert retire[name] == clean[name]
    own = set(retire) - set(gate._RETIRE_COPIED_HELPERS) - {"_native_namespace_view"}
    assert own == {"progress", "refuse", "read_public", "absent", "prefixes_absent", "acl"}
    assert retire["refuse"] != clean["refuse"]


def test_clean_fence_success_path_and_other_cases_are_unchanged() -> None:
    assert hashlib.sha256(gate._ROOT_ROLE_CLEAN.encode("utf-8")).hexdigest() == CLEAN_SHA256
    source = Path(gate.__file__).read_text(encoding="utf-8")
    found: dict[str, str] = {}
    for node in ast.parse(source).body:
        name = (
            node.name
            if isinstance(node, (ast.FunctionDef, ast.ClassDef))
            else node.target.id
            if isinstance(node, ast.AnnAssign) and isinstance(node.target, ast.Name)
            else None
        )
        if name in UNCHANGED:
            segment = ast.get_source_segment(source, node)
            assert segment is not None
            found[name] = hashlib.sha256(segment.encode("utf-8")).hexdigest()
    assert found == UNCHANGED
    assert set(gate.ROUTER_SIDE) == {"router-inner", "router-clean", "router-role-inner"}
    assert set(gate._LAPTOP_UNLABELLED) == {"router-role-retire", "router-cli-incident-retire"}
    root_control = gate._parser().parse_args(
        ["router-pytest", "--leg", "A", "--root-control", "sbox-installed-adv12"]
    )
    assert gate._router_job_of(root_control) == gate.RouterJob(
        "pytest", "A", (), "sbox-installed-adv12"
    )


def test_retire_program_closed_words_match_the_laptop_tables() -> None:
    reasons = {
        node.value.value
        for statement in _program_body()
        for node in ast.walk(statement)
        if isinstance(node, ast.Assign)
        and len(node.targets) == 1
        and isinstance(node.targets[0], ast.Name)
        and node.targets[0].id == "reason"
        and isinstance(node.value, ast.Constant)
    }
    constants = {
        node.value
        for node in ast.walk(_program_tree())
        if isinstance(node, ast.Constant) and isinstance(node.value, str)
    }
    assert reasons | {"TIMER"} | {"FD_RETIREMENT"} == gate._RETIRE_ROUTER_WORDS
    assert "TIMER" in constants
    assert "ROOT_ROLE_RETIRE_REFUSED:FD_RETIREMENT" in constants
    laptop = Path(gate.__file__).read_text(encoding="utf-8")
    words = {
        call.args[0].value
        for call in _calls(ast.parse(laptop))
        if isinstance(call.func, ast.Name)
        and call.func.id == "_RetireRefusedError"
        and call.args
        and isinstance(call.args[0], ast.Constant)
    }
    assigned = {
        node.value.value
        for node in ast.walk(ast.parse(laptop))
        if isinstance(node, ast.Assign)
        and len(node.targets) == 1
        and isinstance(node.targets[0], ast.Subscript)
        and isinstance(node.targets[0].slice, ast.Constant)
        and node.targets[0].slice.value == "refusal"
        and isinstance(node.value, ast.Constant)
        and isinstance(node.value.value, str)
    }
    assert words | assigned == gate._RETIRE_HOST_WORDS


# Every os function the program may call, every builtin it may call and its one import line.
PROGRAM_OS_CALLS = {
    "close",
    "fstat",
    "fsync",
    "getgroups",
    "getpid",
    "getresgid",
    "getresuid",
    "listdir",
    "listxattr",
    "open",
    "pidfd_open",
    "pread",
    "read",
    "readlink",
    "rmdir",
    "stat",
    "timerfd_create",
    "timerfd_settime_ns",
    "umask",
    "unlink",
    "write",
}
PROGRAM_BUILTINS = {
    "SystemExit",
    "all",
    "any",
    "bytearray",
    "bytes",
    "int",
    "len",
    "list",
    "memoryview",
    "min",
    "open",
    "print",
    "reversed",
    "set",
    "sorted",
    "tuple",
    "type",
}
DIRECTORY_FLAGS = "os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW | os.O_CLOEXEC"
READ_FLAGS = "os.O_RDONLY | os.O_NONBLOCK | os.O_NOFOLLOW | os.O_CLOEXEC"
RECORD_FLAGS = {
    "uncertainty.json": READ_FLAGS,
    "namespace-census.json": "os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW | os.O_CLOEXEC",
}


def _owners(body: Sequence[ast.stmt]) -> dict[int, str]:
    """id(call) -> the top-level function holding it; '' for module-level code."""
    return {
        id(call): statement.name if isinstance(statement, ast.FunctionDef) else ""
        for statement in body
        for call in _calls(statement)
    }


def _attribute_of(call: ast.Call, owner: str) -> bool:
    return (
        isinstance(call.func, ast.Attribute)
        and isinstance(call.func.value, ast.Name)
        and call.func.value.id == owner
    )


def test_retire_program_calls_only_its_closed_os_and_builtin_surface() -> None:
    body = _program_body()
    module = ast.Module(body=body, type_ignores=[])
    imports = [node for node in ast.walk(module) if isinstance(node, (ast.Import, ast.ImportFrom))]
    assert [ast.unparse(node) for node in imports] == [
        "import errno, hashlib, json, os, re, select, stat, sys, time"
    ]
    os_names = {
        node.attr
        for node in ast.walk(module)
        if isinstance(node, ast.Attribute)
        and isinstance(node.value, ast.Name)
        and node.value.id == "os"
    }
    called = {
        call.func.attr
        for call in _calls(module)
        if _attribute_of(call, "os") and isinstance(call.func, ast.Attribute)
    }
    assert called == PROGRAM_OS_CALLS  # Never remove/removedirs/rename/chmod/kill/fdopen/...
    assert os_names - called == {
        "O_RDONLY",
        "O_WRONLY",
        "O_CREAT",
        "O_EXCL",
        "O_NONBLOCK",
        "O_DIRECTORY",
        "O_NOFOLLOW",
        "O_CLOEXEC",
        "TFD_CLOEXEC",
        "TFD_NONBLOCK",
    }
    defined = {node.name for node in body if isinstance(node, ast.FunctionDef)}
    named = {call.func.id for call in _calls(module) if isinstance(call.func, ast.Name)}
    assert named <= PROGRAM_BUILTINS | defined | {"_native_namespace_view"}
    referenced = {node.id for node in ast.walk(module) if isinstance(node, ast.Name)}
    assert not referenced & {
        "shutil",
        "subprocess",
        "pathlib",
        "io",
        "ctypes",
        "signal",
        "builtins",
        "importlib",
        "__import__",
        "getattr",
        "exec",
        "eval",
        "compile",
    }


def test_retire_program_never_changes_owner_mode_signals_or_reads_a_layout_file() -> None:
    body = _program_body()
    module = ast.Module(body=body, type_ignores=[])
    owners = _owners(body)
    calls = _calls(module)
    # The directory flags are bound once, at module level, and always hold O_DIRECTORY.
    stores = [
        node
        for node in ast.walk(module)
        if isinstance(node, ast.Name) and node.id == "flags" and isinstance(node.ctx, ast.Store)
    ]
    assert len(stores) == 1
    arguments = [node for node in ast.walk(module) if isinstance(node, ast.arg)]
    assert "flags" not in {node.arg for node in arguments}
    [assignment] = [
        node
        for node in body
        if isinstance(node, ast.Assign)
        and [ast.unparse(target) for target in node.targets] == ["flags"]
    ]
    assert ast.unparse(assignment.value) == DIRECTORY_FLAGS
    readers: dict[str, set[str]] = {"read_file": set(), "read_public": set()}
    for call in calls:
        if isinstance(call.func, ast.Name) and call.func.id in readers:
            assert isinstance(call.args[1], ast.Constant)
            assert isinstance(call.args[1].value, str)
            readers[call.func.id].add(call.args[1].value)
        if _attribute(call, "os", "open"):
            first, mode = call.args[0], ast.unparse(call.args[1])
            owner = owners[id(call)]
            if mode == "flags":
                continue  # O_DIRECTORY: a layout regular file can never be opened this way.
            if isinstance(first, ast.Constant) and first.value in RECORD_FLAGS:
                assert owner == ""
                assert mode == RECORD_FLAGS[first.value], ast.dump(call)
                continue
            # Every other open, module level included, is a fixed public record reader.
            assert owner in {"read_file", "read_public"}, ast.unparse(call)
            assert isinstance(first, ast.Name)
            assert first.id == "name"
            assert mode == READ_FLAGS
        if _attribute(call, "os", "read"):
            assert owners[id(call)] in {"read_file", "read_public"}
        if _attribute(call, "os", "unlink") or _attribute(call, "os", "rmdir"):
            first = call.args[0]
            assert ast.unparse(first) == "parts[-1]" or (
                _attribute(call, "os", "unlink")
                and isinstance(first, ast.Constant)
                and first.value == "uncertainty.json"
            )
        if isinstance(call.func, ast.Name) and call.func.id == "open":
            assert ast.unparse(call.args[0]) in {
                "'/proc/sys/kernel/random/boot_id'",
                "'/proc/' + name + '/status'",
                "'/proc/' + name + '/stat'",
            }
    assert readers == {
        "read_file": {"staging.json", "bootstrap-owner.json", "uncertainty.json"},
        "read_public": {"binding.json"},
    }
    writes = [call for call in calls if _attribute(call, "os", "write")]
    assert [(ast.unparse(call), owners[id(call)]) for call in writes] == [
        ("os.write(fd, left)", "")
    ]
    preads = [call for call in calls if _attribute(call, "os", "pread")]
    assert len(preads) == 1
    assert ast.unparse(preads[0]) == "os.pread(fd, len(marker_raw) + 1, 0)"


def _statements(body: Sequence[ast.stmt]) -> list[str]:
    return [ast.unparse(statement) for statement in body]


def test_each_effect_is_recorded_at_once_and_the_marker_goes_last() -> None:
    module = ast.Module(body=_program_body(), type_ignores=[])
    blocks: list[list[ast.stmt]] = []
    for node in ast.walk(module):
        for name in ("body", "orelse", "finalbody"):
            block = getattr(node, name, None)
            if isinstance(block, list) and block and isinstance(block[0], ast.stmt):
                blocks.append(block)
    [removal] = [block for block in blocks if "removed.append(relative)" in _statements(block)]
    text = _statements(removal)
    index = text.index("removed.append(relative)")
    assert "os.rmdir(parts[-1], dir_fd=directory)" in text[index - 1]
    assert "os.unlink(parts[-1], dir_fd=directory)" in text[index - 1]
    assert text[index + 1] == "os.fsync(directory)"
    [retire] = [block for block in blocks if "entries = capture(base)" in _statements(block)]
    text = _statements(retire)
    created = next(n for n, line in enumerate(text) if "'namespace-census.json'" in line)
    unlink = text.index("os.unlink('uncertainty.json', dir_fd=base)")
    assert text.index("entries = capture(base)") < created < unlink
    assert text[created + 1] == "census_state = 'CREATED'"
    assert text.index("census_state = hashlib.sha256(namespace).hexdigest()") < unlink
    assert text[unlink - 1] == "active()"
    assert text[unlink + 1] == "marker_state = 'REMOVED'"
    assert [line for line in text[unlink + 1 :] if line.startswith("os.")] == ["os.fsync(base)"]
    finals = [
        _statements(node.finalbody)
        for node in ast.walk(module)
        if isinstance(node, ast.Try) and node.finalbody and node.handlers
    ]
    assert len(finals) == 1
    assert finals[0][-1] == (
        "if failed:\n    progress()\n    raise SystemExit('ROOT_ROLE_RETIRE_REFUSED:FD_RETIREMENT')"
    )


def _execute_program(monkeypatch: pytest.MonkeyPatch, argv: Sequence[str], uid: int) -> str:
    monkeypatch.setattr(sys, "argv", ["-c", *argv])
    monkeypatch.setattr(os, "getresuid", lambda: (uid, uid, uid), raising=False)
    monkeypatch.setattr(os, "getresgid", lambda: (uid, uid, uid), raising=False)
    code = compile(gate._ROOT_ROLE_RETIRE, "<closed-role-retire>", "exec")
    with pytest.raises(SystemExit) as stopped:
        exec(code, {"__name__": "__closed_role_retire__"})  # noqa: S102 - the fixed program
    return str(stopped.value)


@pytest.mark.parametrize(
    "argv",
    [
        [],
        ["census", "e" * 64],
        ["retire"],
        ["retire", "E" * 64],
        ["retire", "e" * 63],
        ["retire", "e" * 64, "x"],
        ["clean"],
        ["census", "census"],
    ],
)
def test_retire_program_refuses_other_arguments_before_any_effect(
    argv: list[str], monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    assert _execute_program(monkeypatch, argv, 0) == "ROOT_ROLE_RETIRE_REFUSED:ARGUMENTS"
    assert capsys.readouterr().out == ""


@pytest.mark.parametrize("argv", [["census"], ["retire", "e" * 64]])
def test_retire_program_refuses_a_non_root_process_before_any_effect(
    argv: list[str], monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    assert _execute_program(monkeypatch, argv, 1000) == "ROOT_ROLE_RETIRE_REFUSED:CREDENTIALS"
    assert capsys.readouterr().out == ""


class _PastCredentialsError(Exception):
    """The first native call after the credential check: proof that the check let it pass."""


def _execute_on_router_python(
    monkeypatch: pytest.MonkeyPatch, uids: tuple[int, int], version: tuple[int, int, int]
) -> str:
    """The program on any host Python, with the router's version and the given uid/gid."""
    monkeypatch.setattr(sys, "argv", ["-c", "census"])
    monkeypatch.setattr(sys, "version_info", (*version, "final", 0))
    monkeypatch.setattr(os, "getresuid", lambda: (uids[0],) * 3, raising=False)
    monkeypatch.setattr(os, "getresgid", lambda: (uids[1],) * 3, raising=False)

    def timer(*_args: object, **_kwargs: object) -> int:
        raise _PastCredentialsError

    # Linux constants the next statements name; the real values wherever the host has them.
    for name, value in {
        "O_DIRECTORY": 0o200000,
        "O_NOFOLLOW": 0o400000,
        "O_CLOEXEC": 0o2000000,
        "TFD_CLOEXEC": 0o2000000,
        "TFD_NONBLOCK": 0o4000,
    }.items():
        monkeypatch.setattr(os, name, getattr(os, name, value), raising=False)
    monkeypatch.setattr(time, "CLOCK_MONOTONIC", getattr(time, "CLOCK_MONOTONIC", 1), raising=False)
    monkeypatch.setattr(os, "timerfd_create", timer, raising=False)
    code = compile(gate._ROOT_ROLE_RETIRE, "<closed-role-retire>", "exec")
    try:
        exec(code, {"__name__": "__closed_role_retire__"})  # noqa: S102 - the fixed program
    except SystemExit as stopped:
        return str(stopped.code)
    except _PastCredentialsError:
        return "PAST_CREDENTIALS"
    raise AssertionError("the program neither refused nor reached its timer")


@pytest.mark.parametrize(
    ("uids", "version"),
    [
        ((1000, 1000), (3, 14, 8)),
        ((0, 1000), (3, 14, 8)),
        ((1000, 0), (3, 14, 8)),
        ((1011, 1011), (3, 14, 8)),
        ((0, 0), (3, 14, 7)),
        ((0, 0), (3, 15, 0)),
    ],
)
def test_the_credential_check_refuses_on_any_host_python(
    uids: tuple[int, int],
    version: tuple[int, int, int],
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    assert _execute_on_router_python(monkeypatch, uids, version) == (
        "ROOT_ROLE_RETIRE_REFUSED:CREDENTIALS"
    )
    assert capsys.readouterr().out == ""


def test_root_on_the_router_python_passes_the_credential_check(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    assert _execute_on_router_python(monkeypatch, (0, 0), (3, 14, 8)) == "PAST_CREDENTIALS"
    assert capsys.readouterr().out == ""


# --- the laptop phases against a fake trader-test ------------------------------------------------


def _observed_line(custody: object) -> str:
    body = {"custody": custody, "probes": ["open_key", "stat_key", "list_keys", "open_identity"]}
    return "ADV12-OBSERVED C-SB-ADV12-1 848ms " + _canonical(body).decode("ascii")


def _raw_log(lines: Sequence[str]) -> bytes:
    return "\n".join(
        [
            "Successfully installed trader-safebox-bootstrap-0",
            'ADV12-OBSERVED ROOT_DAC 0ms {"after_drop":[0,0,0,0,0],"initial":"PRESENT"}',
            *lines,
            "_governed_installed_role_control.ControlError: SBOX_ROLE_CLEANUP_UNCONFIRMED",
            "",
        ]
    ).encode("utf-8")


def _evidence(root: Path) -> Path:
    evidence = root / "inventory" / gate._RETIRE_EVIDENCE
    evidence.mkdir(parents=True)
    failed = gate._RETIRE_FAILED
    creation = {"dev": 27, "format": "linux-gate.role-staging.v1", "ino": 27399923, "run": RUN}
    guard = {
        "held": True,
        "head": failed["head"],
        "source_pack_sha256": failed["source_pack_sha256"],
        "inputs": {
            "binding_sha256": failed["binding_sha256"],
            "source_pack_sha256": failed["source_pack_sha256"],
            "head": failed["head"],
            "source_files": 2504,
        },
    }
    summary = {
        "verdict": "INFRA",
        "qualification": "UNQUALIFIED",
        "error_class": "InfraError",
        "native_case": "sbox-installed-adv12",
        "pytest_leg_accepted": False,
        "phase_accepted": False,
    }
    for name, body in (
        ("creation.json", creation),
        ("source-guard.json", guard),
        ("summary.json", summary),
    ):
        (evidence / name).write_text(json.dumps(body, indent=1) + "\n", encoding="utf-8")
    (evidence / "root-role.log").write_bytes(_raw_log([_observed_line(D856_CUSTODY)]))
    (evidence / "root-role-cleanup.log").write_bytes(b"ROOT_ROLE_CLEANUP_UNCONFIRMED\n")
    return evidence


def _pin_raw_log(monkeypatch: pytest.MonkeyPatch, evidence: Path) -> None:
    """The fixture log replaces only the raw-log pin; every other binding stays the d856 one."""
    digest = hashlib.sha256((evidence / "root-role.log").read_bytes()).hexdigest()
    pinned = MappingProxyType({**gate._RETIRE_FAILED, "raw_log_sha256": digest})
    monkeypatch.setattr(gate, "_RETIRE_FAILED", pinned)


def _census() -> dict[str, Any]:
    layout: dict[str, Any] = {}
    for index, (path, (kind, uid, gid, mode, extra)) in enumerate(TREE.items()):
        directory = kind == "d"
        layout[path] = {
            "stat": [
                27,
                27400000 + index,
                (stat.S_IFDIR if directory else stat.S_IFREG) | mode,
                uid,
                gid,
                2 if directory else 1,
                4096 if directory else extra,
                1794233000000000000 + index,
                1794233000000000001 + index,
            ],
            "entries": list(extra) if directory else None,
        }
    return {
        "format": "linux-gate.role-retire-census.v1",
        "run": RUN,
        "dev": 27,
        "ino": 27399923,
        "binding_sha256": gate._RETIRE_FAILED["binding_sha256"],
        "pack_sha256": gate._RETIRE_FAILED["source_pack_sha256"],
        "owner": "RETIRED",
        "uids": "ABSENT",
        "global_prefixes": "ABSENT",
        "marker": [27, 27399990, stat.S_IFREG | 0o444, 0, 0, 1, 97, 7, 8],
        "result": "ABSENT",
        "namespace_census": "ABSENT",
        "data": {
            "kind": "d",
            "uid": 1000,
            "gid": 1000,
            "mode": 0o700,
            "acl_access": "ABSENT",
            "acl_default": "ABSENT",
        },
        "root_groups": [0],
        "layout": layout,
    }


class _Trader:
    """Answers the probe, the closed program, the census fetch and CLEAN as trader-test would."""

    def __init__(self, **answers: tuple[int, str]) -> None:
        self.answers = answers
        self.namespace = b'{"entries":{}}'
        self.calls: list[list[str]] = []
        self.kinds: list[str] = []
        self.commands: list[list[str]] = []

    def __call__(
        self, argv: Sequence[str], *, cwd: Path, timeout_s: int, log: Path | None = None
    ) -> tuple[int, str]:
        argv = list(argv)
        assert timeout_s > 0
        self.calls.append(argv)
        if argv[0] == "scp":
            self.kinds.append("fetch")
            assert argv[-2] == f"{TARGET.host}:{gate.ROOT_ROLE_RUNS}/{RUN}/namespace-census.json"
            (cwd / argv[-1]).write_bytes(self.namespace)
            return self.answers.get("fetch", (0, ""))
        command = argv[-1].removeprefix(PREFIX)
        if command == gate.target_command():
            self.kinds.append("probe")
            return self.answers.get("probe", (0, TEST_CONTAINER))
        words = shlex.split(command)
        self.commands.append(words)
        kind = (
            words[7]
            if words[6] == gate._ROOT_ROLE_RETIRE
            else "clean"
            if words[6] == gate._ROOT_ROLE_CLEAN
            else "other"
        )
        self.kinds.append(kind)
        code, output = self.answers[kind]
        if log is not None:
            log.write_text(output, encoding="utf-8")
        return code, output


def _identity() -> dict[str, Any]:
    """The recovery source as _retire_source_identity reports it; the program sha is live."""
    program = hashlib.sha256(gate._ROOT_ROLE_RETIRE.encode("utf-8")).hexdigest()
    return {**SOURCE, "program_sha256": program}


@pytest.fixture
def evidence(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> Path:
    found = _evidence(tmp_path)
    _pin_raw_log(monkeypatch, found)
    monkeypatch.setattr(gate, "_retire_source_identity", _identity)
    return found


def _main(evidence: Path, fake: _Trader, monkeypatch: pytest.MonkeyPatch, *argv: str) -> int:
    link = RouterLink(TARGET, "ssh", "scp", fake)
    monkeypatch.setattr(RouterLink, "default", classmethod(lambda _cls: link))
    return gate.main(["router-role-retire", "--run", RUN, "--evidence", str(evidence), *argv])


def _snapshot(directory: Path) -> dict[str, bytes]:
    return {path.name: path.read_bytes() for path in sorted(directory.iterdir())}


def _census_answer(census: dict[str, Any] | None = None) -> tuple[int, str]:
    raw = _canonical(_census() if census is None else census).decode("ascii")
    return 0, f"Warning: Permanently added host.\nROOT-ROLE-RETIRE-CENSUS {raw}\n"


def _ack(evidence: Path, digest: str, **fields: object) -> Path:
    """Root's own ACK record (any JSON layout; its canonical content is what counts)."""
    body = {
        "census_sha256": digest,
        "format": "linux-gate.role-retire-census-ack.v1",
        "program_sha256": PROGRAM_SHA256,
        "run": RUN,
        **fields,
    }
    path = evidence.parent / gate._RETIRE_DIRECTORY / gate._RETIRE_ACK
    path.write_text(json.dumps(body, indent=1) + "\n", encoding="utf-8")
    return path


def _record_census(
    evidence: Path,
    monkeypatch: pytest.MonkeyPatch,
    census: dict[str, Any] | None = None,
    *,
    ack: bool = True,
) -> str:
    fake = _Trader(census=_census_answer(census))
    assert _main(evidence, fake, monkeypatch, "--phase", "census") == EXIT_GREEN
    digest = hashlib.sha256(_canonical(_census() if census is None else census)).hexdigest()
    if ack:
        _ack(evidence, digest)
    return digest


def _report(directory: Path, name: str) -> dict[str, Any]:
    report = json.loads((directory / name).read_text(encoding="utf-8"))
    assert set(report) == REPORT_KEYS
    assert report["format"] == "linux-gate.role-retire-report.v1"
    assert report["run"] == RUN
    assert report["creation"] == {"dev": 27, "ino": 27399923}
    assert report["layout_regular_files_opened"] == 0
    assert report["census_is_birth_proof"] is False
    assert report["runtime_authority"] is False
    assert report["qualification"] == "DISPOSITION_ONLY_NO_NATIVE_ACCEPTANCE"
    assert report["d856_grade_unchanged"] == gate._RETIRE_FAILED["grade"]
    assert report["recovery_source"] == SOURCE
    assert report["recovery_source_held"] is True
    return dict(report)


def test_census_phase_records_the_exact_census_and_the_report_schema(
    evidence: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    before = _snapshot(evidence)
    fake = _Trader(census=_census_answer())
    assert _main(evidence, fake, monkeypatch, "--phase", "census") == EXIT_GREEN
    retire = evidence.parent / gate._RETIRE_DIRECTORY
    assert fake.kinds == ["probe", "census"]
    assert fake.commands == [shlex.split(gate.root_role_retire_command("census"))]
    assert {path.name for path in retire.iterdir()} == gate._RETIRE_CENSUS_FILES
    raw = (retire / "retire-census.json").read_bytes()
    assert raw == _canonical(_census())
    digest = hashlib.sha256(raw).hexdigest()
    report = _report(retire, "census-report.json")
    assert report["phase"] == "census"
    assert report["verdict"] == "CENSUS_RECORDED"
    assert report["refusal"] is None
    assert report["retained"] == ["LAYOUT", "MARKER", "NAMESPACE"]
    assert report["phase1"]["census_sha256"] == digest
    assert report["phase1"]["custody_line_match"] is True
    assert report["phase1"]["layout"] == sorted(TREE)
    assert report["phase2"] is None
    assert report["clean"] is None
    assert report["failed_run"]["evidence_sha256"] == {
        name: hashlib.sha256(data).hexdigest() for name, data in before.items()
    }
    assert digest in capsys.readouterr().out
    assert _snapshot(evidence) == before
    again = _Trader(census=_census_answer())
    assert _main(evidence, again, monkeypatch, "--phase", "census") == EXIT_INFRA
    assert again.calls == []
    assert "RETIRE_DIR" in capsys.readouterr().out


def _json_edit(name: str, edit: Callable[[dict[str, Any]], None]) -> Callable[[Path], None]:
    def mutate(evidence: Path) -> None:
        path = evidence / name
        body = json.loads(path.read_text(encoding="utf-8"))
        edit(body)
        path.write_text(json.dumps(body), encoding="utf-8")

    return mutate


def _log_edit(lines: Sequence[str]) -> Callable[[Path], None]:
    def mutate(evidence: Path) -> None:
        (evidence / "root-role.log").write_bytes(_raw_log(lines))

    return mutate


def _custody(name: str, row: list[Any]) -> list[str]:
    return [_observed_line({**D856_CUSTODY, name: row})]


def _write(name: str, data: bytes) -> Callable[[Path], None]:
    def mutate(evidence: Path) -> None:
        (evidence / name).write_bytes(data)

    return mutate


def _remove(name: str) -> Callable[[Path], None]:
    def mutate(evidence: Path) -> None:
        (evidence / name).unlink()

    return mutate


EVIDENCE_REFUSALS: dict[str, tuple[Callable[[Path], None], bool, str]] = {
    "creation-dev": (_json_edit("creation.json", lambda b: b.update(dev=28)), False, "CREATION"),
    "creation-ino": (
        _json_edit("creation.json", lambda b: b.update(ino=27399924)),
        False,
        "CREATION",
    ),
    "creation-run": (
        _json_edit("creation.json", lambda b: b.update(run="L1--role-" + "d" * 32)),
        False,
        "CREATION",
    ),
    "creation-format": (
        _json_edit("creation.json", lambda b: b.update(format="linux-gate.role-staging.v2")),
        False,
        "CREATION",
    ),
    "creation-float-alias": (
        _json_edit("creation.json", lambda b: b.update(dev=27.0)),
        False,
        "CREATION",
    ),
    "creation-extra": (
        _json_edit("creation.json", lambda b: b.update(approved=True)),
        False,
        "CREATION",
    ),
    "guard-held": (
        _json_edit("source-guard.json", lambda b: b.update(held=False)),
        False,
        "BINDING",
    ),
    "guard-head": (
        _json_edit("source-guard.json", lambda b: b.update(head="0" * 40)),
        False,
        "BINDING",
    ),
    "guard-pack": (
        _json_edit("source-guard.json", lambda b: b.update(source_pack_sha256="0" * 64)),
        False,
        "BINDING",
    ),
    "inputs-binding": (
        _json_edit("source-guard.json", lambda b: b["inputs"].update(binding_sha256="0" * 64)),
        False,
        "BINDING",
    ),
    "inputs-pack": (
        _json_edit("source-guard.json", lambda b: b["inputs"].update(source_pack_sha256="0" * 64)),
        False,
        "BINDING",
    ),
    "inputs-head": (
        _json_edit("source-guard.json", lambda b: b["inputs"].update(head="0" * 40)),
        False,
        "BINDING",
    ),
    "summary-case": (
        _json_edit("summary.json", lambda b: b.update(native_case="sbox-installed-role")),
        False,
        "EVIDENCE",
    ),
    "summary-accepted": (
        _json_edit("summary.json", lambda b: b.update(pytest_leg_accepted=True)),
        False,
        "EVIDENCE",
    ),
    "raw-log-bytes": (_log_edit([_observed_line(D856_CUSTODY) + " "]), False, "EVIDENCE"),
    "custody-key-mode": (
        _log_edit(_custody("sbgk.key", [1011, 1011, 416, 1, 32])),
        True,
        "CUSTODY_MISMATCH",
    ),
    "custody-key-owner": (
        _log_edit(_custody("sbgk.key", [1010, 1011, 384, 1, 32])),
        True,
        "CUSTODY_MISMATCH",
    ),
    "custody-identity-size": (
        _log_edit(_custody("sbgk.identity", [0, 0, 256, 1, 150, "ENCODED"])),
        True,
        "CUSTODY_MISMATCH",
    ),
    "custody-identity-differs": (
        _log_edit(_custody("sbgk.identity", [0, 0, 256, 1, 149, "DIFFERS"])),
        True,
        "CUSTODY_MISMATCH",
    ),
    "custody-bench-entry": (
        _log_edit(_custody("keys", [0, 0, 457, ["bench", "sbgk"]])),
        True,
        "CUSTODY_MISMATCH",
    ),
    "custody-temporary-entry": (
        _log_edit(_custody("sb", [0, 0, 493, [".keys.new", "keys", "trust"]])),
        True,
        "CUSTODY_MISMATCH",
    ),
    "custody-two-lines": (
        _log_edit([_observed_line(D856_CUSTODY), _observed_line(D856_CUSTODY)]),
        True,
        "EVIDENCE",
    ),
    "custody-absent": (_log_edit([]), True, "EVIDENCE"),
    "cleanup-log": (
        _write("root-role-cleanup.log", b"ROOT-ROLE-NAMESPACE-REMOVED\n"),
        False,
        "EVIDENCE",
    ),
    "extra-file": (_write("notes.txt", b"x\n"), False, "EVIDENCE"),
    "missing-file": (_remove("summary.json"), False, "EVIDENCE"),
}


@pytest.mark.parametrize("case", sorted(EVIDENCE_REFUSALS))
def test_each_wrong_evidence_field_refuses_before_any_router_contact(
    case: str,
    evidence: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    mutate, repin, word = EVIDENCE_REFUSALS[case]
    mutate(evidence)
    if repin:
        _pin_raw_log(monkeypatch, evidence)
    before = _snapshot(evidence)
    fake = _Trader(census=_census_answer())
    assert _main(evidence, fake, monkeypatch, "--phase", "census") == EXIT_INFRA
    assert fake.calls == []
    assert f"RETAINED {RUN}: {word} " in capsys.readouterr().out
    assert not (evidence.parent / gate._RETIRE_DIRECTORY).exists()
    assert _snapshot(evidence) == before


def test_the_evidence_directory_is_named_and_the_target_is_the_fixed_test_container(
    evidence: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    renamed = evidence.parent / "native-adv12-other-failure"
    evidence.rename(renamed)
    fake = _Trader(census=_census_answer())
    assert _main(renamed, fake, monkeypatch, "--phase", "census") == EXIT_INFRA
    assert fake.calls == []
    assert "EVIDENCE" in capsys.readouterr().out
    renamed.rename(evidence)
    elsewhere = _Trader(census=_census_answer())
    with pytest.raises(UsageError):  # The closed selector refuses it at construction already.
        RouterTarget("root@172.31.0.4", 22, "")
    link = RouterLink(_forged_target("root@172.31.0.4", 22), "ssh", "scp", elsewhere)
    monkeypatch.setattr(RouterLink, "default", classmethod(lambda _cls: link))
    assert gate.router_role_retire_main("census", RUN, evidence, None) == EXIT_INFRA
    assert elsewhere.calls == []
    assert "TARGET" in capsys.readouterr().out
    product = _Trader(census=_census_answer(), probe=(0, f"{gate.TARGET_MARKER}trader-vps 0\n"))
    assert _main(evidence, product, monkeypatch, "--phase", "census") == EXIT_INFRA
    assert product.kinds == ["probe"]
    assert not (evidence.parent / gate._RETIRE_DIRECTORY).exists()


def _row(census: dict[str, Any], path: str) -> dict[str, Any]:
    return dict(census["layout"][path])


def _stat_edit(path: str, index: int, value: int) -> Callable[[dict[str, Any]], None]:
    def edit(census: dict[str, Any]) -> None:
        census["layout"][path]["stat"][index] = value

    return edit


KEY = "adv12/data/sb/keys/sbgk/sbgk.key"
KEYS = "adv12/data/sb/keys/sbgk"
CENSUS_REFUSALS: dict[str, tuple[Callable[[dict[str, Any]], None], str]] = {
    "key-uid": (_stat_edit(KEY, 3, 1010), "CUSTODY_MISMATCH"),
    "key-gid": (_stat_edit(KEY, 4, 1010), "CUSTODY_MISMATCH"),
    "key-mode": (_stat_edit(KEY, 2, stat.S_IFREG | 0o640), "CUSTODY_MISMATCH"),
    "key-type": (_stat_edit(KEY, 2, stat.S_IFLNK | 0o600), "CUSTODY_MISMATCH"),
    "key-nlink": (_stat_edit(KEY, 5, 2), "CUSTODY_MISMATCH"),
    "key-size": (_stat_edit(KEY, 6, 31), "CUSTODY_MISMATCH"),
    "key-dev": (_stat_edit(KEY, 0, 28), "CUSTODY_MISMATCH"),
    "dir-mode": (_stat_edit(KEYS, 2, stat.S_IFDIR | 0o710), "CUSTODY_MISMATCH"),
    "dir-owner": (_stat_edit(KEYS, 4, 0), "CUSTODY_MISMATCH"),
    "root-mode": (_stat_edit("adv12", 2, stat.S_IFDIR | 0o711), "CUSTODY_MISMATCH"),
    "data-mode": (_stat_edit("adv12/data", 2, stat.S_IFDIR | 0o700), "CUSTODY_MISMATCH"),
    "dir-entries": (
        lambda c: c["layout"][KEYS].update(entries=["sbgk.key", "sbgk.key.new"]),
        "CUSTODY_MISMATCH",
    ),
    "file-entries": (lambda c: c["layout"][KEY].update(entries=[]), "CUSTODY_MISMATCH"),
    "extra-row": (
        lambda c: c["layout"].update({"adv12/data/si": _row(c, "adv12/data/sb")}),
        "CUSTODY_MISMATCH",
    ),
    "missing-row": (lambda c: c["layout"].pop("adv12/data/sb/trust"), "CUSTODY_MISMATCH"),
    "short-stat": (lambda c: c["layout"][KEY].update(stat=[27, 1]), "CUSTODY_MISMATCH"),
    "owner-live": (lambda c: c.update(owner="LIVE"), "OUTPUT"),
    "uids": (lambda c: c.update(uids="PRESENT"), "OUTPUT"),
    "prefixes": (lambda c: c.update(global_prefixes="PRESENT"), "OUTPUT"),
    "result": (lambda c: c.update(result="PRESENT"), "OUTPUT"),
    "binding": (lambda c: c.update(binding_sha256="0" * 64), "OUTPUT"),
    "creation": (lambda c: c.update(ino=27399924), "OUTPUT"),
    "marker-mode": (
        lambda c: c.update(marker=[27, 1, stat.S_IFREG | 0o644, 0, 0, 1, 97, 7, 8]),
        "OUTPUT",
    ),
    "marker-foreign-dev": (
        lambda c: c.update(marker=[28, 1, stat.S_IFREG | 0o444, 0, 0, 1, 97, 7, 8]),
        "OUTPUT",
    ),
    "data-acl-word": (lambda c: c["data"].update(acl_access=True), "OUTPUT"),
    "data-extra": (lambda c: c["data"].update(bytes="x"), "OUTPUT"),
    "groups": (lambda c: c.update(root_groups=[1, 0]), "OUTPUT"),
    "extra-field": (lambda c: c.update(approved=True), "OUTPUT"),
}


@pytest.mark.parametrize("case", sorted(CENSUS_REFUSALS))
def test_each_census_deviation_from_the_custody_line_is_refused(
    case: str,
    evidence: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    edit, word = CENSUS_REFUSALS[case]
    census = json.loads(_canonical(_census()))
    edit(census)
    fake = _Trader(census=_census_answer(census))
    assert _main(evidence, fake, monkeypatch, "--phase", "census") == EXIT_INFRA
    retire = evidence.parent / gate._RETIRE_DIRECTORY
    assert {path.name for path in retire.iterdir()} == {"census.log", "census-report.json"}
    report = _report(retire, "census-report.json")
    assert (report["verdict"], report["refusal"]) == ("RETAINED", word)
    assert report["phase1"]["census_sha256"] is None
    assert f"RETAINED {RUN}: {word} " in capsys.readouterr().out


def test_a_noncanonical_census_line_is_refused(
    evidence: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    spaced = json.dumps(_census(), sort_keys=True)
    fake = _Trader(census=(0, f"ROOT-ROLE-RETIRE-CENSUS {spaced}\n"))
    assert _main(evidence, fake, monkeypatch, "--phase", "census") == EXIT_INFRA
    report = _report(evidence.parent / gate._RETIRE_DIRECTORY, "census-report.json")
    assert report["refusal"] == "OUTPUT"


@pytest.mark.parametrize(
    ("answer", "word"),
    [
        ((1, "ROOT_ROLE_RETIRE_REFUSED:OWNER_LIVE\n"), "OWNER_LIVE"),
        ((1, "ROOT_ROLE_RETIRE_REFUSED:UID_LIVE\n"), "UID_LIVE"),
        ((1, "ROOT_ROLE_RETIRE_REFUSED:LAYOUT_GRAMMAR\n"), "LAYOUT_GRAMMAR"),
        ((1, "ROOT_ROLE_RETIRE_REFUSED:TIMER\n"), "TIMER"),
        ((1, "ROOT_ROLE_RETIRE_REFUSED:ADOPTED\n"), "OUTPUT"),
        ((1, "Traceback (most recent call last):\n"), "OUTPUT"),
    ],
)
def test_a_router_census_refusal_is_one_closed_word(
    answer: tuple[int, str], word: str, evidence: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    fake = _Trader(census=answer)
    assert _main(evidence, fake, monkeypatch, "--phase", "census") == EXIT_INFRA
    report = _report(evidence.parent / gate._RETIRE_DIRECTORY, "census-report.json")
    assert (report["verdict"], report["refusal"]) == ("RETAINED", word)
    assert report["retained"] == ["LAYOUT", "MARKER", "NAMESPACE"]


def test_retire_refuses_a_census_sha_root_did_not_ack_before_router_contact(
    evidence: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    digest = _record_census(evidence, monkeypatch)
    retire = evidence.parent / gate._RETIRE_DIRECTORY
    before = _snapshot(retire)
    capsys.readouterr()
    fake = _Trader()
    other = ("0" if digest[0] != "0" else "1") + digest[1:]
    assert _main(evidence, fake, monkeypatch, "--phase", "retire", "--census-sha256", other) == (
        EXIT_INFRA
    )
    assert fake.calls == []
    assert f"RETAINED {RUN}: CENSUS_CHANGED " in capsys.readouterr().out
    assert _snapshot(retire) == before


def test_retire_refuses_without_a_recorded_census(
    evidence: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    fake = _Trader()
    assert _main(evidence, fake, monkeypatch, "--phase", "retire", "--census-sha256", "e" * 64) == (
        EXIT_INFRA
    )
    assert fake.calls == []
    assert "RETIRE_DIR" in capsys.readouterr().out


def _changed_identity(field: str) -> Callable[[], dict[str, Any]]:
    def identity() -> dict[str, Any]:
        found = _identity()
        found[field] = ("0" if found[field][0] != "0" else "1") + found[field][1:]
        return found

    return identity


@pytest.mark.parametrize("field", ["head", "tree", "linux_gate_sha256", "program_sha256"])
def test_retire_refuses_a_recovery_source_other_than_the_census_one(
    field: str,
    evidence: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    digest = _record_census(evidence, monkeypatch)
    retire = evidence.parent / gate._RETIRE_DIRECTORY
    before = _snapshot(retire)
    capsys.readouterr()
    monkeypatch.setattr(gate, "_retire_source_identity", _changed_identity(field))
    fake = _Trader()
    assert _main(evidence, fake, monkeypatch, "--phase", "retire", "--census-sha256", digest) == (
        EXIT_INFRA
    )
    assert fake.calls == []
    assert f"RETAINED {RUN}: SOURCE_CHANGED " in capsys.readouterr().out
    assert _snapshot(retire) == before


def test_retire_refuses_a_changed_program_even_for_an_unchanged_census(
    evidence: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    digest = _record_census(evidence, monkeypatch)
    capsys.readouterr()
    monkeypatch.setattr(gate, "_ROOT_ROLE_RETIRE", gate._ROOT_ROLE_RETIRE + "\n# changed\n")
    fake = _Trader()
    assert _main(evidence, fake, monkeypatch, "--phase", "retire", "--census-sha256", digest) == (
        EXIT_INFRA
    )
    assert fake.calls == []
    assert f"RETAINED {RUN}: SOURCE_CHANGED " in capsys.readouterr().out


def test_retire_refuses_a_census_report_without_its_recovery_source(
    evidence: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    digest = _record_census(evidence, monkeypatch)
    path = evidence.parent / gate._RETIRE_DIRECTORY / "census-report.json"
    recorded = json.loads(path.read_text(encoding="utf-8"))
    del recorded["recovery_source"]["program_sha256"]
    path.write_text(json.dumps(recorded), encoding="utf-8")
    capsys.readouterr()
    fake = _Trader()
    assert _main(evidence, fake, monkeypatch, "--phase", "retire", "--census-sha256", digest) == (
        EXIT_INFRA
    )
    assert fake.calls == []
    assert f"RETAINED {RUN}: SOURCE_CHANGED " in capsys.readouterr().out


def _ack_raw(raw: bytes) -> Callable[[Path, str], None]:
    def write(evidence: Path, _digest: str) -> None:
        (evidence.parent / gate._RETIRE_DIRECTORY / gate._RETIRE_ACK).write_bytes(raw)

    return write


def _ack_fields(**fields: object) -> Callable[[Path, str], None]:
    def write(evidence: Path, digest: str) -> None:
        _ack(evidence, digest, **fields)

    return write


def _ack_without(name: str) -> Callable[[Path, str], None]:
    def write(evidence: Path, digest: str) -> None:
        path = _ack(evidence, digest)
        body = json.loads(path.read_text(encoding="utf-8"))
        del body[name]
        path.write_text(json.dumps(body), encoding="utf-8")

    return write


def _ack_directory(evidence: Path, _digest: str) -> None:
    (evidence.parent / gate._RETIRE_DIRECTORY / gate._RETIRE_ACK).mkdir()


def _no_ack(_evidence: Path, _digest: str) -> None:
    """Root has not written its record: the CLI hash alone is never an ACK."""


ACK_REFUSALS: dict[str, Callable[[Path, str], None]] = {
    "missing": _no_ack,
    "other-census": _ack_fields(census_sha256="0" * 64),
    "other-run": _ack_fields(run="L1--role-" + "d" * 32),
    "other-program": _ack_fields(program_sha256="0" * 64),
    "other-format": _ack_fields(format="linux-gate.role-retire-census-ack.v2"),
    "extra-field": _ack_fields(approved=True),
    "missing-census": _ack_without("census_sha256"),
    "missing-program": _ack_without("program_sha256"),
    "duplicate-key": _ack_raw(
        b'{"census_sha256":"x","census_sha256":"y","format":"f","program_sha256":"p","run":"r"}'
    ),
    "not-an-object": _ack_raw(b"[]"),
    "not-json": _ack_raw(b"ACK\n"),
    "oversize": _ack_raw(b" " * (gate._RETIRE_ACK_LIMIT + 1)),
    "directory": _ack_directory,
}


@pytest.mark.parametrize("case", sorted(ACK_REFUSALS))
def test_retire_refuses_without_roots_exact_ack_record_before_router_contact(
    case: str,
    evidence: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    digest = _record_census(evidence, monkeypatch, ack=False)
    ACK_REFUSALS[case](evidence, digest)
    retire = evidence.parent / gate._RETIRE_DIRECTORY
    names = {path.name for path in retire.iterdir()}
    capsys.readouterr()
    fake = _Trader()
    assert _main(evidence, fake, monkeypatch, "--phase", "retire", "--census-sha256", digest) == (
        EXIT_INFRA
    )
    assert fake.calls == []
    assert f"RETAINED {RUN}: ROOT_ACK " in capsys.readouterr().out
    assert {path.name for path in retire.iterdir()} == names


def test_retire_refuses_a_foreign_file_beside_the_census_and_the_ack(
    evidence: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    digest = _record_census(evidence, monkeypatch)
    (evidence.parent / gate._RETIRE_DIRECTORY / "notes.txt").write_bytes(b"x\n")
    capsys.readouterr()
    fake = _Trader()
    assert _main(evidence, fake, monkeypatch, "--phase", "retire", "--census-sha256", digest) == (
        EXIT_INFRA
    )
    assert fake.calls == []
    assert f"RETAINED {RUN}: RETIRE_DIR " in capsys.readouterr().out


def _retired(namespace: bytes) -> tuple[int, str]:
    done = {
        "format": "linux-gate.role-retired.v1",
        "removed": ORDER,
        "marker": "REMOVED",
        "namespace_census_sha256": hashlib.sha256(namespace).hexdigest(),
    }
    return 0, "ROOT-ROLE-RETIRED " + _canonical(done).decode("ascii") + "\n"


def test_retire_removes_the_census_rows_then_runs_the_unchanged_clean(
    evidence: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    digest = _record_census(evidence, monkeypatch)
    before = _snapshot(evidence)
    retire = evidence.parent / gate._RETIRE_DIRECTORY
    ack = (retire / gate._RETIRE_ACK).read_bytes()
    namespace = b'{"dev":27,"entries":{},"format":"linux-gate.role-namespace-census.v1"}'
    fake = _Trader(retire=_retired(namespace), clean=(0, "ROOT-ROLE-NAMESPACE-REMOVED\n"))
    fake.namespace = namespace
    code = _main(evidence, fake, monkeypatch, "--phase", "retire", "--census-sha256", digest)
    assert code == EXIT_GREEN
    assert fake.kinds == ["probe", "retire", "fetch", "probe", "clean"]
    assert fake.commands[0] == shlex.split(gate.root_role_retire_command("retire", digest))
    namespace_sha = hashlib.sha256(namespace).hexdigest()
    assert fake.commands[1] == shlex.split(
        gate.root_role_clean_command(RUN, 27, 27399923, namespace_sha)
    )
    assert {path.name for path in retire.iterdir()} == gate._RETIRE_CENSUS_FILES | {
        gate._RETIRE_ACK,
        "retire.log",
        "namespace-census.json",
        "root-role-cleanup.log",
        "retire-report.json",
    }
    assert (retire / gate._RETIRE_ACK).read_bytes() == ack
    report = _report(retire, "retire-report.json")
    assert report["phase"] == "retire"
    assert (report["verdict"], report["refusal"], report["retained"]) == ("RETIRED", None, [])
    assert report["root_census_ack_sha256"] == digest
    assert report["root_census_ack_record"] == {
        "name": gate._RETIRE_ACK,
        "sha256": hashlib.sha256(ack).hexdigest(),
    }
    assert report["phase2"] == {
        "exit": 0,
        "removed": ORDER,
        "layout": "ABSENT",
        "marker": "REMOVED",
        "namespace_census_sha256": namespace_sha,
    }
    assert report["clean"] == {"removed": True, "word": "ROOT-ROLE-NAMESPACE-REMOVED"}
    assert f"RETIRED {RUN}" in capsys.readouterr().out
    assert _snapshot(evidence) == before
    again = _Trader()
    assert _main(evidence, again, monkeypatch, "--phase", "retire", "--census-sha256", digest) == (
        EXIT_INFRA
    )
    assert again.calls == []


NAMESPACE_SHA = "f" * 64
UNTOUCHED = {"removed": [], "marker": "PRESENT", "namespace_census": "ABSENT"}
UNKNOWN = {"removed": ["UNKNOWN"], "marker": "UNKNOWN", "namespace_census": "UNKNOWN"}
EVERY = ["LAYOUT", "MARKER", "NAMESPACE"]


def _progress(
    removed: Sequence[str], marker: str, word: str, census: str = "ABSENT", *, before: str = ""
) -> tuple[int, str]:
    body = {"marker": marker, "namespace_census": census, "removed": list(removed)}
    line = _canonical(body).decode("ascii")
    return 1, f"{before}ROOT-ROLE-RETIRE-PROGRESS {line}\nROOT_ROLE_RETIRE_REFUSED:{word}\n"


def _seen(removed: Sequence[str], marker: str, census: str = "ABSENT") -> dict[str, Any]:
    return {"removed": list(removed), "marker": marker, "namespace_census": census}


RETIRE_REFUSALS: dict[str, tuple[tuple[int, str], str, dict[str, Any], list[str]]] = {
    "census-changed": (
        (1, "ROOT_ROLE_RETIRE_REFUSED:CENSUS_CHANGED\n"),
        "CENSUS_CHANGED",
        UNTOUCHED,
        EVERY,
    ),
    "owner-live": ((1, "ROOT_ROLE_RETIRE_REFUSED:OWNER_LIVE\n"), "OWNER_LIVE", UNTOUCHED, EVERY),
    "fd-retirement-untouched": (
        (1, "ROOT_ROLE_RETIRE_REFUSED:FD_RETIREMENT\n"),
        "FD_RETIREMENT",
        UNTOUCHED,
        EVERY,
    ),
    "first-row-then-fsync": (
        _progress(ORDER[:1], "PRESENT", "REMOVE_IDENTITY"),
        "REMOVE_IDENTITY",
        _seen(ORDER[:1], "PRESENT"),
        EVERY,
    ),
    "three-rows": (
        _progress(ORDER[:3], "PRESENT", "REMOVE_IDENTITY"),
        "REMOVE_IDENTITY",
        _seen(ORDER[:3], "PRESENT"),
        EVERY,
    ),
    "prefix": (
        _progress(ORDER, "PRESENT", "PREFIX_PRESENT"),
        "PREFIX_PRESENT",
        _seen(ORDER, "PRESENT"),
        ["MARKER", "NAMESPACE"],
    ),
    "namespace-foreign": (
        _progress(ORDER, "PRESENT", "NAMESPACE_FOREIGN"),
        "NAMESPACE_FOREIGN",
        _seen(ORDER, "PRESENT"),
        ["MARKER", "NAMESPACE"],
    ),
    "census-created": (
        _progress(ORDER, "PRESENT", "NAMESPACE_CENSUS", "CREATED"),
        "NAMESPACE_CENSUS",
        _seen(ORDER, "PRESENT", "CREATED"),
        ["MARKER", "NAMESPACE"],
    ),
    "timer-before-marker": (
        _progress(ORDER, "PRESENT", "TIMER", NAMESPACE_SHA),
        "TIMER",
        _seen(ORDER, "PRESENT", NAMESPACE_SHA),
        ["MARKER", "NAMESPACE"],
    ),
    "marker-then-fsync": (
        _progress(ORDER, "REMOVED", "MARKER_RETIREMENT", NAMESPACE_SHA),
        "MARKER_RETIREMENT",
        _seen(ORDER, "REMOVED", NAMESPACE_SHA),
        ["NAMESPACE"],
    ),
    "fd-retirement-after-success": (
        _progress(
            ORDER,
            "REMOVED",
            "FD_RETIREMENT",
            NAMESPACE_SHA,
            before=_retired(b"x")[1],
        ),
        "FD_RETIREMENT",
        _seen(ORDER, "REMOVED", NAMESPACE_SHA),
        ["NAMESPACE"],
    ),
    "foreign-row": (
        _progress(["adv12/data/si"], "PRESENT", "REMOVE_IDENTITY"),
        "REMOVE_IDENTITY",
        UNKNOWN,
        EVERY,
    ),
    "rows-out-of-order": (
        _progress(ORDER[1:2], "PRESENT", "REMOVE_IDENTITY"),
        "REMOVE_IDENTITY",
        UNKNOWN,
        EVERY,
    ),
    "marker-before-census": (
        _progress(ORDER, "REMOVED", "NAMESPACE_FOREIGN"),
        "NAMESPACE_FOREIGN",
        UNKNOWN,
        EVERY,
    ),
    "census-before-rows": (
        _progress(ORDER[:2], "PRESENT", "NAMESPACE_CENSUS", "CREATED"),
        "NAMESPACE_CENSUS",
        UNKNOWN,
        EVERY,
    ),
    "no-effect-line": (
        _progress([], "PRESENT", "TIMER"),
        "TIMER",
        UNKNOWN,
        EVERY,
    ),
    "two-lines": (
        (1, _progress(ORDER[:1], "PRESENT", "TIMER")[1] * 2),
        "OUTPUT",
        UNKNOWN,
        EVERY,
    ),
    "torn-line": (
        _progress(ORDER[:1], "PRESENT", "TIMER", before="ROOT-ROLE-RETIRE-PROG"),
        "TIMER",
        UNKNOWN,
        EVERY,
    ),
    "cut-transport": (
        (255, "Connection to 172.31.0.3 closed by remote host.\n"),
        "OUTPUT",
        UNKNOWN,
        EVERY,
    ),
    "unknown-word": ((1, "ROOT_ROLE_RETIRE_REFUSED:ADOPTED\n"), "OUTPUT", UNKNOWN, EVERY),
}


@pytest.mark.parametrize("case", sorted(RETIRE_REFUSALS))
def test_a_router_retire_refusal_keeps_what_remains_and_never_runs_clean(
    case: str, evidence: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    answer, word, seen, retained = RETIRE_REFUSALS[case]
    digest = _record_census(evidence, monkeypatch)
    fake = _Trader(retire=answer)
    code = _main(evidence, fake, monkeypatch, "--phase", "retire", "--census-sha256", digest)
    assert code == EXIT_INFRA
    assert fake.kinds == ["probe", "retire"]
    report = _report(evidence.parent / gate._RETIRE_DIRECTORY, "retire-report.json")
    assert (report["verdict"], report["refusal"], report["retained"]) == (
        "RETAINED",
        word,
        retained,
    )
    assert report["phase2"] == {"exit": answer[0], **seen}
    assert report["clean"] is None


def test_a_malformed_retired_line_keeps_everything_unknown(
    evidence: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    digest = _record_census(evidence, monkeypatch)
    done = {
        "format": "linux-gate.role-retired.v1",
        "removed": ORDER,
        "marker": "PRESENT",
        "namespace_census_sha256": NAMESPACE_SHA,
    }
    fake = _Trader(retire=(0, "ROOT-ROLE-RETIRED " + _canonical(done).decode("ascii") + "\n"))
    code = _main(evidence, fake, monkeypatch, "--phase", "retire", "--census-sha256", digest)
    assert code == EXIT_INFRA
    report = _report(evidence.parent / gate._RETIRE_DIRECTORY, "retire-report.json")
    assert (report["refusal"], report["retained"]) == ("OUTPUT", ["UNKNOWN"])
    assert report["phase2"] == {"exit": 0, **UNKNOWN}
    assert fake.kinds == ["probe", "retire"]


@pytest.mark.parametrize("failure", ["fetch-code", "fetch-bytes", "clean"])
def test_a_fetch_or_clean_failure_after_retirement_keeps_the_namespace(
    failure: str, evidence: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    digest = _record_census(evidence, monkeypatch)
    namespace = b'{"entries":{}}'
    fake = _Trader(
        retire=_retired(namespace),
        fetch=(1, "") if failure == "fetch-code" else (0, ""),
        clean=(1, "ROOT_ROLE_CLEANUP_UNCONFIRMED\n"),
    )
    fake.namespace = namespace + (b" " if failure == "fetch-bytes" else b"")
    code = _main(evidence, fake, monkeypatch, "--phase", "retire", "--census-sha256", digest)
    assert code == EXIT_INFRA
    report = _report(evidence.parent / gate._RETIRE_DIRECTORY, "retire-report.json")
    word = "CLEAN" if failure == "clean" else "FETCH"
    assert (report["verdict"], report["refusal"], report["retained"]) == (
        "RETAINED",
        word,
        ["NAMESPACE"],
    )
    assert report["phase2"]["marker"] == "REMOVED"
    assert fake.kinds[-1] == ("clean" if failure == "clean" else "fetch")


@pytest.mark.parametrize("port", [2222, 23, 0, True])
def test_the_retirement_refuses_any_port_but_22_before_contact(
    evidence: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    port: int,
) -> None:
    """Root OPEN1: the literal .3 host on another port, or a bool port, never reaches SSH."""
    before = _snapshot(evidence)
    elsewhere = _Trader(census=_census_answer())
    with pytest.raises(UsageError):  # The closed selector refuses it at construction already.
        RouterTarget("root@172.31.0.3", port, "")
    link = RouterLink(_forged_target("root@172.31.0.3", port), "ssh", "scp", elsewhere)
    monkeypatch.setattr(RouterLink, "default", classmethod(lambda _cls: link))
    assert gate.router_role_retire_main("census", RUN, evidence, None) == EXIT_INFRA
    assert elsewhere.calls == []  # no probe, no copy, no remote command
    assert "TARGET" in capsys.readouterr().out
    assert not (evidence.parent / gate._RETIRE_DIRECTORY).exists()
    assert _snapshot(evidence) == before


def test_the_retirement_port_control_admits_only_the_literal_target(
    evidence: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The positive control: the literal .3 on the int 22 passes the link check to the probe."""
    fake = _Trader(census=_census_answer())
    link = RouterLink(RouterTarget("root@172.31.0.3", 22, ""), "ssh", "scp", fake)
    monkeypatch.setattr(RouterLink, "default", classmethod(lambda _cls: link))
    gate.router_role_retire_main("census", RUN, evidence, None)
    assert fake.kinds[:1] == ["probe"]  # contact starts with the target check, nothing before it


def test_linux_gate_retire_pins_its_subject_constants() -> None:
    assert EXIT_GREEN == 0
    assert EXIT_INFRA == 3
    assert control.METADATA_PREFIX == "/run/trader-sbox-channel"
    assert control.ROLE_PREFIXES == (
        "/usr/local/lib/trader-vps",
        "/opt/wheels",
        "/opt/bootstrap",
        "/opt/sbox-bootstrap",
        "/run/sbox-local",
        "/run/trader-image-control",
    )
    assert gate.ROOT_ROLE_RUNS == "/scratch/linux-gate-installed-role"
    assert gate.ROUTER_PYTHON == "/usr/local/bin/python3.14"
    assert gate.ROUTER_SYSTEM_PATH == "/usr/local/bin:/usr/local/sbin:/usr/sbin:/usr/bin:/sbin:/bin"
    assert gate.TARGET_MARKER == "LINUX-GATE-TARGET "
    assert (
        frozenset(
            {
                1010,
                1011,
                1012,
                1013,
                1201,
                1202,
                1203,
                1204,
                1205,
                1206,
                1210,
                1221,
                1222,
                1223,
                1224,
                1225,
                1226,
            }
        )
        == control.ADV12_UIDS
    )
