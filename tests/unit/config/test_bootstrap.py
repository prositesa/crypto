"""``bootstrap.toml``: the one configuration file (DEPLOYMENT_DESKTOP.md section 6, DP-05).

The Linux port (task L5, 2026-10-15) replaced the Windows path and port rules: the directories are
absolute POSIX paths in canonical spelling, compared exactly and never in ``/home/trader``; the
port is judged against the kernel's ephemeral range read from /proc. The Windows tests left with
their code; each property has its Linux test here (drive letters, UNC and extended prefixes ->
absolute and canonical spelling; device names, 8.3 aliases and trailing dots -> NUL, control
characters, NAME_MAX and dot segments; MAX_PATH -> PATH_MAX; the sync-folder rule -> the AI home
rule; netsh excluded ranges -> ip_local_port_range and ip_local_reserved_ports).
"""

import json
import os
import re
import subprocess
import sys
import unicodedata
from pathlib import Path, PurePosixPath

import pytest
from hypothesis import given
from hypothesis import strategies as st

from tests.conftest import PROJECT_ROOT
from tests.unit.config.support import VALID_PATHS, bootstrap_text
from trader.config import ConfigError, IssueKind, load_bootstrap, parse_bootstrap
from trader.config.bootstrap import (
    DASHBOARD_PORT_MAX,
    DASHBOARD_PORT_MIN,
    HARNESS_HOME,
    IPC_SOCKET_NAME,
    LOCAL_PORT_RANGE_PATH,
    LONGEST_FILE_NAME_CHARS,
    MAX_BOOTSTRAP_BYTES,
    MAX_DIRECTORY_BYTES,
    NAME_MAX,
    PATH_MAX,
    RESERVED_PORTS_PATH,
    SUN_PATH_MAX,
    TCP_PORT_MAX,
    BootstrapConfig,
    DashboardSection,
    EphemeralPorts,
    IpcSection,
    PathsSection,
    ReleaseSection,
    ServiceSection,
    check_directory,
    is_within,
    parse_local_port_range,
    parse_reserved_ports,
    read_ephemeral_ports,
    refuse_ephemeral_port,
)
from trader.config.secret_scan import MAX_TREE_DEPTH
from trader.config.vocab import IpcKind


def refused(text: str) -> ConfigError:
    with pytest.raises(ConfigError) as caught:
        parse_bootstrap(text)
    return caught.value


def with_data_dir(value: str) -> str:
    return bootstrap_text(paths={**VALID_PATHS, "data_dir": value})


# --- a valid file -----------------------------------------------------------------------------
def test_a_valid_file_is_parsed() -> None:
    config = parse_bootstrap(bootstrap_text())
    assert config.paths.data_dir == VALID_PATHS["data_dir"]
    assert config.dashboard.port == 8765
    assert config.ipc.kind is IpcKind.UNIX_SOCKET
    assert config.release.current == "0.0.0.dev0"
    assert config.data_path() == Path(VALID_PATHS["data_dir"])


def test_the_schema_holds_paths_port_ipc_kind_and_release_and_nothing_else() -> None:
    """DP section 6: no secret, no key, no limit, no trading setting."""
    assert set(BootstrapConfig.model_fields) == {"paths", "dashboard", "ipc", "release", "service"}
    assert set(PathsSection.model_fields) == {"data_dir", "backups_dir", "logs_dir", "run_dir"}
    assert set(DashboardSection.model_fields) == {"port", "host"}
    assert set(IpcSection.model_fields) == {"kind", "socket_path", "allowed_peer_uids"}
    assert set(ServiceSection.model_fields) == {"shutdown_timeout_s"}
    assert set(ReleaseSection.model_fields) == {"current"}


def test_both_ipc_kinds_are_accepted() -> None:
    for kind in ("unix_socket", "loopback_tcp"):
        assert parse_bootstrap(bootstrap_text(kind=f'"{kind}"')).ipc.kind.value == kind


def test_the_unix_socket_lives_in_the_run_directory() -> None:
    """Plan L5: "[ipc] kind unix_socket takes a path under run_dir" (run_dir/core.sock, L8)."""
    config = parse_bootstrap(bootstrap_text(kind='"unix_socket"'))
    assert IPC_SOCKET_NAME == "core.sock"
    assert config.ipc_socket_path() == Path(VALID_PATHS["run_dir"]) / "core.sock"
    assert parse_bootstrap(bootstrap_text(kind='"loopback_tcp"')).ipc_socket_path() is None


def test_the_validated_object_is_frozen() -> None:
    config = parse_bootstrap(bootstrap_text())
    with pytest.raises(ValueError, match="frozen"):
        config.dashboard.port = 1


# --- required keys (REQUIRED_NO_DEFAULT) --------------------------------------------------------
REQUIRED = [
    "paths.data_dir",
    "paths.backups_dir",
    "paths.logs_dir",
    "paths.run_dir",
    "dashboard.port",
    "ipc.kind",
    "release.current",
]


@pytest.mark.parametrize("dotted", REQUIRED)
def test_a_missing_required_key_refuses_the_start(dotted: str) -> None:
    table, name = dotted.split(".")
    text = "\n".join(
        line for line in bootstrap_text().splitlines() if not re.match(rf"^{name}\s*=", line)
    )
    error = refused(text)
    assert error.kinds == {IssueKind.MISSING_REQUIRED}
    assert [issue.key for issue in error.issues] == [f"{table}.{name}"]


def test_a_missing_table_is_reported_by_its_name() -> None:
    error = refused("")
    assert {issue.key for issue in error.issues} == {"paths", "dashboard", "ipc", "release"}
    assert error.kinds == {IssueKind.MISSING_REQUIRED}


def test_all_missing_keys_are_reported_together() -> None:
    error = refused("[paths]\n[dashboard]\n[ipc]\n[release]\n")
    assert {issue.key for issue in error.issues} == set(REQUIRED)


# --- unknown keys and tables ----------------------------------------------------------------
@pytest.mark.parametrize(
    "extra",
    [
        '[dashboard.extra]\nhost = "0.0.0.0"\n',
        '[secrets]\napi_key = "x"\n',
        "[risk]\nmax_leverage = 3\n",
        "[trading]\nenabled = true\n",
        "[paths.extra]\nx = 1\n",
    ],
)
def test_an_unknown_table_refuses_the_start(extra: str) -> None:
    error = refused(bootstrap_text() + extra)
    assert error.kinds == {IssueKind.UNKNOWN_KEY}


@pytest.mark.parametrize("line", ['mode = "LIVE"', "live_authorized = true", 'secret = "x"'])
def test_an_unknown_top_level_key_refuses_the_start(line: str) -> None:
    error = refused(line + "\n" + bootstrap_text())
    assert error.kinds == {IssueKind.UNKNOWN_KEY}
    assert [issue.key for issue in error.issues] == [line.split(" = ", 1)[0]]


@pytest.mark.parametrize(
    ("table", "key"),
    [("paths", "tmp_dir"), ("dashboard", "bind_address"), ("ipc", "token"), ("release", "channel")],
)
def test_an_extra_key_in_a_known_table_is_unknown(table: str, key: str) -> None:
    text = bootstrap_text().replace(f"[{table}]\n", f'[{table}]\n{key} = "x"\n')
    error = refused(text)
    assert error.kinds == {IssueKind.UNKNOWN_KEY}
    assert [issue.key for issue in error.issues] == [f"{table}.{key}"]


# --- types are strict: no coercion ---------------------------------------------------------------
@pytest.mark.parametrize("port", ['"8765"', "8765.0", "true", "[8765]", "1e4"])
def test_a_port_that_is_not_an_integer_refuses_the_start(port: str) -> None:
    assert refused(bootstrap_text(port=port)).kinds == {IssueKind.WRONG_TYPE}


def test_a_hex_integer_is_still_an_integer_and_nothing_else_is_guessed() -> None:
    assert parse_bootstrap(bootstrap_text(port="0x2B8D")).dashboard.port == 0x2B8D


@pytest.mark.parametrize(
    "port",
    [
        str(DASHBOARD_PORT_MIN - 1),
        "0",
        "80",
        "-1",
        str(DASHBOARD_PORT_MAX + 1),
        "99999999999999999999",
    ],
)
def test_a_port_outside_the_user_range_refuses_the_start(port: str) -> None:
    assert refused(bootstrap_text(port=port)).kinds == {IssueKind.INVALID_VALUE}


@pytest.mark.parametrize("port", [str(DASHBOARD_PORT_MIN), "8765", str(DASHBOARD_PORT_MAX)])
def test_the_port_range_includes_both_ends(port: str) -> None:
    assert parse_bootstrap(bootstrap_text(port=port)).dashboard.port == int(port)


def test_the_port_range_is_the_rfc_6335_user_range() -> None:
    assert (DASHBOARD_PORT_MIN, DASHBOARD_PORT_MAX) == (1024, 49151)


@pytest.mark.parametrize("port", ["49152", "50000", "52000", "65535"])
def test_the_dynamic_port_range_is_refused(port: str) -> None:
    """SWSC-11: 49152-65535 is the IANA dynamic range (RFC 6335); a fixed dashboard port must not
    sit in it. The kernel's own ephemeral range is judged against /proc (section below)."""
    error = refused(bootstrap_text(port=port))
    assert error.kinds == {IssueKind.INVALID_VALUE}
    assert [issue.key for issue in error.issues] == ["dashboard.port"]


@pytest.mark.parametrize(
    "kind", ['"tcp"', '"UNIX_SOCKET"', '"unix_socket "', '""', "1", "true", '"named_pipe"']
)
def test_an_unknown_ipc_kind_refuses_the_start(kind: str) -> None:
    """The Windows named pipe is gone with Windows (Linux port, task L5)."""
    assert refused(bootstrap_text(kind=kind)).kinds <= {
        IssueKind.INVALID_VALUE,
        IssueKind.WRONG_TYPE,
    }


@pytest.mark.parametrize(
    "release",
    ['"../releases"', '"a/b"', '"a\\\\b"', '""', '".hidden"', '"v 1"', "1", '"' + "1." * 32 + '1"'],
)
def test_a_release_pointer_must_be_a_plain_version_label(release: str) -> None:
    assert refused(bootstrap_text(release=release)).kinds <= {
        IssueKind.INVALID_VALUE,
        IssueKind.WRONG_TYPE,
    }


@pytest.mark.parametrize(
    "release",
    ['"0.0.0.dev0"', '"1.2.3"', '"2026.10.9+rc1"', '"v1"', '"' + "1." * 31 + '11"', '"console"'],
)
def test_a_plain_version_label_is_accepted(release: str) -> None:
    assert parse_bootstrap(bootstrap_text(release=release)).release.current == release.strip('"')


@pytest.mark.parametrize("release", ["..", ".", "/", "a/..", "-1", "_x", "a\\u0000b"])
def test_a_release_label_is_one_safe_path_segment(release: str) -> None:
    """SWSC-11: the label becomes ``releases/<label>/``: never a parent, a separator or a NUL."""
    error = refused(bootstrap_text(release=f'"{release}"'))
    assert error.kinds == {IssueKind.INVALID_VALUE}
    assert [issue.key for issue in error.issues] == ["release.current"]


@pytest.mark.parametrize("release", ["con", "NUL", "com1", "1.", "a..", "v1.2."])
def test_a_label_windows_refused_is_a_plain_directory_name_on_linux(release: str) -> None:
    """Device names and trailing dots were Windows rules; on Linux each is its own name."""
    assert parse_bootstrap(bootstrap_text(release=f'"{release}"')).release.current == release


# --- directories ---------------------------------------------------------------------------------
def path_of_length(length: int) -> str:
    """A plausible absolute directory of exactly ``length`` bytes (short ASCII segments)."""
    base = "/data" + "/dir" * ((length - 5) // 4)
    return base + "x" * (length - len(base))


def filler(length: int) -> str:
    """``length`` ASCII characters without a 40-character alphanumeric run, which the secret scan
    would refuse first (EB-11): short words joined by '-'."""
    return ("abc-" * length)[:length]


GOOD_DIRECTORIES = [
    "/data/state",
    "/srv/trader/state",
    "/data/trader data/with space",
    "/data/\u0645\u062d\u0645\u062f/state",  # an Arabic directory name
    "/data/con/state",  # a Windows device name is an ordinary name here
    "/data/state.",  # so is a trailing dot
    "/data/PROGRA~1",  # and an 8.3-looking name
    "/data/a:b",
    "/data/" + filler(NAME_MAX),
    "/data/" + "\u0645" * (NAME_MAX // 2),  # 254 bytes in 127 characters
    "/home/trader2/data",  # a prefix of /home/trader is not in it
    "/home/Trader/data",  # another name: the comparison is case-sensitive
    "/srv/home/trader/data",
]


@pytest.mark.parametrize("path", GOOD_DIRECTORIES)
def test_an_absolute_canonical_directory_is_accepted(path: str) -> None:
    assert parse_bootstrap(with_data_dir(path)).paths.data_dir == path


BAD_DIRECTORIES = [
    ("", "empty"),
    (" ", "whitespace"),
    (" /data/state", "leading space"),
    ("/data/state ", "trailing space"),
    ("data", "relative"),
    ("./data", "relative"),
    ("../data", "relative"),
    ("~/data", "relative home"),
    ("C:/trader/data", "a Windows drive path"),
    ("\\\\\\\\server\\\\share\\\\data", "a UNC path"),
    ("/data\\\\state", "a backslash"),
    ("/", "the root directory"),
    ("//data/state", "a leading doubled slash"),
    ("//server/share/data", "a network-looking doubled slash"),
    ("/data//state", "a doubled slash"),
    ("/data/state/", "a trailing slash"),
    ("/data/../state", "dot-dot"),
    ("/data/..", "dot-dot at the end"),
    ("/data/./state", "dot"),
    ("/data/.", "dot at the end"),
    ("/data/a\\u0000b", "NUL"),
    ("/data/a\\u0007b", "a C0 control character"),
    ("/data/a\\u007fb", "DEL"),
    ("/data/a\\u0085b", "a C1 control character"),
    ("/data/a\\nb", "a line feed"),
    ("/data/" + filler(NAME_MAX + 1), "a segment longer than NAME_MAX"),
    ("/data/" + "\u0645" * (NAME_MAX // 2 + 1), "256 bytes in 128 characters"),
    (path_of_length(MAX_DIRECTORY_BYTES + 1), "too long"),
    (HARNESS_HOME, "the home of the AI tools"),
    ("/home/trader/data", "inside the home of the AI tools"),
    ("/home/trader/.local/share/trader", "deep inside the home of the AI tools"),
]


@pytest.mark.parametrize(("path", "why"), BAD_DIRECTORIES, ids=[why for _, why in BAD_DIRECTORIES])
def test_an_unsafe_directory_refuses_the_start(path: str, why: str) -> None:
    error = refused(with_data_dir(path))
    assert IssueKind.INVALID_VALUE in error.kinds, why
    assert [i.key for i in error.issues if i.kind is IssueKind.INVALID_VALUE] == ["paths.data_dir"]


def test_a_refusal_never_echoes_the_directory() -> None:
    for path in ("/data/SENTINEL..x/..", "relative/SENTINEL", "/home/trader/SENTINEL"):
        assert "SENTINEL" not in str(refused(with_data_dir(path)))


def test_a_lone_surrogate_is_refused_without_a_crash_or_an_echo() -> None:
    with pytest.raises(ValueError, match="lone surrogate") as caught:
        check_directory("/data/\ud800")
    assert "\ud800" not in str(caught.value)


@pytest.mark.parametrize("field", ["data_dir", "backups_dir", "logs_dir", "run_dir"])
@pytest.mark.parametrize("path", [HARNESS_HOME, "/home/trader/x", "/home/trader/a/b/c"])
def test_no_directory_of_the_program_may_lie_in_the_home_of_the_ai_tools(
    field: str, path: str
) -> None:
    """Plan L5: data, backups (and the vault later) never under /home/trader, which the AI tools
    can write. Logs and run files too: a writer there could forge a log line, the heartbeat or the
    control socket. This rule replaced the Windows sync-folder rule."""
    error = refused(bootstrap_text(paths={**VALID_PATHS, field: path}))
    assert error.kinds == {IssueKind.INVALID_VALUE}
    assert [issue.key for issue in error.issues] == [f"paths.{field}"]
    assert "home of the account that runs the AI tools" in str(error)


def test_the_home_of_the_ai_tools_is_the_one_of_the_plan() -> None:
    assert HARNESS_HOME == "/home/trader"


def test_the_longest_accepted_directory_leaves_room_for_a_file_name_and_the_nul() -> None:
    directory = path_of_length(MAX_DIRECTORY_BYTES)
    assert len(directory.encode("utf-8")) == MAX_DIRECTORY_BYTES
    assert parse_bootstrap(with_data_dir(directory)).paths.data_dir == directory
    # separator, the longest file name the program writes there, and the terminating NUL
    assert len(directory) + 1 + LONGEST_FILE_NAME_CHARS + 1 <= PATH_MAX


def test_the_path_limits_are_the_kernel_values_the_store_uses() -> None:
    """<linux/limits.h> in two homes: config does not import the Store, so this test ties them."""
    from trader.store import constants  # noqa: PLC0415 - keeps a Store change local to this test

    assert (PATH_MAX, NAME_MAX) == (constants.PATH_MAX, constants.NAME_MAX) == (4096, 255)


# --- the canonical spelling: PurePosixPath is the oracle ------------------------------------------
PATH_CHARACTERS = st.sampled_from(
    ["/", "/", "a", "b", ".", " ", "\\", "\x00", "\x1f", "\x7f", "\u0085", "\u0645", "~", "-"]
)


def is_canonical_absolute(text: str) -> bool:
    """The oracle: what ``PurePosixPath`` itself would spell the same way, absolute, without a
    parent segment, a backslash, a control character or padding, and not the root."""
    if text != text.strip() or "\\" in text:
        return False
    if any(unicodedata.category(char) == "Cc" for char in text):
        return False
    path = PurePosixPath(text)
    return (
        path.is_absolute()
        and str(path) == text
        and not text.startswith("//")
        and ".." not in path.parts
        and text != "/"
    )


@given(st.text(PATH_CHARACTERS, max_size=14))
def test_a_directory_is_accepted_exactly_when_it_is_canonical_and_absolute(text: str) -> None:
    try:
        check_directory(text)
    except ValueError:
        accepted = False
    else:
        accepted = True
    assert accepted is is_canonical_absolute(text)


def test_the_oracle_itself_can_fail() -> None:
    """The property above is not vacuous: the oracle refuses each spelling the module refuses."""
    for text in ("/a/", "/a//b", "//a", "/a/./b", "/a/../b", "a", "/", " /a", "/a\\b", "/a\x00"):
        assert not is_canonical_absolute(text), text
        with pytest.raises(ValueError, match=r"\S"):  # every refusal says which rule failed
            check_directory(text)
    for text in ("/a", "/a/b", "/a b/c", "/.a", "/a..", "/\u0645"):
        assert is_canonical_absolute(text), text
        assert check_directory(text) == text


@given(st.text(PATH_CHARACTERS, max_size=10), st.text(PATH_CHARACTERS, max_size=10))
def test_within_is_the_segment_wise_prefix(one: str, two: str) -> None:
    if not (is_canonical_absolute(one) and is_canonical_absolute(two)):
        return
    expected = one == two or one.startswith(two + "/")
    assert is_within(one, two) is expected


# --- the four directories are siblings --------------------------------------------------------
@pytest.mark.parametrize(
    ("first", "second"),
    [
        ("data_dir", "backups_dir"),
        ("data_dir", "logs_dir"),
        ("data_dir", "run_dir"),
        ("backups_dir", "logs_dir"),
        ("backups_dir", "run_dir"),
        ("logs_dir", "run_dir"),
    ],
)
def test_two_equal_directories_refuse_the_start(first: str, second: str) -> None:
    paths = {**VALID_PATHS, second: VALID_PATHS[first]}
    error = refused(bootstrap_text(paths=paths))
    assert error.kinds == {IssueKind.CONTRADICTION}


def test_names_that_differ_only_in_case_are_two_directories() -> None:
    """The kernel compares names exactly: ``/data/State`` is not ``/data/state``."""
    paths = {**VALID_PATHS, "logs_dir": VALID_PATHS["data_dir"].upper()}
    assert parse_bootstrap(bootstrap_text(paths=paths)).paths.logs_dir == "/DATA/STATE"


@pytest.mark.parametrize(("outer", "inner"), [("backups_dir", "data_dir"), ("logs_dir", "run_dir")])
def test_a_directory_inside_another_refuses_the_start(outer: str, inner: str) -> None:
    paths = {**VALID_PATHS, inner: VALID_PATHS[outer] + "/sub"}
    assert refused(bootstrap_text(paths=paths)).kinds == {IssueKind.CONTRADICTION}


def test_a_name_that_extends_another_is_a_sibling_not_a_child() -> None:
    paths = {**VALID_PATHS, "backups_dir": VALID_PATHS["data_dir"] + "2"}
    assert parse_bootstrap(bootstrap_text(paths=paths)).paths.backups_dir == "/data/state2"


def test_a_second_spelling_cannot_hide_an_overlap() -> None:
    """SWSC-11: ``/data/state/`` or ``/data//state`` would be the data directory again; the
    canonical-spelling rule refuses them before the overlap rule runs."""
    for spelling in ("/data/state/", "/data//state", "/data/./state", "/data/run/../state"):
        error = refused(bootstrap_text(paths={**VALID_PATHS, "logs_dir": spelling}))
        assert error.kinds == {IssueKind.INVALID_VALUE}


def test_sibling_directories_are_the_layout() -> None:
    parents = {PurePosixPath(value).parent for value in VALID_PATHS.values()}
    assert len(parents) == 1


# --- the Unix socket fits sun_path ------------------------------------------------------------
def run_dir_of_length(length: int) -> str:
    """A run directory of exactly ``length`` bytes that overlaps none of VALID_PATHS."""
    base = "/run/trader/"
    return base + filler(length - len(base))


def test_the_longest_run_directory_still_fits_the_socket_path() -> None:
    longest = SUN_PATH_MAX - 1 - len("/" + IPC_SOCKET_NAME)  # 97: the socket path is 107 bytes
    run_dir = run_dir_of_length(longest)
    config = parse_bootstrap(bootstrap_text(paths={**VALID_PATHS, "run_dir": run_dir}))
    socket = config.ipc_socket_path()
    assert socket is not None
    assert len(str(socket).encode("utf-8")) == SUN_PATH_MAX - 1


def test_a_run_directory_too_long_for_the_socket_refuses_the_start() -> None:
    """unix(7): 108 bytes of sun_path, NUL included; bind() would fail later and less clearly."""
    run_dir = run_dir_of_length(SUN_PATH_MAX - len("/" + IPC_SOCKET_NAME))
    error = refused(bootstrap_text(paths={**VALID_PATHS, "run_dir": run_dir}))
    assert error.kinds == {IssueKind.CONTRADICTION}
    assert [issue.key for issue in error.issues] == ["paths.run_dir"]
    assert "sun_path" in str(error)


def test_the_socket_bound_does_not_apply_to_loopback_tcp() -> None:
    run_dir = run_dir_of_length(SUN_PATH_MAX)
    text = bootstrap_text(paths={**VALID_PATHS, "run_dir": run_dir}, kind='"loopback_tcp"')
    assert parse_bootstrap(text).paths.run_dir == run_dir


# --- secrets never enter the file ----------------------------------------------------------------
@pytest.mark.parametrize(
    "secret", ["A" * 64, "-----BEGIN PRIVATE KEY-----", "Bearer abcdefgh12345678", "api_key=abc"]
)
def test_a_secret_looking_string_anywhere_refuses_the_start_and_is_not_echoed(secret: str) -> None:
    for text in (
        bootstrap_text(release=f'"{secret}"'),
        bootstrap_text(extra=f'[x]\ny = "{secret}"\n'),
        with_data_dir(f"/data/{secret}"),
    ):
        error = refused(text)
        assert IssueKind.CREDENTIAL_SHAPED in error.kinds
        assert secret not in str(error)


SECRET_NAMES = [
    "A" * 64,
    "sk-" + "a" * 30,
    "api_key=abc",
    "Bearer abcdefgh12345678",
    "a1" * 32,
]


@pytest.mark.parametrize("secret", SECRET_NAMES)
@pytest.mark.parametrize("table", ["paths", "dashboard", "release"])
def test_a_secret_looking_key_name_is_refused_and_is_not_echoed(table: str, secret: str) -> None:
    """F8: a pasted API key used as a TOML key name must not land in the log."""
    text = bootstrap_text().replace(f"[{table}]\n", f'[{table}]\n"{secret}" = "x"\n')
    error = refused(text)
    assert error.kinds == {IssueKind.CREDENTIAL_SHAPED}
    assert [issue.key for issue in error.issues] == [f"{table}.***"]
    assert secret not in str(error)
    assert secret not in repr(error.issues)


def test_a_secret_looking_top_level_key_and_table_name_are_not_echoed() -> None:
    secret = "B" * 64
    for extra in (f'"{secret}" = 1\n', f'["{secret}"]\nx = 1\n', f'[x."{secret}"]\ny = 1\n'):
        error = refused(
            bootstrap_text() + extra if extra.startswith("[") else extra + bootstrap_text()
        )
        assert IssueKind.CREDENTIAL_SHAPED in error.kinds
        assert secret not in str(error)


def test_the_value_under_a_secret_looking_key_is_reported_under_a_redacted_name() -> None:
    secret = "C" * 64
    text = bootstrap_text(extra=f'[x]\n"{secret}" = "{secret}"\n')
    error = refused(text)
    assert {issue.key for issue in error.issues} == {"x.***"}
    assert secret not in str(error)


def test_an_ordinary_unknown_key_name_stays_readable() -> None:
    """Only a name that looks like a secret is hidden: a typo must stay findable."""
    text = bootstrap_text().replace("[paths]\n", "[paths]\ndata_dirr = 1\n")
    error = refused(text)
    assert [issue.key for issue in error.issues] == ["paths.data_dirr"]


# --- depth: the scan is iterative and bounded -------------------------------------------------
def nested_tables(depth: int) -> str:
    """``[x]`` holding ``depth`` further tables: one dotted key line, no recursion in tomllib."""
    return "[x]\n" + ".".join(["a"] * depth) + " = 1\n"


def test_a_table_nested_at_the_limit_is_scanned_and_one_level_deeper_is_refused() -> None:
    # The innermost table of nested_tables(n) sits n containers below the root.
    within = refused(bootstrap_text(extra=nested_tables(MAX_TREE_DEPTH - 1)))
    assert within.kinds == {IssueKind.UNKNOWN_KEY}  # only the unknown table [x] is reported
    beyond = refused(bootstrap_text(extra=nested_tables(MAX_TREE_DEPTH)))
    assert IssueKind.PARSE in beyond.kinds
    assert "more deeply" in str(beyond)


@pytest.mark.parametrize("depth", [100, 900, 990, 5000, 30000])
def test_a_hostile_nesting_depth_is_a_config_error_never_a_recursion_error(depth: int) -> None:
    for text in (nested_tables(depth), "a = " + "[" * depth + "]" * depth + "\n"):
        error = refused(text)
        assert error.kinds <= {IssueKind.PARSE, IssueKind.UNKNOWN_KEY}


# --- the port against the kernel's ephemeral range (ip(7), /proc) ------------------------------
KERNEL_RANGE = "32768\t60999\n"  # the Linux default, exactly as the kernel prints it
DEFAULT_PORTS = EphemeralPorts(local_range=(32768, 60999), reserved=())


def test_the_two_proc_files_are_the_ones_of_ip_7() -> None:
    assert LOCAL_PORT_RANGE_PATH == "/proc/sys/net/ipv4/ip_local_port_range"
    assert RESERVED_PORTS_PATH == "/proc/sys/net/ipv4/ip_local_reserved_ports"


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        (KERNEL_RANGE, (32768, 60999)),
        ("32768 60999", (32768, 60999)),
        ("  1024 \t 65535 \n", (1024, 65535)),
        ("40000\t40000\n", (40000, 40000)),
    ],
)
def test_the_local_port_range_is_read_as_the_kernel_prints_it(
    text: str, expected: tuple[int, int]
) -> None:
    assert parse_local_port_range(text) == expected


@pytest.mark.parametrize(
    "text",
    [
        "",
        "\n",
        "32768\n",
        "60999\t32768\n",  # backwards
        "1 70000\n",  # above the largest TCP port
        "a b\n",
        "1 2 3\n",
        "-1 5\n",
        "32768\t60999\n\n",
        "0x10 20\n",
        "\u0661\u0662 13\n",  # Arabic-Indic digits are not the kernel's
        "The requested operation requires elevation.",
    ],
)
def test_text_that_is_not_the_range_is_refused_not_read_as_no_range(text: str) -> None:
    with pytest.raises(ConfigError) as caught:
        parse_local_port_range(text)
    assert caught.value.kinds == {IssueKind.PARSE}


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("\n", ()),
        ("", ()),
        ("8443\n", ((8443, 8443),)),
        ("8080,9000-9100\n", ((8080, 8080), (9000, 9100))),
        ("40000-40000", ((40000, 40000),)),
    ],
)
def test_the_reserved_ports_are_read_as_the_kernel_prints_them(
    text: str, expected: tuple[tuple[int, int], ...]
) -> None:
    assert parse_reserved_ports(text) == expected


@pytest.mark.parametrize(
    "text",
    ["8443,\n", ",8443\n", "9100-9000\n", "70000\n", "a\n", "8443 9000\n", "1-2-3\n", "80, 90\n"],
)
def test_text_that_is_not_a_port_list_is_refused(text: str) -> None:
    with pytest.raises(ConfigError) as caught:
        parse_reserved_ports(text)
    assert caught.value.kinds == {IssueKind.PARSE}


def test_both_files_are_read_through_the_injected_reader() -> None:
    texts = {LOCAL_PORT_RANGE_PATH: KERNEL_RANGE, RESERVED_PORTS_PATH: "8443,40000-40010\n"}
    asked: list[str] = []

    def reader(path: str) -> str:
        asked.append(path)
        return texts[path]

    ports = read_ephemeral_ports(reader)
    assert asked == [LOCAL_PORT_RANGE_PATH, RESERVED_PORTS_PATH]
    assert ports == EphemeralPorts((32768, 60999), ((8443, 8443), (40000, 40010)))


@pytest.mark.parametrize("failure", [FileNotFoundError, PermissionError, OSError])
def test_a_file_that_cannot_be_read_is_unreadable_never_no_range(
    failure: type[OSError],
) -> None:
    def reader(path: str) -> str:
        raise failure(f"secret-looking detail of {path}")

    with pytest.raises(ConfigError) as caught:
        read_ephemeral_ports(reader)
    assert caught.value.kinds == {IssueKind.UNREADABLE}
    assert LOCAL_PORT_RANGE_PATH in str(caught.value)
    assert failure.__name__ in str(caught.value)
    assert "secret-looking" not in str(caught.value)


def test_the_running_kernel_is_read_and_parsed() -> None:
    """The real /proc of the Linux runner (and of the router): the parser reads what the kernel
    prints, so the preflight's reader is one line."""
    ports = read_ephemeral_ports(lambda path: Path(path).read_text(encoding="utf-8"))
    low, high = ports.local_range
    assert 1 <= low <= high <= TCP_PORT_MAX


@pytest.mark.parametrize("port", [32768, 40000, 60999, 49151])
def test_a_port_the_kernel_hands_out_is_refused_without_naming_it(port: int) -> None:
    with pytest.raises(ConfigError) as caught:
        refuse_ephemeral_port(port, DEFAULT_PORTS)
    assert caught.value.kinds == {IssueKind.INVALID_VALUE}
    assert [issue.key for issue in caught.value.issues] == ["dashboard.port"]
    assert str(port) not in str(caught.value)


@pytest.mark.parametrize("port", [1024, 8443, 8765, 32767, 61000])
def test_a_port_outside_the_ephemeral_range_passes(port: int) -> None:
    refuse_ephemeral_port(port, DEFAULT_PORTS)


def test_a_reserved_port_inside_the_range_passes_and_its_neighbour_does_not() -> None:
    ports = EphemeralPorts(local_range=(32768, 60999), reserved=((40000, 40000), (41000, 41010)))
    for port in (40000, 41000, 41005, 41010):
        refuse_ephemeral_port(port, ports)
    for port in (39999, 40001, 40999, 41011):
        with pytest.raises(ConfigError):
            refuse_ephemeral_port(port, ports)


@given(
    st.integers(min_value=DASHBOARD_PORT_MIN, max_value=DASHBOARD_PORT_MAX),
    st.tuples(st.integers(1, TCP_PORT_MAX), st.integers(1, TCP_PORT_MAX)),
    st.lists(st.tuples(st.integers(0, TCP_PORT_MAX), st.integers(0, TCP_PORT_MAX)), max_size=6),
)
def test_a_port_is_refused_exactly_when_the_kernel_may_hand_it_out(
    port: int, local: tuple[int, int], pairs: list[tuple[int, int]]
) -> None:
    reserved = tuple((min(pair), max(pair)) for pair in pairs)
    ports = EphemeralPorts(local_range=(min(local), max(local)), reserved=reserved)
    inside = min(local) <= port <= max(local)
    kept = any(low <= port <= high for low, high in reserved)
    try:
        refuse_ephemeral_port(port, ports)
    except ConfigError:
        assert inside
        assert not kept
    else:
        assert not inside or kept


# --- TOML has no implicit typing (the "YAML decision") --------------------------------------------
def test_an_unquoted_no_is_a_syntax_error_not_false() -> None:
    error = refused(bootstrap_text(extra="enabled = NO\n"))
    assert error.kinds == {IssueKind.PARSE}


@pytest.mark.parametrize(
    "literal", ["13:00:00", "2026-10-09", "2026-10-09T13:00:00Z", "07:32:00.5"]
)
def test_toml_date_and_time_values_are_refused_not_converted(literal: str) -> None:
    error = refused(bootstrap_text(extra=f"[x]\nwhen = {literal}\n"))
    assert IssueKind.WRONG_TYPE in error.kinds
    assert "quote the text" in str(error)


def test_a_quoted_time_is_text_and_is_judged_by_the_rule_of_its_key() -> None:
    """``"13:00"`` is the string it looks like; a release label may not contain a colon."""
    assert refused(bootstrap_text(release='"13:00"')).kinds == {IssueKind.INVALID_VALUE}


def test_nan_and_inf_floats_are_refused() -> None:
    for literal in ("nan", "inf", "-inf"):
        error = refused(bootstrap_text(extra=f"[x]\nn = {literal}\n"))
        assert IssueKind.WRONG_TYPE in error.kinds


@pytest.mark.parametrize(
    "text",
    [
        "[paths]\nx = 1\nx = 2\n",  # duplicate key
        "[paths]\n[paths]\n",  # duplicate table
        "[a\nb = 1\n",
        "= = =",
        "\x00",
        "a = '''",
    ],
)
def test_invalid_toml_refuses_the_start(text: str) -> None:
    assert refused(text).kinds == {IssueKind.PARSE}


def test_a_toml_syntax_error_does_not_echo_the_text() -> None:
    sentinel = "SENTINEL-VALUE-77"
    for text in (f'x = "{sentinel}" junk', f"[{sentinel}\n", f"{sentinel} = = 1"):
        assert sentinel not in str(refused(text))


def test_very_deep_nesting_is_refused_not_a_crash() -> None:
    assert refused("a = " + "[" * 5000 + "]" * 5000).kinds == {IssueKind.PARSE}


def test_a_text_above_the_size_bound_is_refused() -> None:
    assert refused("#" * (MAX_BOOTSTRAP_BYTES + 1)).kinds == {IssueKind.PARSE}


# --- the file on disk ---------------------------------------------------------------------------
def write(path: Path, data: bytes) -> Path:
    path.write_bytes(data)
    return path


def test_a_valid_file_is_loaded(tmp_path: Path) -> None:
    config = load_bootstrap(write(tmp_path / "bootstrap.toml", bootstrap_text().encode("utf-8")))
    assert config.dashboard.port == 8765


def test_a_utf8_byte_order_mark_is_accepted(tmp_path: Path) -> None:
    data = b"\xef\xbb\xbf" + bootstrap_text().encode("utf-8")
    assert load_bootstrap(write(tmp_path / "b.toml", data)).dashboard.port == 8765


def test_a_missing_file_refuses_the_start(tmp_path: Path) -> None:
    with pytest.raises(ConfigError) as caught:
        load_bootstrap(tmp_path / "absent.toml")
    assert caught.value.kinds == {IssueKind.UNREADABLE}


def test_a_directory_is_not_a_bootstrap_file(tmp_path: Path) -> None:
    with pytest.raises(ConfigError) as caught:
        load_bootstrap(tmp_path)
    assert caught.value.kinds == {IssueKind.UNREADABLE}


def test_an_oversized_file_is_refused_before_it_is_read(tmp_path: Path) -> None:
    path = write(tmp_path / "big.toml", b"#" * (MAX_BOOTSTRAP_BYTES + 1))
    with pytest.raises(ConfigError) as caught:
        load_bootstrap(path)
    assert caught.value.kinds == {IssueKind.UNREADABLE}


def test_an_empty_file_is_refused_with_every_required_table_named(tmp_path: Path) -> None:
    with pytest.raises(ConfigError) as caught:
        load_bootstrap(write(tmp_path / "e.toml", b""))
    assert caught.value.kinds == {IssueKind.MISSING_REQUIRED}


@pytest.mark.parametrize(
    "data",
    [
        "\u0645\u062d\u0645\u062f".encode("cp1256"),  # Arabic in a legacy single-byte code page
        bootstrap_text().encode("utf-16"),
        b"\xff\xfe\x00",
        b"x = '\xc3\x28'",
    ],
    ids=["cp1256", "utf-16", "binary", "bad-utf8"],
)
def test_a_file_that_is_not_utf8_refuses_the_start(tmp_path: Path, data: bytes) -> None:
    with pytest.raises(ConfigError) as caught:
        load_bootstrap(write(tmp_path / "x.toml", data))
    assert caught.value.kinds == {IssueKind.PARSE}


# --- encoding is explicit: the result must not depend on the locale ----------------------------
ARABIC_NAME = "\u0645\u062d\u0645\u062f"
CHILD = (
    "import json, locale, sys\n"
    "from pathlib import Path\n"
    "from trader.config import load_bootstrap\n"
    "config = load_bootstrap(Path(sys.argv[1]))\n"
    "print(json.dumps({'data_dir': config.paths.data_dir,\n"
    "                  'utf8_mode': sys.flags.utf8_mode,\n"
    "                  'locale': locale.getpreferredencoding(False)}))\n"
)


@pytest.mark.parametrize("utf8_flag", ["0", "1"])
def test_loading_gives_the_same_result_in_and_out_of_utf8_mode(
    tmp_path: Path, utf8_flag: str
) -> None:
    """``python -X utf8=0`` uses the locale's encoding for open() defaults: ASCII under leg A of
    the Linux gate (``LC_ALL=C``)."""
    data_dir = f"/data/{ARABIC_NAME}/state"
    path = write(tmp_path / "bootstrap.toml", with_data_dir(data_dir).encode("utf-8"))
    env = {
        name: value
        for name, value in os.environ.items()
        if name not in {"PYTHONUTF8", "PYTHONIOENCODING", "PYTHONPATH"}
    }
    done = subprocess.run(
        [sys.executable, "-X", f"utf8={utf8_flag}", "-c", CHILD, str(path)],
        capture_output=True,
        text=True,
        encoding="ascii",  # the child prints ASCII-only JSON
        errors="replace",
        check=False,
        cwd=PROJECT_ROOT,
        env=env,
    )
    assert done.returncode == 0, done.stderr
    result = json.loads(done.stdout)
    assert result["utf8_mode"] == int(utf8_flag)
    assert result["data_dir"] == data_dir


# --- the shipped example file and the schema agree ----------------------------------------------
def example_keys() -> dict[str, set[str]]:
    """``# key = value`` lines of ``bootstrap.example.toml`` grouped by their ``[table]``."""
    found: dict[str, set[str]] = {}
    table = ""
    text = (PROJECT_ROOT / "bootstrap.example.toml").read_text(encoding="utf-8")
    for line in text.splitlines():
        header = re.match(r"^\[(\w+)\]\s*$", line)
        if header:
            table = header.group(1)
            found.setdefault(table, set())
            continue
        commented = re.match(r"^#\s*(\w+)\s*=", line)
        if commented and table:
            found[table].add(commented.group(1))
    return found


def test_the_example_file_names_exactly_the_keys_of_the_schema() -> None:
    """The legacy example is exact for required fields; L8 optional additions stay pinned."""
    expected = {
        "paths": set(PathsSection.model_fields),
        "dashboard": set(DashboardSection.model_fields),
        "ipc": set(IpcSection.model_fields) - {"socket_path", "allowed_peer_uids"},
        "release": set(ReleaseSection.model_fields),
    }
    assert example_keys() == expected
    assert set(IpcSection.model_fields) - example_keys()["ipc"] == {
        "socket_path",
        "allowed_peer_uids",
    }
    assert set(ServiceSection.model_fields) == {"shutdown_timeout_s"}
    assert not BootstrapConfig.model_fields["service"].is_required()


def test_the_example_file_as_shipped_is_not_a_valid_configuration() -> None:
    """Every value is commented out on purpose: the image chooses them."""
    with pytest.raises(ConfigError) as caught:
        load_bootstrap(PROJECT_ROOT / "bootstrap.example.toml")
    assert caught.value.kinds == {IssueKind.MISSING_REQUIRED}
    assert {i.key for i in caught.value.issues} == set(REQUIRED)


def test_the_example_file_names_both_ipc_kinds_and_no_windows_path() -> None:
    text = (PROJECT_ROOT / "bootstrap.example.toml").read_text(encoding="utf-8")
    assert {kind.value for kind in IpcKind} <= set(re.findall(r"[a-z_]+", text))
    for windows in ("%LOCALAPPDATA%", "named pipe", "Credential Manager", "releases\\"):
        assert windows not in text


def test_an_os_error_while_reading_refuses_the_start(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    path = write(tmp_path / "bootstrap.toml", bootstrap_text().encode("utf-8"))

    def refuse(_self: Path) -> bytes:
        raise PermissionError("denied")

    monkeypatch.setattr(Path, "read_bytes", refuse)
    with pytest.raises(ConfigError) as caught:
        load_bootstrap(path)
    assert caught.value.kinds == {IssueKind.UNREADABLE}
    assert "PermissionError" in str(caught.value)


@pytest.mark.parametrize("host", ["127.0.0.1", "172.31.0.2"])
def test_linux_dashboard_host_is_a_declared_local_endpoint(host: str) -> None:
    text = bootstrap_text().replace("[dashboard]\n", f'[dashboard]\nhost = "{host}"\n')
    config = parse_bootstrap(text)
    assert type(config.dashboard.host) is str
    assert config.dashboard.host == host
    assert config.dashboard.port == 8765


def test_legacy_dashboard_without_host_keeps_its_loopback_endpoint() -> None:
    assert parse_bootstrap(bootstrap_text()).dashboard.host == "127.0.0.1"


@pytest.mark.parametrize(
    "host",
    [
        "0.0.0.0",  # noqa: S104 - negative wildcard fixture; the parser must reject it
        "::",
        "::1",
        "127.0.0.2",
        "172.31.0.3",
        "8.8.8.8",
        "localhost",
        "172.31.0.2:8443",
        " 172.31.0.2",
    ],
)
def test_dashboard_host_never_expands_to_a_wildcard_or_foreign_endpoint(host: str) -> None:
    text = bootstrap_text().replace("[dashboard]\n", f"[dashboard]\nhost = {json.dumps(host)}\n")
    error = refused(text)
    assert [issue.key for issue in error.issues] == ["dashboard.host"]
    assert error.kinds == {IssueKind.INVALID_VALUE}


@pytest.mark.parametrize("value", ["true", "8765", "1.0", '["172.31.0.2"]'])
def test_dashboard_host_refuses_coercion_before_start(value: str) -> None:
    error = refused(bootstrap_text().replace("[dashboard]\n", f"[dashboard]\nhost = {value}\n"))
    assert [issue.key for issue in error.issues] == ["dashboard.host"]
    assert error.kinds == {IssueKind.WRONG_TYPE}
