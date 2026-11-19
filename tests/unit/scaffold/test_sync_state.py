"""The three-way sync of the project (scripts/sync_state.py, task SYNC of 2026-10-17).

Hermetic: a bare "origin" repository in a temporary directory and two or three clones ("laptop",
"cloud", "third"), each with its own home directory and SYNC_MACHINE; the git identity comes from
the environment (GIT_CONFIG_GLOBAL points at a file of this test, GIT_CONFIG_NOSYSTEM=1). Real
git runs every git path; ssh, scp, schtasks and tasklist are always faked through the injected
runner, so nothing leaves the machine. Fake secrets are assembled at run time, so no literal that
looks like a key exists in this file.
"""

import contextlib
import ctypes
import errno
import hashlib
import io
import json
import os
import shutil
import stat
import subprocess
import sys
import threading
from collections.abc import Callable, Iterator, Mapping, Sequence
from dataclasses import dataclass, field, replace
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest
from scripts import sync_state as sync
from scripts.sync_state import (
    CONFLICT_MARK,
    EXIT_FAILED,
    EXIT_OK,
    EXIT_USAGE,
    HOOK_MAX_LINES,
    HOOK_REMINDER,
    MAX_FILE_BYTES,
    MAX_LOCAL_DELETIONS,
    MODE_EXEC,
    MODE_FILE,
    Act,
    Context,
    Done,
    Host,
    LockBusyError,
    Version,
    blocked_paths,
    conflict_name,
    content_reason,
    decide,
    inventory_command,
    name_reason,
    parse_manifest,
    parse_sha256sum,
    quote_argv,
    run_process,
    scrub,
    windows_name_problem,
)

from tests.conftest import PROJECT_ROOT

GIT = shutil.which("git")
TIMEOUT_S = 60
SCRIPT = PROJECT_ROOT / "scripts" / "sync_state.py"
HOOK_SCRIPT = PROJECT_ROOT / "scripts" / "sync_hook.sh"
FAKE_TOOLS = frozenset({"ssh", "scp", "schtasks", "tasklist", "cmd"})


def _tool(program: str) -> str:
    """The tool a child runs: ``ssh`` both for ``ssh`` and for a full path to ``ssh.exe``."""
    return Path(program).name.lower().removesuffix(".exe")


pytestmark = pytest.mark.skipif(GIT is None, reason="git is needed for the sync tests")


def fake(*parts: str) -> str:
    """A fake secret assembled at run time (no key-like literal in the source)."""
    return "".join(parts)


FAKE_SECRETS = {
    "private key": fake("-----BEGIN ", "OPENSSH PRIVATE", " KEY-----\nabc\n"),
    "wireguard key": fake("[Interface]\nPrivate", "Key = ", "A" * 43, "=\n"),
    "github token": fake("gh", "p_", "a" * 36),
    "anthropic key": fake("sk-", "ant-", "b" * 24),
    "openai key": fake("sk-", "proj-", "c" * 32),
    "aws key": fake("AK", "IA", "A" * 16),
    "google key": fake("AI", "za", "d" * 35),
    "slack token": fake("xo", "xb-", "1" * 12),
}
RISK_INSTRUMENT_PACKET = "risk-instrument-windows-a4e4e1b2931b4585b6f956d0dac62570"
RISK_INSTRUMENT_SCHEMA = "risk-instrument-source-test-readiness-v1"


# --- the scaffolding ------------------------------------------------------------------------------
def git(cwd: Path, *args: str, env: Mapping[str, str], check: bool = True) -> str:
    """Run git for the test's own setup and checks."""
    assert GIT is not None
    done = subprocess.run(
        [GIT, "-C", str(cwd), *args],
        capture_output=True,
        env=dict(env),
        check=False,
        timeout=TIMEOUT_S,
    )
    if check and done.returncode != 0:
        raise AssertionError(done.stderr.decode("utf-8", "replace"))
    return done.stdout.decode("utf-8", "surrogateescape").strip()


@dataclass
class FakeRunner:
    """Real git (and Python), scripted ssh/scp/schtasks/tasklist, every call recorded."""

    answers: Callable[[Sequence[str]], Done] = field(default=lambda _argv: Done(255, b"", b"no"))
    before: Callable[[Sequence[str]], None] | None = None
    # Answers a call itself instead of running it (None: run it).
    instead: Callable[[Sequence[str]], Done | None] | None = None
    calls: list[list[str]] = field(default_factory=list)
    timeouts: list[float] = field(default_factory=list)

    def __call__(
        self,
        argv: Sequence[str],
        *,
        cwd: Path | None = None,
        env: Mapping[str, str] | None = None,
        stdin: bytes | None = None,
        timeout: float = sync.QUICK_TIMEOUT_S,
    ) -> Done:
        self.calls.append(list(argv))
        self.timeouts.append(timeout)
        if self.before is not None:
            self.before(argv)
        if self.instead is not None:
            answer = self.instead(argv)
            if answer is not None:
                return answer
        if _tool(argv[0]) in FAKE_TOOLS:
            return self.answers(argv)
        return run_process(argv, cwd=cwd, env=env, stdin=stdin, timeout=timeout)

    def tool_calls(self, tool: str) -> list[list[str]]:
        """The recorded calls of one faked tool."""
        return [call for call in self.calls if _tool(call[0]) == tool]


@dataclass
class Machine:
    """One clone of origin with its own home and machine name."""

    name: str
    path: Path
    home: Path
    env: dict[str, str]
    runner: FakeRunner = field(default_factory=FakeRunner)

    def run(self, *argv: str, system: str = "Linux", **host: object) -> tuple[int, str]:
        """main() for this machine; returns the exit status and what it printed."""
        out = io.StringIO()
        options = Host(runner=self.runner, environ=self.env, home=self.home, system=system, **host)  # type: ignore[arg-type]
        with contextlib.redirect_stdout(out):
            code = sync.main([*argv, "--repo", str(self.path)], options)
        return code, out.getvalue()

    def sync(self, *extra: str) -> str:
        """One sync that must complete (exit 0)."""
        code, text = self.run("sync", *extra)
        assert code == EXIT_OK, text
        return text

    def git(self, *args: str, check: bool = True) -> str:
        """git in this clone."""
        return git(self.path, *args, env=self.env, check=check)

    def cache(self, relative: str) -> Path:
        """A file below .cache/."""
        return self.path / ".cache" / relative

    def write(self, relative: str, data: bytes | str) -> Path:
        """Write a file below the clone (parents created)."""
        target = self.path / relative
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(data.encode("utf-8") if isinstance(data, str) else data)
        return target

    def commit(self, relative: str, text: str, message: str) -> str:
        """Commit one file and return the new HEAD."""
        self.write(relative, text)
        self.git("add", "--", relative)
        self.git("commit", "-q", "-m", message)
        return self.git("rev-parse", "HEAD")

    @property
    def state_dir(self) -> Path:
        """The clone's sync-state directory."""
        return self.path / ".git" / "sync-state"

    def machine_doc(self) -> dict[str, Any]:
        """machines/<name>.json as origin holds it."""
        text = self.git("show", f"origin/sync-state:machines/{self.name}.json")
        document = json.loads(text)
        assert isinstance(document, dict)
        return document


@dataclass
class World:
    """origin and its clones."""

    root: Path
    env: dict[str, str]
    origin: Path

    def clone(self, name: str) -> Machine:
        """A new clone with its own home and SYNC_MACHINE."""
        path = self.root / name
        git(self.root, "clone", "-q", str(self.origin), str(path), env=self.env)
        home = self.root / f"home-{name}"
        home.mkdir()
        return Machine(name, path, home, {**self.env, "SYNC_MACHINE": name})

    def state_files(self) -> dict[str, bytes]:
        """Every path of origin's sync-state with its bytes."""
        # Paths go through the module's own git readers (stdin, bytes): a non-ASCII path cannot
        # be a command-line argument under the ASCII locale of leg A.
        origin = sync.Git(self.origin, run_process, self.env)
        tree = sync.list_tree(origin, origin.rev("sync-state"))
        blobs = sync.read_blobs(origin, sorted({entry.sha for entry in tree.values()}))
        return {path: blobs[entry.sha] for path, entry in tree.items()}

    def all_object_bytes(self) -> bytes:
        """Every object of origin (to prove that a secret never arrived)."""
        return subprocess.run(
            [str(GIT), "-C", str(self.origin), "cat-file", "--batch-all-objects", "--batch"],
            capture_output=True,
            env=self.env,
            check=True,
            timeout=TIMEOUT_S,
        ).stdout


@pytest.fixture
def world(tmp_path: Path) -> World:
    """A bare origin with one commit on main that ignores .cache/ and _wf/."""
    config = tmp_path / "gitconfig"
    config.write_text(
        "[user]\n\tname = Sync Test\n\temail = sync@test.invalid\n[init]\n\tdefaultBranch = main\n",
        encoding="utf-8",
    )
    env = {key: value for key, value in os.environ.items() if not key.startswith(("GIT_", "SYNC_"))}
    env |= {
        "GIT_CONFIG_GLOBAL": str(config),
        "GIT_CONFIG_NOSYSTEM": "1",
        "GIT_AUTHOR_NAME": "Sync Test",
        "GIT_AUTHOR_EMAIL": "sync@test.invalid",
        "GIT_COMMITTER_NAME": "Sync Test",
        "GIT_COMMITTER_EMAIL": "sync@test.invalid",
        "HOME": str(tmp_path / "home-git"),
    }
    origin = tmp_path / "origin.git"
    git(tmp_path, "init", "-q", "--bare", "-b", "main", str(origin), env=env)
    seed = tmp_path / "seed"
    git(tmp_path, "init", "-q", "-b", "main", str(seed), env=env)
    (seed / ".gitignore").write_text(".cache/\n_wf/\n*.log\n", encoding="utf-8")
    (seed / "a.txt").write_text("base\n", encoding="utf-8")
    git(seed, "add", "-A", env=env)
    git(seed, "commit", "-q", "-m", "init", env=env)
    git(seed, "push", "-q", str(origin), "main", env=env)
    return World(tmp_path, env, origin)


@pytest.fixture
def live_pid() -> Iterator[int]:
    """The pid of a live child process: a lock holder that is not this process."""
    child = subprocess.Popen(
        [sys.executable, "-c", "import sys; sys.stdin.read()"], stdin=subprocess.PIPE
    )
    try:
        yield child.pid
    finally:
        child.communicate(b"", timeout=TIMEOUT_S)


def snapshot(root: Path) -> dict[str, bytes]:
    """Every file of the working tree (not .git, not the mirrored .cache), with its bytes."""
    found: dict[str, bytes] = {}
    for directory, subdirectories, files in root.walk():
        subdirectories[:] = [name for name in subdirectories if name not in {".git", ".cache"}]
        for name in files:
            path = directory / name
            found[path.relative_to(root).as_posix()] = path.read_bytes()
    return found


# --- the pure parts -------------------------------------------------------------------------------
V0, V1, V2 = (
    Version(MODE_FILE, "0" * 40),
    Version(MODE_FILE, "1" * 40),
    Version(MODE_FILE, "2" * 40),
)


@pytest.mark.parametrize(
    ("local", "remote", "base", "on_disk", "expected"),
    [
        (V1, V1, V0, False, Act.SAME),
        (V0, V1, V0, False, Act.DOWN),
        (None, V1, None, False, Act.DOWN),
        (V0, None, V0, False, Act.TRASH),
        (V1, V0, V0, False, Act.UP),
        (V1, None, None, False, Act.UP),
        (None, V0, V0, False, Act.DROP),
        (None, V0, V0, True, Act.KEEP),
        (None, V1, None, True, Act.KEEP),
        (V1, V2, V0, False, Act.CONFLICT),
        (V1, V2, None, False, Act.CONFLICT),
        (V1, None, V0, False, Act.RESURRECT),
        (None, V1, V0, False, Act.DOWN),
        (None, None, V0, False, Act.SAME),
    ],
)
def test_the_three_way_decision_table(
    local: Version | None,
    remote: Version | None,
    base: Version | None,
    on_disk: bool,
    expected: Act,
) -> None:
    assert decide(local, remote, base, on_disk=on_disk) is expected


def test_a_filtered_local_file_is_never_overwritten_nor_deleted() -> None:
    """Whatever the state says, a present-but-not-taken file is kept (KEEP)."""
    for remote in (V1, None):
        for base in (V0, V1, None):
            assert decide(None, remote, base, on_disk=True) is Act.KEEP


def test_conflict_copy_names() -> None:
    sha = "abcdef0123456789" * 3
    assert conflict_name("cache/a/notes.md", sha) == "cache/a/notes.sync-conflict-abcdef01.md"
    assert conflict_name("wf/Makefile", sha) == "wf/Makefile.sync-conflict-abcdef01"
    assert conflict_name("cache/.hidden", sha) == "cache/.hidden.sync-conflict-abcdef01"


@pytest.mark.parametrize(
    "name",
    [
        ".env", ".env.local", "prod.env", "server.pem", "X.KEY", "id_rsa", "id_ed25519.pub",
        "credentials.json", "auth.json", "token_x.json", "a.token", "b.secret", "w.keystore",
        "my_secret.txt", "binance_api_key.yaml", "api-key.ini", "apikey.cfg", "password.csv",
        "passwd.conf", "credential.yml", "token.toml", "tokens.txt", "bootstrap.toml", "k.p12",
    ],
)  # fmt: skip
def test_secret_names_are_refused(name: str) -> None:
    assert name_reason(name) == "secret name"


@pytest.mark.parametrize(
    "name", ["secret_scan.py", "SECRET_HANDLING.md", "notes.txt", "tape.jsonl", "keys.md"]
)
def test_source_names_that_look_sensitive_are_taken(name: str) -> None:
    assert name_reason(name) is None


@pytest.mark.parametrize("name", ["a.zip", "B.WHL", "c.db-wal", "d.pyc", "e.tar", "f.SQLITE3"])
def test_excluded_suffixes_ignore_case(name: str) -> None:
    assert name_reason(name) == "excluded suffix"


def test_transcripts_are_refused_only_in_the_memory_folder() -> None:
    assert name_reason("t.jsonl", memory=True) == "transcript (.jsonl)"
    assert name_reason("t.jsonl") is None


@pytest.mark.parametrize("name", [".git", ".GIT", "git~1", "GIT~12", "a:b", "a\\b"])
def test_unsafe_file_and_directory_names_are_skipped(name: str) -> None:
    assert name_reason(name) == "unsafe name"
    # A ".git" directory keeps its older reason; every other unsafe directory name is skipped too.
    expected = "excluded directory" if name.lower() == ".git" else "unsafe name"
    assert sync.dir_reason(name, top_of_cache=False) == expected


def test_a_copied_worktree_does_not_stop_the_state_round(world: World) -> None:
    laptop, cloud = world.clone("laptop"), world.clone("cloud")
    laptop.write(".cache/copy/.git", "gitdir: C:/elsewhere/.git/worktrees/x\n")
    laptop.write(".cache/copy/git~1/inside.txt", "x")
    laptop.write(".cache/copy/kept.txt", "kept\n")
    laptop.sync()
    assert "cache/copy/kept.txt" in world.state_files()
    assert not [path for path in world.state_files() if ".git" in path or "git~" in path]
    skipped = {item["path"]: item["reason"] for item in laptop.machine_doc()["skipped"]}
    assert skipped["cache/copy/.git"] == "unsafe name"
    assert skipped["cache/copy/git~1/"] == "unsafe name"
    cloud.sync()
    assert (cloud.path / ".cache" / "copy" / "kept.txt").read_text(encoding="utf-8") == "kept\n"


def test_an_unsafe_path_left_in_the_base_is_dropped_without_touching_the_file(
    world: World,
) -> None:
    """2026-10-29: an older filter took a copied worktree's ".git" file into base.json (git kept
    it out of the state); every later round then failed with "refused an unsafe state path"."""
    laptop = world.clone("laptop")
    laptop.write(".cache/copy/kept.txt", "kept\n")
    laptop.sync()
    pointer = laptop.write(".cache/copy/.git", "gitdir: C:/elsewhere/.git/worktrees/x\n")
    base_path = laptop.state_dir / "base.json"
    document = json.loads(base_path.read_text(encoding="utf-8"))
    document["entries"]["cache/copy/.git"] = document["entries"]["cache/copy/kept.txt"]
    base_path.write_text(json.dumps(document), encoding="utf-8")
    assert "conflicts 0" in laptop.sync()
    assert "cache/copy/.git" not in json.loads(base_path.read_text(encoding="utf-8"))["entries"]
    assert pointer.read_text(encoding="utf-8") == "gitdir: C:/elsewhere/.git/worktrees/x\n"
    assert "cache/copy/kept.txt" in world.state_files()


@pytest.mark.parametrize(("label", "text"), sorted(FAKE_SECRETS.items()))
def test_every_content_pattern_is_found(label: str, text: str) -> None:
    assert (
        content_reason(b"before\n" + text.encode() + b"\nafter\n") == f"possible secret ({label})"
    )


def test_content_patterns_spare_ordinary_text_and_binary() -> None:
    assert content_reason(b"sk-short and AKIA too short, github_pat_x\n") is None
    assert content_reason(bytes(range(256)) * 4) is None


@pytest.mark.parametrize(
    "text",
    [
        RISK_INSTRUMENT_PACKET,
        f".cache/p4-impl/R11/resume-20261019/{RISK_INSTRUMENT_PACKET}/result.json",
        RISK_INSTRUMENT_SCHEMA,
        "risk-instrument-source-implementation-review-v1",
    ],
)
def test_openai_pattern_spares_risk_instrument_identifiers(text: str) -> None:
    assert content_reason(text.encode(), assignments=True) is None
    assert scrub(text) == text


@pytest.mark.parametrize("project", ["", "proj-"])
def test_openai_key_requires_an_ascii_token_left_boundary(project: str) -> None:
    value = fake("sk-", project, "a" * 32)
    for delimiter in ("", " ", "\n", '"', "'", ":", "=", "/", "-", "Bearer ", "é", "\0\1"):
        assert content_reason((delimiter + value).encode()) == "possible secret (openai key)"
    for predecessor in ("a", "Z", "0", "_"):
        assert content_reason((predecessor + value).encode()) is None


def test_openai_legacy_key_length_threshold_is_retained() -> None:
    assert content_reason(fake("sk-", "a" * 31).encode()) is None
    for length in (32, 64):
        assert content_reason(fake("sk-", "a" * length).encode()) == (
            "possible secret (openai key)"
        )


@pytest.mark.parametrize("codec", ["utf-16", "utf-16-le", "utf-16-be"])
def test_openai_boundary_and_assignments_are_checked_in_utf16(codec: str) -> None:
    harmless = f'{RISK_INSTRUMENT_PACKET}\n{{"schema": "{RISK_INSTRUMENT_SCHEMA}"}}\n'
    assert content_reason(harmless.encode(codec), assignments=True) is None
    for project in ("", "proj-"):
        value = fake("sk-", project, "a" * 32)
        assert content_reason((harmless + f'credential: "{value}"\n').encode(codec)) == (
            "possible secret (openai key)"
        )
    assigned = fake("A1", "b" * 22)
    assert (
        content_reason(
            (harmless + f'EXCHANGE_API_KEY = "{assigned}"\n').encode(codec), assignments=True
        )
        == "possible secret (secret assignment)"
    )


def test_scrub_keeps_risk_identifiers_and_removes_standalone_openai_keys() -> None:
    legacy = fake("sk-", "a" * 32)
    project = FAKE_SECRETS["openai key"]
    message = f"{RISK_INSTRUMENT_PACKET}: {legacy}\n{RISK_INSTRUMENT_SCHEMA}: {project}"
    assert scrub(message) == (
        f"{RISK_INSTRUMENT_PACKET}: [redacted]\n{RISK_INSTRUMENT_SCHEMA}: [redacted]"
    )


@pytest.mark.parametrize("quote", ["", '"', "'"])
def test_secret_assignments_remain_blocked_beside_risk_identifiers(quote: str) -> None:
    assigned = fake("A1", "b" * 22)
    data = (f"{RISK_INSTRUMENT_PACKET}\nEXCHANGE_API_KEY = {quote}{assigned}{quote}\n").encode()
    assert content_reason(data) is None
    assert content_reason(data, assignments=True) == "possible secret (secret assignment)"


def test_a_secret_after_binary_bytes_or_in_utf16_text_is_found() -> None:
    """Final check: a NUL in the first bytes no longer hides a key from the scan."""
    assert content_reason(b"\0\1\2" + FAKE_SECRETS["private key"].encode()) == (
        "possible secret (private key)"
    )
    for codec in ("utf-16", "utf-16-le", "utf-16-be"):
        text = f"token: {FAKE_SECRETS['github token']}\n".encode(codec)
        assert content_reason(text) == "possible secret (github token)", codec


def test_scrub_removes_credentials_from_messages() -> None:
    message = f"fatal: https://user:{FAKE_SECRETS['github token']}@github.com/x failed"
    cleaned = scrub(message)
    assert FAKE_SECRETS["github token"] not in cleaned
    assert "://***@github.com" in cleaned


def test_windows_names_and_case_collisions_are_blocked(tmp_path: Path) -> None:
    assert windows_name_problem("cache/aux.txt")
    assert windows_name_problem("cache/a:b")
    assert windows_name_problem("cache/trailing. ")
    assert not windows_name_problem("cache/auxiliary.txt")
    ctx = _context(tmp_path, system="Windows")
    tree = {
        "cache/Readme.md": sync.TreeEntry(MODE_FILE, "blob", "1" * 40, 1),
        "cache/README.md": sync.TreeEntry(MODE_FILE, "blob", "2" * 40, 1),
        "cache/con.txt": sync.TreeEntry(MODE_FILE, "blob", "3" * 40, 1),
        "cache/link": sync.TreeEntry("120000", "blob", "4" * 40, 1),
        "cache/ok.txt": sync.TreeEntry(MODE_FILE, "blob", "5" * 40, 1),
    }
    blocked = blocked_paths(ctx, tree, lambda path: path.startswith("cache/"))
    assert blocked == {
        "cache/Readme.md": "case collision",
        "cache/README.md": "case collision",
        "cache/con.txt": "name not allowed on Windows",
        "cache/link": "not a regular file in the state",
    }
    assert blocked_paths(_context(tmp_path), tree, lambda _path: True).keys() == {"cache/link"}


def _context(
    tmp_path: Path, *, system: str = "Linux", runner: sync.Runner = run_process
) -> Context:
    return Context(
        repo=tmp_path,
        git_dir=tmp_path / ".git",
        common=tmp_path / ".git",
        home=tmp_path / "home",
        machine="unit",
        runner=runner,
        env={},
        system=system,
        algo="sha1",
    )


def test_sha256sum_output_is_parsed_with_escapes() -> None:
    digest = "a" * 64
    text = f"{digest}  /home/trader/x.py\n\\{digest}  /home/trader/odd\\nname.py\nnoise\n"
    assert parse_sha256sum(text) == {
        "/home/trader/x.py": digest,
        "/home/trader/odd\nname.py": digest,
    }


def test_the_inventory_command_quotes_its_roots() -> None:
    command = inventory_command(["/home/trader", "/data"])
    assert command.startswith("find /home/trader /data -xdev \\( -name '.*' -o -name venv")
    assert "-size -2048k -print0 | xargs -0 -r sha256sum" in command
    assert "-name '*.py' -o -name '*.sh'" in command


def test_remote_argv_is_quoted_element_by_element() -> None:
    assert quote_argv(["python", "-c", "print('a b'); rm -rf /", "$HOME"]) == (
        "python -c 'print('\"'\"'a b'\"'\"'); rm -rf /' '$HOME'"
    )


# --- the round trip -------------------------------------------------------------------------------
ROUND_TRIP = {
    "crlf.txt": b"one\r\ntwo\r\n",
    "lf.txt": b"one\ntwo\n",
    "no-newline.txt": b"no trailing newline",
    "binary.dat": bytes(range(256)) * 4,
    "empty.txt": b"",
    "deep/er/still/nested.md": b"# nested\n",
    "naïve-ملف.txt": "مرحبا\n".encode(),
    "tape.jsonl": b'{"a": 1}\n',
}


def _local(name: str) -> str:
    """A UTF-8 file name as the local file system spells it (surrogates under an ASCII locale)."""
    return os.fsdecode(name.encode("utf-8"))


def test_byte_exact_round_trip_through_the_state(world: World) -> None:
    config = Path(world.env["GIT_CONFIG_GLOBAL"])
    config.write_text(
        config.read_text(encoding="utf-8") + "[core]\n\tautocrlf = true\n", encoding="utf-8"
    )
    laptop, cloud = world.clone("laptop"), world.clone("cloud")
    for relative, data in ROUND_TRIP.items():
        laptop.write(f".cache/{_local(relative)}", data)
    script = laptop.write("_wf/run.sh", b"#!/bin/sh\necho hi\n")
    script.chmod(0o755)
    laptop.sync()
    cloud.sync()
    state = world.state_files()
    for relative, data in ROUND_TRIP.items():
        assert state[f"cache/{relative}"] == data
        assert cloud.cache(_local(relative)).read_bytes() == data
    received = cloud.path / "_wf" / "run.sh"
    assert received.read_bytes() == b"#!/bin/sh\necho hi\n"
    assert received.stat().st_mode & stat.S_IXUSR
    assert not (cloud.cache("lf.txt").stat().st_mode & stat.S_IXUSR)
    mode = git(world.origin, "ls-tree", "sync-state", "wf/run.sh", env=world.env).split()[0]
    assert mode == MODE_EXEC
    assert "README.md" in state
    assert "NEVER merge" in state["README.md"].decode()


def test_a_second_sync_without_changes_commits_nothing(world: World) -> None:
    laptop = world.clone("laptop")
    laptop.write(".cache/a.txt", "x\n")
    laptop.sync()
    head = git(world.origin, "rev-parse", "sync-state", env=world.env)
    laptop.sync()
    assert git(world.origin, "rev-parse", "sync-state", env=world.env) == head


# --- the filter -----------------------------------------------------------------------------------
def test_every_filter_rule_and_every_skip_is_reported(world: World) -> None:
    laptop = world.clone("laptop")
    secret_names = [
        ".env",
        "prod.env",
        "server.pem",
        "id_ed25519",
        "credentials.json",
        "my_secret.txt",
    ]
    for name in secret_names:
        laptop.write(f".cache/names/{name}", "harmless\n")
    for name in ("a.zip", "b.WHL", "c.db-wal"):
        laptop.write(f".cache/suffix/{name}", "x")
    for directory in ("proj/venv", "node_modules", "pkg/__pycache__", "x/.git"):
        laptop.write(f".cache/{directory}/inside.txt", "x")
    laptop.write(".cache/mypy-linux/cache.json", "{}")
    laptop.write(".cache/ruff/x.txt", "x")
    laptop.write(".cache/sub/mypy/kept.txt", "kept\n")
    for label, text in FAKE_SECRETS.items():
        laptop.write(f".cache/content/{label.replace(' ', '-')}.txt", f"note\n{text}\n")
    with (laptop.path / ".cache" / "big.bin").open("wb") as handle:
        handle.truncate(MAX_FILE_BYTES + 1)
    laptop.write(".cache/left.sync-tmp", "temporary")
    laptop.write(
        ".cache/sync-router/manifest.json", json.dumps({"format": 1, "host": "h", "entries": []})
    )
    laptop.write(".cache/tape.jsonl", "{}\n")
    laptop.sync()
    state = world.state_files()
    assert set(state) == {
        "README.md",
        "cache/sub/mypy/kept.txt",
        "cache/tape.jsonl",
        "machines/laptop.json",
        "router/manifest.json",
    }
    skipped = {item["path"]: item["reason"] for item in laptop.machine_doc()["skipped"]}
    expected = {f"cache/names/{name}": "secret name" for name in secret_names}
    expected |= {
        f"cache/suffix/{name}": "excluded suffix" for name in ("a.zip", "b.WHL", "c.db-wal")
    }
    expected |= {
        f"cache/{directory}/": "excluded directory"
        for directory in (
            "proj/venv",
            "node_modules",
            "pkg/__pycache__",
            "x/.git",
            "mypy-linux",
            "ruff",
        )
    }
    expected |= {
        f"cache/content/{label.replace(' ', '-')}.txt": f"possible secret ({label})"
        for label in FAKE_SECRETS
    }
    expected["cache/big.bin"] = "too large"
    assert skipped == expected
    everything = world.all_object_bytes()
    for text in FAKE_SECRETS.values():
        assert text.encode() not in everything


def test_claude_memory_is_mirrored_without_transcripts(world: World) -> None:
    laptop, cloud = world.clone("laptop"), world.clone("cloud")
    key = sync.MEMORY_KEY_RE.sub("-", str(laptop.path.resolve()))
    project = laptop.home / ".claude" / "projects" / key
    (project / "memory").mkdir(parents=True)
    (project / "memory" / "MEMORY.md").write_text("remember\n", encoding="utf-8")
    (project / "memory" / "chat.jsonl").write_text("{}\n", encoding="utf-8")
    (project / "session.jsonl").write_text("{}\n", encoding="utf-8")
    laptop.sync()
    assert {path for path in world.state_files() if path.startswith("claude-memory/")} == {
        "claude-memory/MEMORY.md"
    }
    cloud.sync()
    cloud_key = sync.MEMORY_KEY_RE.sub("-", str(cloud.path.resolve()))
    received = cloud.home / ".claude" / "projects" / cloud_key / "memory" / "MEMORY.md"
    assert received.read_text(encoding="utf-8") == "remember\n"


def test_risk_evidence_and_same_memory_round_trip_without_publishing_secrets(world: World) -> None:
    laptop, cloud = world.clone("laptop"), world.clone("cloud")
    relative = f"p4-impl/R11/resume-20261019/{RISK_INSTRUMENT_PACKET}/result.json"
    evidence = (
        json.dumps({"schema": RISK_INSTRUMENT_SCHEMA, "packet": RISK_INSTRUMENT_PACKET}).encode()
        + b"\r\n"
    )
    laptop.write(f".cache/{relative}", evidence)
    laptop_key = sync.MEMORY_KEY_RE.sub("-", str(laptop.path.resolve()))
    laptop_memory = laptop.home / ".claude" / "projects" / laptop_key / "memory"
    laptop_memory.mkdir(parents=True)
    notes = {
        "MEMORY.md": b"# Shared project memory\r\n[Desktop](project_ai-trader-desktop.md)\r\n",
        "project_ai-trader-desktop.md": (
            f"{RISK_INSTRUMENT_PACKET}\n{RISK_INSTRUMENT_SCHEMA}\n".encode()
        ),
    }
    for name, data in notes.items():
        (laptop_memory / name).write_bytes(data)
    standalone = FAKE_SECRETS["openai key"]
    assigned = fake("A1", "b" * 22)
    laptop.write(".cache/blocked-standalone.txt", f"{RISK_INSTRUMENT_SCHEMA}\n{standalone}\n")
    laptop.write(".cache/blocked-assigned.txt", f'EXCHANGE_API_KEY = "{assigned}"\n')
    laptop.sync()
    state = world.state_files()
    assert state[f"cache/{relative}"] == evidence
    for name, data in notes.items():
        assert state[f"claude-memory/{name}"] == data
        assert (laptop_memory / name).read_bytes() == data
    assert "cache/blocked-standalone.txt" not in state
    assert "cache/blocked-assigned.txt" not in state
    skipped = {item["path"]: item["reason"] for item in laptop.machine_doc()["skipped"]}
    assert skipped == {
        "cache/blocked-standalone.txt": "possible secret (openai key)",
        "cache/blocked-assigned.txt": "possible secret (secret assignment)",
    }
    cloud.sync()
    assert cloud.cache(relative).read_bytes() == evidence
    cloud_key = sync.MEMORY_KEY_RE.sub("-", str(cloud.path.resolve()))
    cloud_memory = cloud.home / ".claude" / "projects" / cloud_key / "memory"
    assert {path.name for path in cloud_memory.iterdir()} == set(notes)
    for name, data in notes.items():
        assert (cloud_memory / name).read_bytes() == data
    assert not cloud.cache("blocked-standalone.txt").exists()
    assert not cloud.cache("blocked-assigned.txt").exists()
    everything = world.all_object_bytes()
    assert standalone.encode() not in everything
    assert assigned.encode() not in everything


# --- the merge ------------------------------------------------------------------------------------
def _synced_pair(world: World, files: Mapping[str, str]) -> tuple[Machine, Machine]:
    laptop, cloud = world.clone("laptop"), world.clone("cloud")
    for relative, text in files.items():
        laptop.write(f".cache/{relative}", text)
    laptop.sync()
    cloud.sync()
    return laptop, cloud


def test_conflict_keeps_both_versions_on_both_machines(world: World) -> None:
    laptop, cloud = _synced_pair(world, {"plan.md": "v0\n"})
    laptop.cache("plan.md").write_text("laptop version\n", encoding="utf-8")
    cloud.cache("plan.md").write_text("cloud version\n", encoding="utf-8")
    cloud.sync()
    text = laptop.sync()
    assert "conflicts 1" in text
    copies = sorted(laptop.cache("").glob("plan.sync-conflict-*.md"))
    assert len(copies) == 1
    assert laptop.cache("plan.md").read_text(encoding="utf-8") == "laptop version\n"
    assert copies[0].read_text(encoding="utf-8") == "cloud version\n"
    conflicts = laptop.machine_doc()["conflicts"]
    assert conflicts == [{"path": "cache/plan.md", "copy": f"cache/{copies[0].name}"}]
    cloud.sync()
    assert cloud.cache("plan.md").read_text(encoding="utf-8") == "laptop version\n"
    assert cloud.cache(copies[0].name).read_text(encoding="utf-8") == "cloud version\n"


def test_a_remote_deletion_moves_the_local_file_to_the_trash(world: World) -> None:
    laptop, cloud = _synced_pair(world, {"old/notes.txt": "keep me\n"})
    cloud.cache("old/notes.txt").unlink()
    cloud.sync()
    assert "cache/old/notes.txt" not in world.state_files()
    laptop.sync()
    assert not laptop.cache("old/notes.txt").exists()
    trashed = list((laptop.state_dir / "trash").rglob("notes.txt"))
    assert [path.read_text(encoding="utf-8") for path in trashed] == ["keep me\n"]


def test_a_local_deletion_propagates(world: World) -> None:
    laptop, cloud = _synced_pair(world, {"gone.txt": "bye\n", "stay.txt": "hi\n"})
    laptop.cache("gone.txt").unlink()
    laptop.sync()
    assert "cache/gone.txt" not in world.state_files()
    cloud.sync()
    assert not cloud.cache("gone.txt").exists()
    assert cloud.cache("stay.txt").exists()


def test_a_filtered_but_present_file_is_not_deleted_remotely(world: World) -> None:
    laptop, cloud = _synced_pair(world, {"config.txt": "plain\n"})
    laptop.cache("config.txt").write_text(f"plain\n{FAKE_SECRETS['aws key']}\n", encoding="utf-8")
    laptop.sync()
    assert world.state_files()["cache/config.txt"] == b"plain\n"
    cloud.sync()
    assert cloud.cache("config.txt").read_text(encoding="utf-8") == "plain\n"
    assert (
        laptop.cache("config.txt")
        .read_text(encoding="utf-8")
        .endswith(f"{FAKE_SECRETS['aws key']}\n")
    )
    assert FAKE_SECRETS["aws key"].encode() not in world.all_object_bytes()


def test_a_missing_folder_is_restored_not_deleted(world: World) -> None:
    laptop, _ = _synced_pair(world, {"one.txt": "1\n", "two/three.txt": "3\n"})
    shutil.rmtree(laptop.path / ".cache")
    laptop.sync()
    assert laptop.cache("two/three.txt").read_text(encoding="utf-8") == "3\n"
    assert "cache/one.txt" in world.state_files()


def test_mass_local_deletion_is_refused_until_allowed(world: World) -> None:
    files = {f"many/{number}.txt": f"{number}\n" for number in range(MAX_LOCAL_DELETIONS + 1)}
    laptop, _ = _synced_pair(world, {**files, "keep.txt": "k\n"})
    shutil.rmtree(laptop.cache("many"))
    text = laptop.sync()
    assert f"refused {MAX_LOCAL_DELETIONS + 1} local deletions" in text
    assert "cache/many/0.txt" in world.state_files()
    laptop.sync("--allow-deletions")
    assert "cache/many/0.txt" not in world.state_files()
    assert "cache/keep.txt" in world.state_files()


def test_the_mass_deletion_guard_pins_its_threshold() -> None:
    assert MAX_LOCAL_DELETIONS == 100


def test_an_extracted_archive_copy_and_pytest_temp_trees_are_not_mirrored(world: World) -> None:
    laptop, _ = _synced_pair(world, {"keep.txt": "k\n"})
    laptop.write(".cache/arch/run/manifest.json", "{}\n")
    laptop.write(".cache/arch/run/source.zip", b"PK\x05\x06" + bytes(18))
    laptop.write(".cache/arch/run/source/a.txt", "a\n")
    laptop.write(".cache/arch/plain/source/b.txt", "b\n")
    laptop.write(".cache/arch/pt-tmp/t/c.txt", "c\n")
    text = laptop.sync()
    state = world.state_files()
    assert "cache/arch/run/manifest.json" in state
    assert "cache/arch/run/source/a.txt" not in state
    assert "cache/arch/plain/source/b.txt" in state
    assert "cache/arch/pt-tmp/t/c.txt" not in state
    assert "extracted archive copy" in text


def test_retire_propagates_only_the_named_mass_deletion(world: World) -> None:
    named = {f"many/{number}/source/{number}.txt": f"{number}\n" for number in range(101)}
    other = {f"other/{number}.txt": f"{number}\n" for number in range(101)}
    laptop, _ = _synced_pair(world, {**named, **other, "keep.txt": "k\n"})
    shutil.rmtree(laptop.cache("many"))
    shutil.rmtree(laptop.cache("other"))
    text = laptop.sync("--retire", "cache/many/*/source/*")
    state = world.state_files()
    assert "retired 101 local deletions named by --retire" in text
    assert "refused 101 local deletions" in text
    assert "cache/many/0/source/0.txt" not in state
    assert "cache/many/100/source/100.txt" not in state
    assert "cache/other/0.txt" in state
    assert "cache/keep.txt" in state


def test_concurrent_pushes_are_retried_and_merge_both(world: World) -> None:
    laptop, cloud = _synced_pair(world, {"shared.txt": "0\n"})
    laptop.write(".cache/from-laptop.txt", "L\n")
    cloud.write(".cache/from-cloud.txt", "C\n")
    fired: list[bool] = []

    def cloud_pushes_first(argv: Sequence[str]) -> None:
        if not fired and "push" in argv and any("refs/heads/sync-state" in item for item in argv):
            fired.append(True)
            cloud.sync()

    laptop.runner = FakeRunner(before=cloud_pushes_first)
    text = laptop.sync()
    assert fired == [True]
    assert "rejected (another machine pushed); retrying" in text
    state = world.state_files()
    assert state["cache/from-laptop.txt"] == b"L\n"
    assert state["cache/from-cloud.txt"] == b"C\n"
    cloud.sync()
    assert cloud.cache("from-laptop.txt").read_text(encoding="utf-8") == "L\n"


def test_a_crash_after_the_downloads_converges_without_a_false_conflict(world: World) -> None:
    laptop, cloud = _synced_pair(world, {"doc.txt": "v0\n"})
    cloud.cache("doc.txt").write_text("v1\n", encoding="utf-8")
    cloud.sync()

    def crash_on_push(argv: Sequence[str]) -> None:
        if "push" in argv and any("refs/heads/sync-state" in item for item in argv):
            raise KeyboardInterrupt

    laptop.write(".cache/new.txt", "new\n")
    laptop.runner = FakeRunner(before=crash_on_push)
    laptop.run("sync")
    assert laptop.cache("doc.txt").read_text(encoding="utf-8") == "v1\n"
    cloud.cache("doc.txt").write_text("v2\n", encoding="utf-8")
    cloud.sync()
    laptop.runner = FakeRunner()
    text = laptop.sync()
    assert "conflicts 0" in text
    assert laptop.cache("doc.txt").read_text(encoding="utf-8") == "v2\n"
    assert world.state_files()["cache/new.txt"] == b"new\n"


# --- code -----------------------------------------------------------------------------------------
def test_code_fast_forward_and_merge_commit(world: World) -> None:
    laptop, cloud = world.clone("laptop"), world.clone("cloud")
    new_head = cloud.commit("c.txt", "cloud\n", "cloud work")
    cloud.sync()
    assert git(world.origin, "rev-parse", "main", env=world.env) == new_head
    laptop.sync()
    assert laptop.git("rev-parse", "HEAD") == new_head
    laptop.commit("l.txt", "laptop\n", "laptop work")
    cloud.commit("c2.txt", "cloud 2\n", "cloud work 2")
    cloud.sync()
    laptop.sync()
    parents = laptop.git("rev-list", "--parents", "-n", "1", "HEAD").split()
    assert len(parents) == 3
    assert "sync: merge origin/main" in laptop.git("log", "-1", "--format=%s")
    assert git(world.origin, "rev-parse", "main", env=world.env) == laptop.git("rev-parse", "HEAD")


def test_code_conflict_aborts_the_merge_and_leaves_the_tree_as_it_was(world: World) -> None:
    laptop, cloud = world.clone("laptop"), world.clone("cloud")
    cloud.commit("a.txt", "cloud\n", "cloud edit")
    cloud.sync()
    head = laptop.commit("a.txt", "laptop\n", "laptop edit")
    before = snapshot(laptop.path)
    staged = laptop.git("ls-files", "--stage")
    text = laptop.sync()
    assert "code conflict (merge aborted): origin/main" in text
    assert laptop.git("rev-parse", "HEAD") == head
    assert snapshot(laptop.path) == before
    assert laptop.git("ls-files", "--stage") == staged
    assert not (laptop.path / ".git" / "MERGE_HEAD").exists()
    assert laptop.git("status", "--porcelain") == ""


def test_another_machines_published_commit_is_integrated(world: World) -> None:
    laptop, cloud = world.clone("laptop"), world.clone("cloud")
    cloud.git("switch", "-q", "-c", "feature")
    work = cloud.commit("f.txt", "feature\n", "feature work")
    cloud.sync()
    assert cloud.machine_doc()["commit"] == work
    text = laptop.sync()
    assert "integrated cloud" in text
    assert laptop.git("merge-base", "--is-ancestor", work, "HEAD", check=False) == ""


def test_a_busy_tree_skips_integration_but_still_pushes_wip(world: World) -> None:
    laptop, cloud = world.clone("laptop"), world.clone("cloud")
    cloud.commit("c.txt", "cloud\n", "cloud work")
    cloud.sync()
    head = laptop.git("rev-parse", "HEAD")
    laptop.write("a.txt", "edited, not committed\n")
    text = laptop.sync()
    assert "busy: modified tracked files" in text
    assert laptop.git("rev-parse", "HEAD") == head
    assert laptop.machine_doc()["busy_reason"] == "modified tracked files"
    wip = git(world.origin, "show", "sync-wip/laptop/main:a.txt", env=world.env)
    assert wip == "edited, not committed"


def test_wip_snapshot_leaves_index_and_tree_untouched_and_is_fast_forward(world: World) -> None:
    laptop = world.clone("laptop")
    laptop.write("a.txt", "changed\n")
    laptop.write("staged.txt", "staged\n")
    laptop.git("add", "staged.txt")
    laptop.write("untracked/new.txt", "untracked\n")
    laptop.write("ignored.log", "ignored\n")
    laptop.write("leak.txt", f"{FAKE_SECRETS['slack token']}\n")
    before = snapshot(laptop.path)
    index = (laptop.path / ".git" / "index").read_bytes()
    laptop.sync()
    assert snapshot(laptop.path) == before
    assert (laptop.path / ".git" / "index").read_bytes() == index
    ref = "sync-wip/laptop/main"
    files = git(world.origin, "ls-tree", "-r", "--name-only", ref, env=world.env).splitlines()
    assert set(files) == {".gitignore", "a.txt", "staged.txt", "untracked/new.txt"}
    skipped = laptop.machine_doc()["skipped"]
    assert {"path": "wip/main/leak.txt", "bytes": len(FAKE_SECRETS["slack token"]) + 1,
            "reason": "possible secret (slack token)"} in skipped  # fmt: skip
    head = laptop.git("rev-parse", "HEAD")
    first = git(world.origin, "rev-parse", ref, env=world.env)
    assert git(world.origin, "rev-parse", f"{ref}^1", env=world.env) == head
    laptop.write("untracked/second.txt", "more\n")
    laptop.sync()
    second = git(world.origin, "rev-parse", ref, env=world.env)
    assert second != first
    assert git(world.origin, "rev-list", "--parents", "-n", "1", second, env=world.env).split()[
        1:
    ] == [head, first]
    laptop.sync()
    assert git(world.origin, "rev-parse", ref, env=world.env) == second


def test_a_local_only_branch_is_backed_up(world: World) -> None:
    laptop = world.clone("laptop")
    laptop.git("switch", "-q", "-c", "experiment")
    work = laptop.commit("e.txt", "experiment\n", "experiment")
    laptop.git("switch", "-q", "main")
    laptop.sync()
    assert git(world.origin, "rev-parse", "sync-backup/laptop/experiment", env=world.env) == work
    assert laptop.machine_doc()["backup_refs"] == ["sync-backup/laptop/experiment"]


def test_status_changes_nothing(world: World) -> None:
    laptop, cloud = _synced_pair(world, {"x.txt": "x\n"})
    cloud.write(".cache/remote-new.txt", "r\n")
    cloud.sync()
    laptop.write(".cache/local-new.txt", "l\n")
    before = snapshot(laptop.path)
    base = (laptop.state_dir / "base.json").read_bytes()
    origin_refs = git(world.origin, "for-each-ref", env=world.env)
    code, text = laptop.run("status")
    assert code == EXIT_OK
    assert "state: up 1, down 1, conflicts 0" in text
    assert snapshot(laptop.path) == before
    assert (laptop.state_dir / "base.json").read_bytes() == base
    assert git(world.origin, "for-each-ref", env=world.env) == origin_refs


# --- the hook, the lock, the command line ---------------------------------------------------------
def test_hook_always_exits_zero(
    world: World, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, live_pid: int
) -> None:
    laptop = world.clone("laptop")
    code, text = laptop.run("hook", "start")
    lines = text.splitlines()
    assert code == EXIT_OK
    assert lines[-1] == HOOK_REMINDER
    assert len(lines) <= HOOK_MAX_LINES
    shutil.rmtree(world.origin)
    code, text = laptop.run("hook", "stop")
    assert code == EXIT_OK
    assert text.startswith("sync: failed: git fetch failed")
    stranger = Machine("nowhere", tmp_path / "not-a-repo", tmp_path, world.env)
    stranger.path.mkdir()
    assert stranger.run("hook", "start")[0] == EXIT_OK
    assert stranger.run("hook", "bogus")[0] == EXIT_OK
    monkeypatch.setattr(sync, "HOOK_LOCK_WAIT_S", 0.0)
    (laptop.state_dir / "lock").write_text(
        json.dumps({"pid": live_pid, "token": "other"}), encoding="utf-8"
    )
    code, text = laptop.run("hook", "start")
    assert (code, text.splitlines()) == (EXIT_OK, ["sync: daemon busy, skipped", HOOK_REMINDER])


def test_the_shell_hook_exits_zero_and_stays_short(world: World, tmp_path: Path) -> None:
    shell = shutil.which("sh")
    if shell is None:
        pytest.skip("no POSIX shell")
    laptop = world.clone("laptop")
    (laptop.path / "scripts").mkdir()
    shutil.copy2(SCRIPT, laptop.path / "scripts" / "sync_state.py")
    env = {**laptop.env, "CLAUDE_PROJECT_DIR": str(laptop.path)}
    done = subprocess.run(
        [shell, str(HOOK_SCRIPT), "start"],
        capture_output=True,
        env=env,
        check=False,
        timeout=TIMEOUT_S,
    )
    lines = done.stdout.decode().splitlines()
    assert done.returncode == 0
    assert lines[-1] == HOOK_REMINDER, lines
    assert len(lines) <= HOOK_MAX_LINES
    env["CLAUDE_PROJECT_DIR"] = str(tmp_path / "missing")
    done = subprocess.run(
        [shell, str(HOOK_SCRIPT), "stop"],
        capture_output=True,
        env=env,
        check=False,
        timeout=TIMEOUT_S,
    )
    assert done.returncode == 0
    assert b"not found, skipped" in done.stdout


def test_the_lock_waits_for_a_live_holder_and_takes_over_a_stale_one(
    world: World, live_pid: int
) -> None:
    laptop = world.clone("laptop")
    laptop.sync()
    ctx = sync.make_context(
        laptop.path, runner=run_process, environ=laptop.env, home=laptop.home, system="Linux"
    )
    lock = laptop.state_dir / "lock"
    lock.write_text(
        json.dumps({"pid": live_pid, "machine": "laptop", "token": "x"}), encoding="utf-8"
    )
    with pytest.raises(LockBusyError):
        sync.acquire_lock(ctx, 0.0)
    finished = subprocess.run(
        [sys.executable, "-c", "import os; print(os.getpid())"],
        capture_output=True,
        check=True,
        timeout=TIMEOUT_S,
    )
    lock.write_text(
        json.dumps({"pid": int(finished.stdout), "machine": "laptop", "token": "x"}),
        encoding="utf-8",
    )
    token = sync.acquire_lock(ctx, 0.0)
    assert json.loads(lock.read_text(encoding="utf-8"))["token"] == token
    sync.release_lock(ctx, token)
    assert not lock.exists()


def test_break_lock_forces_the_lock(
    world: World, monkeypatch: pytest.MonkeyPatch, live_pid: int
) -> None:
    laptop = world.clone("laptop")
    laptop.sync()
    monkeypatch.setattr(sync, "LOCK_WAIT_S", 0.0)
    (laptop.state_dir / "lock").write_text(
        json.dumps({"pid": live_pid, "token": "x"}), encoding="utf-8"
    )
    code, text = laptop.run("sync")
    assert code == EXIT_FAILED
    assert "the sync lock is held" in text
    assert laptop.run("sync", "--break-lock")[0] == EXIT_OK


def test_windows_pid_check_uses_tasklist(tmp_path: Path) -> None:
    answers = {
        "1234": b"python.exe   1234 Console   1   10,000 K\r\n",
        "999": b"INFO: No tasks are running.\r\n",
    }
    runner = FakeRunner(answers=lambda argv: Done(0, answers[argv[-2].split()[-1]]))
    ctx = _context(tmp_path, system="Windows", runner=runner)
    assert sync.pid_alive(ctx, 1234)
    assert not sync.pid_alive(ctx, 999)
    assert runner.tool_calls("tasklist")[0] == ["tasklist", "/FI", "PID eq 1234", "/NH"]


def test_usage_errors_exit_two(world: World) -> None:
    laptop = world.clone("laptop")
    assert laptop.run("frobnicate")[0] == EXIT_USAGE
    code, text = laptop.run("install-task")
    assert code == EXIT_USAGE
    assert "Windows only" in text


def test_install_task_quotes_paths_with_spaces(world: World, tmp_path: Path) -> None:
    spaced = tmp_path / "My Projects" / "CRYPTO"
    spaced.parent.mkdir()
    git(tmp_path, "clone", "-q", str(world.origin), str(spaced), env=world.env)
    machine = Machine("win-laptop", spaced, tmp_path, {**world.env, "SYNC_MACHINE": "win-laptop"})
    machine.runner = FakeRunner(answers=lambda _argv: Done(0, b"SUCCESS"))
    code, text = machine.run("install-task", system="Windows")
    assert code == EXIT_FAILED
    assert "scripts/sync_state.py is not in this tree yet" in text
    assert machine.runner.tool_calls("schtasks") == []
    machine.write("scripts/sync_state.py", "# the script\n")
    code, _ = machine.run("install-task", system="Windows")
    assert code == EXIT_OK
    create, run = machine.runner.tool_calls("schtasks")
    assert create[:6] == ["schtasks", "/Create", "/F", "/TN", "CRYPTO sync", "/XML"]
    definition = Path(create[6]).read_bytes().decode("utf-16")
    assert definition.startswith('<?xml version="1.0" encoding="UTF-16"?>')
    script = spaced / "scripts" / "sync_state.py"
    assert (
        f"<Arguments>-I &quot;{script}&quot; watch --repo &quot;{spaced}&quot;</Arguments>"
        in definition
    )
    # A laptop leaves the charger: the default schtasks task would stop there (the watch died).
    for setting in (
        "<DisallowStartIfOnBatteries>false</DisallowStartIfOnBatteries>",
        "<StopIfGoingOnBatteries>false</StopIfGoingOnBatteries>",
        "<ExecutionTimeLimit>PT0S</ExecutionTimeLimit>",
        "<Interval>PT1M</Interval>",
        "<LogonTrigger>",
        "<RunLevel>LeastPrivilege</RunLevel>",
    ):
        assert setting in definition, setting
    assert run == ["schtasks", "/Run", "/TN", "CRYPTO sync"]
    machine.runner.calls.clear()
    assert machine.run("uninstall-task", system="Windows")[0] == EXIT_OK
    assert machine.runner.tool_calls("schtasks")[-1] == [
        "schtasks",
        "/Delete",
        "/F",
        "/TN",
        "CRYPTO sync",
    ]


def test_watch_logs_every_round_and_goes_on_after_an_error(world: World) -> None:
    laptop = world.clone("laptop")
    code, text = laptop.run("watch", "--interval", "0", max_rounds=2)
    assert code == EXIT_OK
    assert "[round 1] sync laptop" in text
    assert "[round 2] sync laptop" in text
    log = (laptop.state_dir / "watch.log").read_text(encoding="utf-8")
    assert "[round 2] router:" in log
    shutil.rmtree(world.origin)
    code, text = laptop.run("watch", "--interval", "0", max_rounds=2)
    assert code == EXIT_OK
    assert text.count("error: SyncError: git fetch failed") == 2


def test_watch_log_rotates(tmp_path: Path) -> None:
    log = sync.WatchLog(tmp_path / "watch.log")
    (tmp_path / "watch.log").write_bytes(b"x" * sync.LOG_ROTATE_BYTES)
    (tmp_path / "watch.log.1").write_bytes(b"older")
    log.write("fresh")
    assert (tmp_path / "watch.log").read_text(encoding="utf-8") == "fresh\n"
    assert (tmp_path / "watch.log.1").stat().st_size == sync.LOG_ROTATE_BYTES
    assert (tmp_path / "watch.log.2").read_bytes() == b"older"


def test_the_machine_name_is_stored_once(world: World) -> None:
    laptop = world.clone("laptop")
    env = {key: value for key, value in laptop.env.items() if key != "SYNC_MACHINE"}
    state = laptop.state_dir
    name = sync.machine_name(state, env, "Windows", create=True)
    assert name.startswith("win-")
    assert sync.machine_name(state, env, "Linux", create=True) == name
    assert (
        sync.machine_name(state, {"SYNC_MACHINE": "My Box_2"}, "Linux", create=True) == "my-box-2"
    )


def test_commit_trailers_come_from_the_environment(world: World) -> None:
    laptop = world.clone("laptop")
    laptop.env["SYNC_COMMIT_TRAILERS"] = "Co-Authored-By: A <a@x>\\nSession: s1"
    laptop.write(".cache/t.txt", "t\n")
    laptop.sync()
    message = git(world.origin, "log", "-1", "--format=%B", "sync-state", env=world.env)
    assert message.splitlines() == [
        "sync-state: laptop (4 changed, 0 conflicts)",
        "",
        "Co-Authored-By: A <a@x>",
        "Session: s1",
    ]


# --- the router -----------------------------------------------------------------------------------
DIGEST_OLD = "0" * 64


def _manifest(entries: list[dict[str, object]]) -> dict[str, object]:
    return {
        "format": 1,
        "host": "trader@172.31.0.2",
        "port": 22,
        "identity": "~/.ssh/trader_vps_ed25519",
        "auto_deploy": False,
        "inventory_roots": ["/home/trader", "/data"],
        "entries": entries,
    }


ENTRY: dict[str, object] = {
    "name": "check",
    "src": "cache/okx-check/check.py",
    "dst": "/home/trader/check.py",
    "mode": "0644",
    "test": {"cwd": "cache/okx-check", "argv": ["{python}", "-c", "pass"]},
    "after": ["/data/recorder/venv/bin/python", "-I", "/home/trader/check.py", "--self test;x"],
    "restart": None,
}


@dataclass
class Router:
    """A scripted router: answers ssh and scp, can fail the ``after`` check."""

    remote: dict[str, str] = field(default_factory=dict)
    fail_after: bool = False

    def __call__(self, argv: Sequence[str]) -> Done:
        command = argv[-1]
        if Path(argv[0]).name == "scp":
            return Done(0)
        if command.startswith("find "):
            listing = "".join(f"{digest}  {path}\n" for path, digest in self.remote.items())
            return Done(0, listing.encode())
        if command.startswith("sha256sum -- "):
            listing = "".join(f"{digest}  {path}\n" for path, digest in self.remote.items())
            return Done(0, listing.encode())
        if command.startswith("/data/recorder") and self.fail_after:
            return Done(1, b"", b"selftest failed")
        return Done(0)


def _router_machine(world: World, entries: list[dict[str, object]], router: Router) -> Machine:
    laptop = world.clone("laptop")
    (laptop.home / ".ssh").mkdir()
    (laptop.home / ".ssh" / "trader_vps_ed25519").write_text("not a key", encoding="utf-8")
    laptop.write(".cache/okx-check/check.py", "print('check')\n")
    laptop.write(".cache/sync-router/manifest.json", json.dumps(_manifest(entries)))
    laptop.runner = FakeRunner(answers=router)
    return laptop


@pytest.fixture(params=[1, 5], ids=["short", "long"])
def deploy_io_case(
    tmp_path: Path, request: pytest.FixtureRequest
) -> tuple[Context, sync.Manifest, list[bytes]]:
    """Real local IO and Python children; the injected transport never leaves the host."""
    windows = os.name == "nt"
    folder = "cache/" + "/".join(["owned-input-" + "x" * 48] * request.param)
    payload = b"public deployment fixture\n"
    source = sync.io_path(sync.src_path(tmp_path, folder + "/check.py"), windows=windows)
    source.parent.mkdir(parents=True)
    source.write_bytes(payload)
    key = tmp_path / "home" / ".ssh" / "trader_vps_ed25519"
    key.parent.mkdir(parents=True)
    key.write_text("not a key", encoding="utf-8")
    copied: list[bytes] = []

    def runner(
        argv: Sequence[str],
        *,
        cwd: Path | None = None,
        env: Mapping[str, str] | None = None,
        stdin: bytes | None = None,
        timeout: float = sync.QUICK_TIMEOUT_S,
    ) -> Done:
        if _tool(argv[0]) == "scp":
            assert cwd is not None
            opened = run_process(
                [
                    sys.executable,
                    "-I",
                    "-c",
                    (
                        "import pathlib,sys; "
                        "sys.stdout.buffer.write(pathlib.Path(sys.argv[1]).read_bytes())"
                    ),
                    argv[-2],
                ],
                cwd=cwd,
                env=env,
                timeout=timeout,
            )
            if not opened.ok:
                return opened
            copied.append(opened.out)
            return Done(0)
        if _tool(argv[0]) == "ssh":
            if argv[-1].startswith("find "):
                return Done(0, f"{hashlib.sha256(payload).hexdigest()}  {ENTRY['dst']}\n".encode())
            return Done(0)
        return run_process(argv, cwd=cwd, env=env, stdin=stdin, timeout=timeout)

    ctx = replace(
        _context(tmp_path, system="Windows" if windows else "Linux", runner=runner),
        env=dict(os.environ),
    )
    test = {
        "cwd": folder,
        "argv": [
            "{python}",
            "-I",
            "-c",
            f"from pathlib import Path; assert Path('check.py').read_bytes() == {payload!r}",
        ],
    }
    manifest = parse_manifest(
        _manifest([{**ENTRY, "src": folder + "/check.py", "test": test}]), tmp_path
    )
    assert not manifest.refused
    return ctx, manifest, copied


def test_deploy_plan_reads_deep_source_and_checks_it(
    deploy_io_case: tuple[Context, sync.Manifest, list[bytes]],
) -> None:
    ctx, manifest, copied = deploy_io_case
    plan = sync.deploy_plan(ctx, manifest, ())
    assert plan.refused == []
    assert plan.changed == list(manifest.entries)
    assert copied == []


def test_deploy_test_child_reads_from_deep_working_directory(
    deploy_io_case: tuple[Context, sync.Manifest, list[bytes]],
) -> None:
    ctx, manifest, copied = deploy_io_case
    assert sync.run_tests(ctx, manifest.entries) == {}
    assert copied == []


def test_deploy_copy_reads_the_real_deep_source(
    deploy_io_case: tuple[Context, sync.Manifest, list[bytes]],
) -> None:
    ctx, manifest, copied = deploy_io_case
    ok, detail = sync.deploy_entry(ctx, manifest, manifest.entries[0])
    assert ok, detail
    assert copied == [b"public deployment fixture\n"]


def test_inventory_compares_the_real_deep_source(
    deploy_io_case: tuple[Context, sync.Manifest, list[bytes]],
) -> None:
    ctx, manifest, copied = deploy_io_case
    result = sync.router_inventory(ctx, manifest, write=False)
    assert result.reachable
    assert result.drift == 0
    assert copied == []


@pytest.mark.parametrize("failure", ["missing", "buffer_full", "too_long", "different"])
def test_process_directory_refuses_unusable_short_names(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, failure: str
) -> None:
    """Model only the native API answer; real local directory identity still applies."""
    original = tmp_path.joinpath(*(["deep-" + "x" * 45] * 6))
    sync.io_path(original, windows=os.name == "nt").mkdir(parents=True)
    other = tmp_path / "different"
    other.mkdir()

    def query(_path: str, buffer: Any, size: int) -> int:
        buffer.value = str(original if failure == "too_long" else other)
        if failure == "missing":
            return 0
        return size if failure == "buffer_full" else len(buffer.value)

    monkeypatch.setattr(
        ctypes,
        "WinDLL",
        lambda *_args, **_kwargs: SimpleNamespace(GetShortPathNameW=query),
        raising=False,
    )
    original_io = sync.io_path
    monkeypatch.setattr(
        sync, "io_path", lambda path, **_kwargs: original_io(path, windows=os.name == "nt")
    )
    monkeypatch.setattr(sys, "platform", "win32")
    with pytest.raises(sync.SyncError, match="Windows process directory"):
        sync.process_cwd(original, windows=True)


def test_inventory_lands_in_the_state_and_drift_is_counted(world: World) -> None:
    router = Router(remote={"/home/trader/check.py": DIGEST_OLD, "/data/x.json": "1" * 64})
    laptop = _router_machine(world, [ENTRY], router)
    text = laptop.sync()
    assert "router: reachable, drift 1 files" in text
    inventory = json.loads(world.state_files()["router/inventory.json"])
    assert inventory == {"format": 1, "host": "trader@172.31.0.2", "files": router.remote}
    ssh = laptop.runner.tool_calls("ssh")[0]
    key = str(laptop.home / ".ssh" / "trader_vps_ed25519")
    assert ssh[:10] == [
        "ssh",
        "-i",
        key,
        "-p",
        "22",
        "-o",
        "BatchMode=yes",
        "-o",
        "ConnectTimeout=8",
        "-o",
    ]
    assert ssh[10:13] == ["StrictHostKeyChecking=accept-new", "--", "trader@172.31.0.2"]
    assert laptop.machine_doc()["router"] == {"reachable": True, "detail": "2 files"}


def test_an_unreachable_router_is_reported_not_an_error(world: World) -> None:
    laptop = _router_machine(world, [ENTRY], Router())
    laptop.runner = FakeRunner(
        answers=lambda _argv: Done(255, b"", b"ssh: connect to host: timed out")
    )
    text = laptop.sync()
    assert "router: not reachable (ssh: connect to host: timed out)" in text
    assert laptop.machine_doc()["router"] == {
        "reachable": False,
        "detail": "ssh: connect to host: timed out",
    }


def test_deploy_refuses_bad_entries_and_failing_tests(world: World) -> None:
    bad = [
        {**ENTRY, "name": "dots", "dst": "/home/trader/../etc/passwd"},
        {**ENTRY, "name": "relative", "dst": "home/trader/x.py"},
        {**ENTRY, "name": "space", "dst": "/home/trader/a b.py"},
        {**ENTRY, "name": "escape", "src": "cache/../../etc/passwd"},
        {**ENTRY, "name": "raw", "after": "rm -rf /"},
        {
            **ENTRY,
            "name": "failing",
            "test": {"cwd": "cache/okx-check", "argv": ["{python}", "-c", "raise SystemExit(3)"]},
        },
    ]
    laptop = _router_machine(world, bad, Router(remote={"/home/trader/check.py": DIGEST_OLD}))
    code, text = laptop.run("deploy", "--yes")
    assert code == EXIT_FAILED
    for name in ("dots", "relative", "space", "escape", "raw", "failing"):
        assert f"refused: {name}:" in text
    assert "deploy: nothing to deploy" in text
    assert laptop.runner.tool_calls("scp") == []


def test_deploy_rolls_back_when_the_check_fails(world: World) -> None:
    router = Router(remote={"/home/trader/check.py": DIGEST_OLD}, fail_after=True)
    laptop = _router_machine(world, [ENTRY], router)
    code, text = laptop.run("deploy", "--yes")
    assert code == EXIT_FAILED
    assert "check: check failed (selftest failed); rolled back" in text
    scp = laptop.runner.tool_calls("scp")[0]
    assert scp[-2:] == ["./check.py", "trader@172.31.0.2:/home/trader/check.py.sync-new"]
    assert scp[3:5] == ["-P", "22"]
    commands = [call[-1] for call in laptop.runner.tool_calls("ssh")]
    assert (
        "rm -f /home/trader/check.py.sync-prev && if [ -e /home/trader/check.py ]; then cp -p"
        " /home/trader/check.py /home/trader/check.py.sync-prev; fi && mv"
        " /home/trader/check.py.sync-new /home/trader/check.py && chmod 0644 /home/trader/check.py"
    ) in commands
    assert "/data/recorder/venv/bin/python -I /home/trader/check.py '--self test;x'" in commands
    assert (
        "if [ -e /home/trader/check.py.sync-prev ]; then mv /home/trader/check.py.sync-prev"
        " /home/trader/check.py; else rm -f /home/trader/check.py; fi"
    ) in commands


def test_deploy_needs_a_yes_and_honours_dry_run(world: World) -> None:
    laptop = _router_machine(world, [ENTRY], Router(remote={"/home/trader/check.py": DIGEST_OLD}))
    asked: list[str] = []

    def refuse(question: str) -> bool:
        asked.append(question)
        return False

    code, text = laptop.run("deploy", confirm=refuse)
    assert code == EXIT_FAILED
    assert asked == ["Deploy 1 file(s) to trader@172.31.0.2?"]
    assert "not confirmed" in text
    code, text = laptop.run("deploy", "--dry-run")
    assert code == EXIT_OK
    assert (
        "plan: cache/okx-check/check.py -> trader@172.31.0.2:/home/trader/check.py (0644)" in text
    )
    assert laptop.runner.tool_calls("scp") == []
    code, text = laptop.run("deploy", "--yes")
    assert code == EXIT_OK, text
    assert "check: deployed to /home/trader/check.py" in text


def test_deploy_skips_unchanged_files(world: World) -> None:
    digest = hashlib.sha256(b"print('check')\n").hexdigest()
    laptop = _router_machine(world, [ENTRY], Router(remote={"/home/trader/check.py": digest}))
    code, text = laptop.run("deploy", "--yes")
    assert code == EXIT_OK
    assert "deploy: nothing to deploy" in text
    assert laptop.runner.tool_calls("scp") == []


def test_a_manifest_with_a_bad_host_is_refused_whole(tmp_path: Path) -> None:
    for host in ("-oProxyCommand=x", "trader@host;rm", ""):
        with pytest.raises(sync.ManifestError):
            parse_manifest({**_manifest([]), "host": host}, tmp_path)
    manifest = parse_manifest(_manifest([ENTRY]), tmp_path)
    assert manifest.entries[0].after == tuple(ENTRY["after"])  # type: ignore[arg-type]


def test_a_peer_commit_with_the_same_content_is_not_merged_again(world: World) -> None:
    """Two machines that merged each other at once must not start an endless merge ping-pong."""
    laptop = world.clone("laptop")
    head = laptop.commit("l.txt", "laptop\n", "laptop work")
    twin = laptop.git("commit-tree", "HEAD^{tree}", "-p", "HEAD~1", "-m", "same content")
    ctx = sync.make_context(
        laptop.path, runner=run_process, environ=laptop.env, home=laptop.home, system="Linux"
    )
    report = sync.Report("laptop")
    sync.integrate(ctx, "main", [sync.Target("cloud", twin, peer=True)], report)
    assert (report.integrated, laptop.git("rev-parse", "HEAD")) == ([], head)
    sync.integrate(ctx, "main", [sync.Target("origin/main", twin)], report)
    assert len(laptop.git("rev-list", "--parents", "-n", "1", "HEAD").split()) == 3


def test_a_partial_inventory_still_counts_as_reachable(world: World) -> None:
    def partial(_argv: Sequence[str]) -> Done:
        return Done(123, f"{DIGEST_OLD}  /home/trader/check.py\n".encode(), b"Permission denied")

    laptop = _router_machine(world, [ENTRY], Router())
    laptop.runner = FakeRunner(answers=partial)
    text = laptop.sync()
    assert "router: reachable, drift 1 files" in text
    assert laptop.machine_doc()["router"]["detail"] == "1 files, partial (exit 123)"


def test_windows_keeps_the_mode_of_the_state(tmp_path: Path) -> None:
    seen = sync.Seen("cache/x.sh", tmp_path / "x.sh", 1, 1, executable=False)
    windows = _context(tmp_path, system="Windows")
    assert sync._local_mode(seen, windows, Version(MODE_EXEC, "1" * 40)) == MODE_EXEC
    assert sync._local_mode(seen, windows, None) == MODE_FILE
    executable = sync.Seen("cache/x.sh", tmp_path / "x.sh", 1, 1, executable=True)
    assert (
        sync._local_mode(executable, _context(tmp_path), Version(MODE_FILE, "1" * 40)) == MODE_EXEC
    )


class NarrowStream(io.StringIO):
    """A stdout that, like a cp1252 or ASCII pipe, cannot encode every character."""

    narrow = "ascii"

    @property
    def encoding(self) -> str:  # type: ignore[override]
        return self.narrow

    def write(self, text: str, /) -> int:
        text.encode(self.narrow)
        return super().write(text)


def test_output_never_fails_on_a_narrow_encoding() -> None:
    stream = NarrowStream()
    with contextlib.redirect_stdout(stream):
        sync.emit("conflict: cache/ملف.txt")
    assert stream.getvalue() == "conflict: cache/\\u0645\\u0644\\u0641.txt\n"


# --- regressions of the review (each failed before its fix) --------------------------------------
OLD_NS = 1_000_000_000 * 10**9  # 2001-09-09: far older than any stat cache save


def test_old_filter_stat_cache_is_rescanned_before_publication(world: World) -> None:
    """A same-size/mtime replacement cannot reuse a blob accepted by the former filter."""
    assert sync.FILTER_VERSION > 2
    laptop = world.clone("laptop")
    value = fake("sk-", "a" * 32).encode()
    original = b"ordinary evidence".ljust(len(value), b" ")
    source = laptop.write(".cache/changed.txt", original)
    os.utime(source, ns=(OLD_NS, OLD_NS))
    laptop.sync()
    base_path = laptop.state_dir / "base.json"
    document = json.loads(base_path.read_text(encoding="utf-8"))
    assert "cache/changed.txt" in document["stat"]
    source.write_bytes(value)
    os.utime(source, ns=(OLD_NS, OLD_NS))
    document["filter"] = 2
    base_path.write_text(json.dumps(document), encoding="utf-8")
    laptop.sync()
    assert world.state_files()["cache/changed.txt"] == original
    assert source.read_bytes() == value
    assert any(
        item["path"] == "cache/changed.txt" and item["reason"] == "possible secret (openai key)"
        for item in laptop.machine_doc()["skipped"]
    )
    assert value not in world.all_object_bytes()


def _origin_has(world: World, commit: str, ref: str) -> bool:
    done = subprocess.run(
        [str(GIT), "-C", str(world.origin), "merge-base", "--is-ancestor", commit, ref],
        env=world.env,
        check=False,
        timeout=TIMEOUT_S,
    )
    return done.returncode == 0


def test_a_merge_never_overwrites_a_local_ignored_file(world: World) -> None:
    """F1: a peer commit that tracks a mirrored .cache/ file must not replace the local one."""
    laptop, cloud = _synced_pair(world, {"plan.md": "plan v1\n"})
    laptop.cache("plan.md").write_text("laptop: hours of unsynced work\n", encoding="utf-8")
    cloud.cache("plan.md").write_text("cloud version\n", encoding="utf-8")
    cloud.git("add", "-f", ".cache/plan.md")
    cloud.git("commit", "-q", "-m", "track the plan")
    cloud.git("push", "-q", "origin", "main")
    head = laptop.git("rev-parse", "HEAD")
    text = laptop.sync()
    assert "would overwrite local untracked or ignored files (kept): .cache/plan.md" in text
    assert laptop.cache("plan.md").read_text(encoding="utf-8") == "laptop: hours of unsynced work\n"
    assert laptop.git("rev-parse", "HEAD") == head
    laptop.commit("l.txt", "laptop\n", "laptop work")
    text = laptop.sync()
    assert "would overwrite local untracked or ignored files (kept)" in text
    assert laptop.cache("plan.md").read_text(encoding="utf-8") == "laptop: hours of unsynced work\n"
    assert not (laptop.path / ".git" / "MERGE_HEAD").exists()


def test_a_tracked_copy_of_identical_bytes_is_merged(world: World) -> None:
    """F1: when the local ignored file already holds the merged bytes, nothing is lost."""
    laptop, cloud = _synced_pair(world, {"same.md": "same\n"})
    cloud.git("add", "-f", ".cache/same.md")
    cloud.git("commit", "-q", "-m", "track it")
    cloud.git("push", "-q", "origin", "main")
    assert "integrated origin/main" in laptop.sync()
    assert laptop.git("rev-parse", "HEAD") == cloud.git("rev-parse", "HEAD")
    assert laptop.cache("same.md").read_text(encoding="utf-8") == "same\n"


def test_a_same_size_edit_with_a_kept_mtime_is_not_overwritten(world: World) -> None:
    """F2: the stat cache cannot see this edit; the file is read again before it is replaced."""
    laptop, cloud = world.clone("laptop"), world.clone("cloud")
    original = laptop.write(".cache/f.txt", "AAAA original\n")
    os.utime(original, ns=(OLD_NS, OLD_NS))
    laptop.sync()
    cloud.sync()
    original.write_text("BBBB local ed\n", encoding="utf-8")
    os.utime(original, ns=(OLD_NS, OLD_NS))
    cloud.cache("f.txt").write_text("CCCC remote edit by cloud\n", encoding="utf-8")
    cloud.sync()
    text = laptop.sync()
    assert "conflicts 1" in text
    assert original.read_text(encoding="utf-8") == "BBBB local ed\n"
    copies = list(laptop.cache("").glob("f.sync-conflict-*.txt"))
    assert [copy.read_text(encoding="utf-8") for copy in copies] == ["CCCC remote edit by cloud\n"]
    assert world.state_files()["cache/f.txt"] == b"BBBB local ed\n"


def test_a_rewound_state_branch_overwrites_and_trashes_nothing(world: World) -> None:
    """F3: a forced push of sync-state to an older commit is lost history, not remote edits."""
    laptop, cloud = _synced_pair(world, {"notes.md": "v1\n"})
    old = git(world.origin, "rev-parse", "sync-state", env=world.env)
    laptop.cache("notes.md").write_text("v2 important edit\n", encoding="utf-8")
    laptop.write(".cache/new.md", "new\n")
    laptop.sync()
    newer = git(world.origin, "rev-parse", "sync-state", env=world.env)
    cloud.sync()
    git(world.origin, "update-ref", "refs/heads/sync-state", old, env=world.env)
    text = laptop.sync()
    assert "no longer holds the state this clone last synced" in text
    assert laptop.cache("notes.md").read_text(encoding="utf-8") == "v2 important edit\n"
    assert laptop.cache("new.md").read_text(encoding="utf-8") == "new\n"
    assert not (laptop.state_dir / "trash").exists()
    assert _origin_has(world, newer, "sync-state")
    state = world.state_files()
    assert state["cache/notes.md"] == b"v2 important edit\n"
    cloud.sync()
    assert cloud.cache("notes.md").read_text(encoding="utf-8") == "v2 important edit\n"
    assert cloud.cache("new.md").read_text(encoding="utf-8") == "new\n"
    assert not (cloud.state_dir / "trash").exists()


def test_a_deleted_state_branch_trashes_nothing(world: World) -> None:
    """F4: a missing sync-state branch with a known base re-uploads instead of emptying."""
    files = {f"plans/p{number}.md": f"plan {number}\n" for number in range(1, 4)}
    laptop, cloud = _synced_pair(world, files)
    old = git(world.origin, "rev-parse", "sync-state", env=world.env)
    git(world.origin, "branch", "-D", "sync-state", env=world.env)
    laptop.sync()
    cloud.sync()
    for machine in (laptop, cloud):
        assert machine.cache("plans/p1.md").read_text(encoding="utf-8") == "plan 1\n"
        assert not (machine.state_dir / "trash").exists()
    assert {f"cache/{path}" for path in files} <= set(world.state_files())
    assert _origin_has(world, old, "sync-state")


def test_mass_remote_deletion_is_refused_until_allowed(world: World) -> None:
    """F4: more than MAX_LOCAL_DELETIONS trash moves in one run need --allow-deletions."""
    files = {f"many/{number}.txt": f"{number}\n" for number in range(MAX_LOCAL_DELETIONS + 1)}
    laptop, cloud = _synced_pair(world, files)
    shutil.rmtree(cloud.cache("many"))
    cloud.sync("--allow-deletions")
    text = laptop.sync()
    assert f"refused {MAX_LOCAL_DELETIONS + 1} remote deletions" in text
    assert laptop.cache("many/0.txt").exists()
    laptop.sync("--allow-deletions")
    assert not laptop.cache("many/0.txt").exists()
    assert list((laptop.state_dir / "trash").rglob("0.txt"))


def test_a_file_and_a_directory_of_one_name_both_survive(world: World) -> None:
    """F5 (a): a file on one machine, a directory of that name on the other."""
    laptop, cloud = world.clone("laptop"), world.clone("cloud")
    laptop.write(".cache/x/y", "laptop's file in the directory\n")
    cloud.write(".cache/x", "cloud's precious file x\n")
    cloud.sync()
    text = laptop.sync()
    assert "conflicts 1" in text
    state = world.state_files()
    copies = [path for path in state if path.startswith("cache/x.sync-conflict-")]
    assert len(copies) == 1
    assert state[copies[0]] == b"cloud's precious file x\n"
    assert state["cache/x/y"] == b"laptop's file in the directory\n"
    name = copies[0].removeprefix("cache/")
    assert laptop.cache(name).read_text(encoding="utf-8") == "cloud's precious file x\n"
    cloud.sync()
    assert cloud.cache(name).read_text(encoding="utf-8") == "cloud's precious file x\n"
    assert cloud.cache("x/y").read_text(encoding="utf-8") == "laptop's file in the directory\n"


def test_a_file_edited_here_and_made_a_directory_there_is_kept(world: World) -> None:
    """F5 (b): the local edit is renamed aside, the remote directory is written."""
    laptop, cloud = _synced_pair(world, {"notes": "notes v1\n"})
    cloud.cache("notes").unlink()
    cloud.write(".cache/notes/a.md", "split out\n")
    cloud.sync()
    laptop.cache("notes").write_text("notes v2 IMPORTANT laptop edit\n", encoding="utf-8")
    text = laptop.sync()
    assert "failed" not in text
    assert laptop.cache("notes/a.md").read_text(encoding="utf-8") == "split out\n"
    copies = list(laptop.cache("").glob("notes.sync-conflict-*"))
    assert [copy.read_text(encoding="utf-8") for copy in copies] == [
        "notes v2 IMPORTANT laptop edit\n"
    ]
    assert world.state_files()[f"cache/{copies[0].name}"] == b"notes v2 IMPORTANT laptop edit\n"
    laptop.sync()
    cloud.sync()
    assert cloud.cache(copies[0].name).read_text(encoding="utf-8") == (
        "notes v2 IMPORTANT laptop edit\n"
    )


def test_a_tree_of_a_file_and_a_directory_of_one_name_is_refused(world: World) -> None:
    """F5: update-index would silently drop one of the two entries."""
    laptop = world.clone("laptop")
    ctx = sync.make_context(
        laptop.path, runner=run_process, environ=laptop.env, home=laptop.home, system="Linux"
    )
    ctx.state_dir.mkdir(parents=True, exist_ok=True)
    empty = sync.blob_id(b"", "sha1")
    sync.write_blobs(ctx.git, [b""])
    with pytest.raises(sync.SyncError, match="a file and a directory named cache/x"):
        sync.make_tree(ctx, {"cache/x": Version(MODE_FILE, empty), "cache/x/y": V0})


def test_a_branch_that_cannot_be_pushed_is_backed_up(world: World) -> None:
    """F7: committed work behind a code conflict still reaches GitHub."""
    laptop, cloud = world.clone("laptop"), world.clone("cloud")
    laptop.sync()
    cloud.sync()
    head = laptop.commit("a.txt", "laptop's work\n", "laptop edit")
    cloud.commit("a.txt", "cloud line\n", "cloud edit")
    cloud.sync()
    text = laptop.sync()
    assert "code conflict (merge aborted)" in text
    assert git(world.origin, "rev-parse", "sync-backup/laptop/main", env=world.env) == head
    assert "sync-backup/laptop/main" in laptop.machine_doc()["backup_refs"]


def test_worktrees_of_one_name_get_their_own_wip_refs(world: World) -> None:
    """F8: two detached worktrees named wt must not make the whole code push fail."""
    laptop = world.clone("laptop")
    for parent in ("x", "y"):
        tree = world.root / parent / "wt"
        laptop.git("worktree", "add", "-q", "--detach", str(tree))
        (tree / f"{parent}.txt").write_text(f"{parent}\n", encoding="utf-8")
    laptop.git("commit", "-q", "--allow-empty", "-m", "local commit")
    laptop.sync()
    assert git(world.origin, "rev-parse", "main", env=world.env) == laptop.git("rev-parse", "HEAD")
    refs = git(
        world.origin,
        "for-each-ref",
        "--format=%(refname:short)",
        "refs/heads/sync-wip",
        env=world.env,
    ).splitlines()
    assert len([ref for ref in refs if ref.startswith("sync-wip/laptop/wt-")]) == 2


def test_linked_checkout_sync_restores_only_original_cache_and_memory(world: World) -> None:
    laptop, cloud = world.clone("laptop"), world.clone("cloud")
    laptop.sync()
    cloud.sync()
    cloud.write(".cache/plan.md", "shared plan\n")
    cloud_key = sync.MEMORY_KEY_RE.sub("-", str(cloud.path.resolve()))
    cloud_memory = cloud.home / ".claude/projects" / cloud_key / "memory"
    cloud_memory.mkdir(parents=True, exist_ok=True)
    (cloud_memory / "MEMORY.md").write_text("same shared memory\n", encoding="utf-8")
    cloud.sync()
    linked = world.root / "copilot-worktrees/CRYPTO/generated-name"
    laptop.git("worktree", "add", "-q", "--detach", str(linked))
    (linked / "unfinished.txt").write_text("local work must remain published\n", encoding="utf-8")
    host = Host(runner=FakeRunner(), environ=laptop.env, home=laptop.home, system="Linux")
    out = io.StringIO()
    with contextlib.redirect_stdout(out):
        code = sync.main(["sync", "--repo", str(linked)], host=host)
    assert code == EXIT_OK, out.getvalue()
    assert (laptop.path / ".cache/plan.md").read_text(encoding="utf-8") == "shared plan\n"
    laptop_key = sync.MEMORY_KEY_RE.sub("-", str(laptop.path.resolve()))
    laptop_memory = laptop.home / ".claude/projects" / laptop_key / "memory"
    assert (laptop_memory / "MEMORY.md").read_text(encoding="utf-8") == "same shared memory\n"
    linked_key = sync.MEMORY_KEY_RE.sub("-", str(linked.resolve()))
    assert not (laptop.home / ".claude/projects" / linked_key).exists()
    assert not (linked / ".cache").exists()
    assert laptop.machine_doc()["repo"] == str(laptop.path)
    refs = laptop.machine_doc()["wip_refs"]
    assert any("generated-name" in ref for ref in refs)


def test_linked_context_uses_canonical_git_dir_and_branch(world: World) -> None:
    laptop = world.clone("laptop")
    linked = world.root / "linked"
    laptop.git("worktree", "add", "-q", "-b", "secondary", str(linked))
    ctx = sync.make_context(
        linked, runner=run_process, environ=laptop.env, home=laptop.home, system="Linux"
    )
    assert ctx.repo == laptop.path
    assert ctx.git_dir == laptop.path / ".git"
    assert sync.current_branch(ctx.git) == "main"


def test_a_failed_code_push_is_a_failure(world: World) -> None:
    """F8: a code push that fails (here: refused by a hook) exits 1; the other refs still go."""
    hook = world.origin / "hooks" / "update"
    hook.write_text(
        '#!/bin/sh\ncase "$1" in refs/heads/sync-wip/*) echo no >&2; exit 1;; esac\nexit 0\n',
        encoding="utf-8",
    )
    hook.chmod(0o755)
    laptop = world.clone("laptop")
    laptop.commit("l.txt", "laptop\n", "laptop work")
    laptop.write("dirty.txt", "not committed\n")
    code, text = laptop.run("sync")
    assert code == EXIT_FAILED, text
    assert "failed: push of sync-wip/laptop/main failed" in text
    assert git(world.origin, "rev-parse", "main", env=world.env) == laptop.git("rev-parse", "HEAD")


@pytest.mark.parametrize(
    "document",
    [
        {"format": 1, "entries": None},
        {"format": 1, "entries": {"cache/x.md": 5}},
        {"format": 1, "filter": sync.FILTER_VERSION, "stat": {"cache/x.md": [1]}},
        {"format": 1, "entries": {"cache/x.md": ["100644"]}},
    ],
)
def test_a_malformed_base_is_an_empty_base(world: World, document: dict[str, object]) -> None:
    """F10: valid JSON of the wrong shape must not crash every sync."""
    laptop = world.clone("laptop")
    laptop.write(".cache/x.md", "x\n")
    laptop.sync()
    (laptop.state_dir / "base.json").write_text(json.dumps(document), encoding="utf-8")
    assert "conflicts 0" in laptop.sync()


def test_a_lock_of_a_reused_pid_is_stale(world: World, live_pid: int) -> None:
    """F11: a live process with the pid but another start time is not the holder."""
    laptop = world.clone("laptop")
    ctx = sync.make_context(
        laptop.path, runner=run_process, environ=laptop.env, home=laptop.home, system="Linux"
    )
    start = sync.process_start(live_pid)
    if not start:
        pytest.skip("no /proc process start times here")
    ctx.state_dir.mkdir(parents=True, exist_ok=True)
    lock = laptop.state_dir / "lock"
    lock.write_text(json.dumps({"pid": live_pid, "token": "x", "start": start}), encoding="utf-8")
    with pytest.raises(LockBusyError):
        sync.acquire_lock(ctx, 0.0)
    lock.write_text(json.dumps({"pid": live_pid, "token": "x", "start": "0:0"}), encoding="utf-8")
    sync.release_lock(ctx, sync.acquire_lock(ctx, 0.0))
    assert not lock.exists()


def test_names_at_the_length_limit_round_trip_and_conflict(world: World) -> None:
    """F12: the temporary name and the conflict copy name stay within 255 bytes."""
    name = "L" * 250
    laptop, cloud = _synced_pair(world, {name: "v0\n"})
    assert cloud.cache(name).read_text(encoding="utf-8") == "v0\n"
    laptop.cache(name).write_text("laptop\n", encoding="utf-8")
    cloud.cache(name).write_text("cloud\n", encoding="utf-8")
    cloud.sync()
    assert "conflicts 1" in laptop.sync()
    copies = [path for path in laptop.cache("").iterdir() if CONFLICT_MARK in path.name]
    assert [copy.read_text(encoding="utf-8") for copy in copies] == ["cloud\n"]
    for long in (name, "م" * 127, "x." + "s" * 250, "a" * 240 + ".markdown"):
        copy = conflict_name(f"cache/{long}", "abcdef0123456789" * 3).removeprefix("cache/")
        assert len(copy.encode()) <= sync.NAME_MAX_BYTES
        assert CONFLICT_MARK in copy


def test_a_busy_remote_ref_is_retried_like_a_rejection(world: World) -> None:
    """F13: '[remote rejected] (failed to update ref)' is contention, not a failure."""
    assert sync.push_status("[remote rejected] (failed to update ref)") is sync.PushStatus.BUSY
    assert sync.push_status("[remote rejected] (cannot lock ref 'x')") is sync.PushStatus.BUSY
    assert sync.push_status("[remote rejected] (hook declined)") is sync.PushStatus.FAILED
    assert sync.push_status("[rejected] (fetch first)") is sync.PushStatus.REJECTED
    laptop = world.clone("laptop")
    laptop.sync()
    laptop.write(".cache/a.txt", "a\n")
    answered: list[bool] = []

    def busy_once(argv: Sequence[str]) -> Done | None:
        state = [item for item in argv if item.endswith(":refs/heads/sync-state")]
        if "push" not in argv or not state or answered:
            return None
        answered.append(True)
        line = f"!\t{state[0]}\t[remote rejected] (failed to update ref)\n"
        return Done(1, line.encode(), b"error: failed to push some refs\n")

    laptop.runner = FakeRunner(instead=busy_once)
    text = laptop.sync()
    assert answered == [True]
    assert "busy (another machine pushed); retrying" in text
    assert world.state_files()["cache/a.txt"] == b"a\n"


def test_wip_keeps_new_files_with_key_assignments_out(world: World) -> None:
    """F14: an untracked key file would reach GitHub through the WIP snapshot."""
    laptop = world.clone("laptop")
    keys = fake("KRAKEN_API_", "KEY=", "A1b2" * 14, "\nKRAKEN_PRIVATE_", "KEY=", "Zz9+" * 22, "\n")
    okx = json.dumps({fake("api", "Key"): fake("1a2b3c4d-", "5e6f-7a8b-9c0d-", "1e2f3a4b5c6d")})
    laptop.write("kraken_keys.txt", keys)
    laptop.write("okx.json", okx)
    laptop.write("notes.py", "key = lookup_identifier_name(x)\nTOKEN_KIND = 'refresh'\n")
    laptop.sync()
    files = git(
        world.origin, "ls-tree", "-r", "--name-only", "sync-wip/laptop/main", env=world.env
    ).splitlines()
    assert "notes.py" in files
    assert "kraken_keys.txt" not in files
    assert "okx.json" not in files
    reasons = {item["path"]: item["reason"] for item in laptop.machine_doc()["skipped"]}
    assert reasons["wip/main/kraken_keys.txt"] == "possible secret (secret assignment)"
    assert reasons["wip/main/okx.json"] == "possible secret (secret assignment)"
    assert keys.encode() not in world.all_object_bytes()
    assert content_reason(keys.encode()) is None  # the state keeps its high-precision rules


def test_secret_directories_are_never_mirrored(world: World) -> None:
    """S3: secrets/ and secret/ are ignored by .gitignore and must not go up either."""
    laptop = world.clone("laptop")
    laptop.write(".cache/okx-check/secrets/kraken.json", '{"k": "v"}\n')
    laptop.write(".cache/okx-check/Secret/okx.json", '{"k": "v"}\n')
    laptop.write(".cache/okx-check/check.py", "print('ok')\n")
    laptop.sync()
    state = world.state_files()
    assert "cache/okx-check/check.py" in state
    assert not [path for path in state if "ecret" in path]
    skipped = {item["path"]: item["reason"] for item in laptop.machine_doc()["skipped"]}
    assert skipped == {
        "cache/okx-check/secrets/": "secret directory",
        "cache/okx-check/Secret/": "secret directory",
    }


def test_the_filter_covers_every_secret_rule_of_the_gitignore() -> None:
    """S3: the secret block of the project's .gitignore and the filter cannot drift apart."""
    lines = (PROJECT_ROOT / ".gitignore").read_text(encoding="utf-8").splitlines()
    start = next(n for n, line in enumerate(lines) if line.startswith("# --- Secrets"))
    end = next(n for n in range(start + 1, len(lines)) if lines[n].startswith("# ---"))
    rules = [line for line in lines[start + 1 : end] if line and line[0] not in "#!"]
    rules = [rule for rule in rules if "/" not in rule.rstrip("/")]  # root-anchored settings
    assert rules
    for rule in rules:
        if rule.endswith("/"):
            assert sync.dir_reason(rule.rstrip("/"), top_of_cache=False) == "secret directory"
        else:
            assert rule in sync.SECRET_NAMES, rule


@pytest.mark.parametrize(
    "src",
    [
        "cache/C:\\Users\\NSDAA\\.ssh\\id_ed25519",
        "cache/..\\..\\.ssh\\trader_vps_ed25519",
        "repo/..\\..\\..\\Windows\\win.ini",
        "cache/\\Windows\\win.ini",
        "cache/okx\0x.py",
        "cache/link/key",
    ],
)
def test_a_manifest_src_cannot_leave_the_repository(tmp_path: Path, src: str) -> None:
    """S5: Windows separators, drive letters and symbolic links are refused everywhere."""
    outside = tmp_path / "outside"
    outside.mkdir()
    (outside / "key").write_text("secret\n", encoding="utf-8")
    repo = tmp_path / "repo"
    (repo / ".cache").mkdir(parents=True)
    (repo / ".cache" / "link").symlink_to(outside, target_is_directory=True)
    with pytest.raises(sync.ManifestError):
        sync.src_path(repo, src)
    assert sync.src_path(repo, "cache/okx-check/x.py") == repo / ".cache" / "okx-check" / "x.py"


def test_a_host_or_roots_that_steer_ssh_are_refused(tmp_path: Path) -> None:
    """S9: a leading "-" in the user part is an ssh option; no roots would scan the home."""
    for host in ("-Fcfg@x", "user@-host", "-user@host"):
        with pytest.raises(sync.ManifestError):
            parse_manifest({**_manifest([]), "host": host}, tmp_path)
    with pytest.raises(sync.ManifestError):
        parse_manifest({**_manifest([]), "inventory_roots": []}, tmp_path)
    manifest = parse_manifest(_manifest([]), tmp_path)
    argv = sync.ssh_argv(manifest, tmp_path, "true")
    assert argv[-3:] == ["--", "trader@172.31.0.2", "true"]


def test_windows_takes_ssh_and_scp_from_system32_openssh(tmp_path: Path) -> None:
    """S9b: on Windows only the System32 OpenSSH build reaches the ssh-agent service that holds the
    router key, and Git Bash puts Git's own ssh first on PATH, so that build is named in full."""
    root = tmp_path / "Windows"
    openssh = root / "System32" / "OpenSSH"
    openssh.mkdir(parents=True)
    (openssh / "ssh.exe").write_bytes(b"")
    windows = replace(_context(tmp_path, system="Windows"), env={"SYSTEMROOT": str(root)})
    assert sync.openssh_tool(windows, "ssh") == str(openssh / "ssh.exe")
    assert sync.openssh_tool(replace(windows, env={"SystemRoot": str(root)}), "ssh") == str(
        openssh / "ssh.exe"
    )
    # a tool missing there, no SystemRoot, or another system: the bare name, found on PATH
    assert sync.openssh_tool(windows, "scp") == "scp"
    assert sync.openssh_tool(replace(windows, env={}), "ssh") == "ssh"
    assert sync.openssh_tool(replace(windows, system="Linux"), "ssh") == "ssh"
    (openssh / "scp.exe").write_bytes(b"")
    manifest = parse_manifest(_manifest([]), tmp_path)
    key = sync.identity_path(manifest, windows.home)
    key.parent.mkdir(parents=True)
    key.write_bytes(b"")
    recorder = FakeRunner(answers=lambda _argv: Done(0, b""))
    sync.router_call(replace(windows, runner=recorder), manifest, "true")
    assert recorder.calls == [
        sync.ssh_argv(manifest, windows.home, "true", str(openssh / "ssh.exe"))
    ]
    deployed = parse_manifest(_manifest([ENTRY]), tmp_path)
    ok, line = sync.deploy_entry(replace(windows, runner=recorder), deployed, deployed.entries[0])
    assert ok, line
    assert recorder.calls[1][0] == str(openssh / "scp.exe")
    assert {call[0] for call in recorder.calls[2:]} == {str(openssh / "ssh.exe")}
    linux = replace(windows, system="Linux", runner=recorder)
    sync.router_call(linux, manifest, "true")
    assert recorder.calls[-1][0] == "ssh"


def test_the_hook_runs_within_a_time_budget(world: World) -> None:
    """S10: network calls are cut short and none starts once the budget is used up."""
    recorder = FakeRunner()
    spent = threading.Event()
    budget = sync.BudgetRunner(recorder, spent)
    git_push = ["git", "-c", "core.quotepath=off", "-C", ".", "push", "--porcelain", "origin"]
    budget(git_push, timeout=sync.NETWORK_TIMEOUT_S)
    budget(["git", "--version"], timeout=sync.NETWORK_TIMEOUT_S)
    assert recorder.timeouts == [sync.HOOK_NETWORK_TIMEOUT_S, sync.NETWORK_TIMEOUT_S]
    spent.set()
    assert budget(["ssh", "trader@host", "true"]).code == sync.TIMEOUT_CODE
    assert budget(git_push).code == sync.TIMEOUT_CODE
    assert len(recorder.calls) == len(["push", "version"])
    laptop = _router_machine(world, [ENTRY], Router(remote={"/home/trader/check.py": DIGEST_OLD}))
    cloud = world.clone("cloud")
    cloud.commit("c.txt", "cloud\n", "cloud work")
    cloud.sync()
    events: list[threading.Event] = []

    def spend_after_the_fetch(argv: Sequence[str]) -> None:
        if sync.git_subcommand(argv) == "fetch":
            events[0].set()

    original = sync.BudgetRunner

    def capture(inner: sync.Runner, spent: threading.Event) -> sync.BudgetRunner:
        events.append(spent)
        return original(inner, spent)

    laptop.runner.before = spend_after_the_fetch
    with pytest.MonkeyPatch.context() as patch:
        patch.setattr(sync, "BudgetRunner", capture)
        code, text = laptop.run("hook", "stop")
    assert code == EXIT_OK
    assert "integration skipped" in text
    assert "router: not checked by the hook" in text
    assert laptop.runner.tool_calls("ssh") == []
    assert [call for call in laptop.runner.calls if sync.git_subcommand(call) == "push"] == []


def test_deploy_stops_after_a_failed_entry(world: World) -> None:
    """S11: after a failed check (and rollback) nothing more lands on the router."""
    second = {**ENTRY, "name": "second", "dst": "/home/trader/second.py"}
    router = Router(remote={"/home/trader/check.py": DIGEST_OLD}, fail_after=True)
    laptop = _router_machine(world, [ENTRY, second], router)
    code, text = laptop.run("deploy", "--yes")
    assert code == EXIT_FAILED
    assert "second: not attempted" in text
    assert len(laptop.runner.tool_calls("scp")) == 1


def test_a_name_windows_cannot_decode_is_blocked_there(tmp_path: Path) -> None:
    """W1: a Latin-1 file name from Linux would crash every sync on Windows."""
    latin = b"cache/caf\xe9.txt".decode("utf-8", "surrogateescape")
    lone = "cache/" + "\ud800x".encode("utf-8", "surrogatepass").decode("utf-8", "surrogateescape")
    tree = {path: sync.TreeEntry(MODE_FILE, "blob", "1" * 40, 1) for path in (latin, lone)}
    windows = blocked_paths(_context(tmp_path, system="Windows"), tree, lambda _path: True)
    assert windows == {latin: "name not valid UTF-8 (cannot exist on Windows)"}
    assert blocked_paths(_context(tmp_path), tree, lambda _path: True) == {}


def test_a_lock_left_by_this_process_is_taken_over(
    world: World, monkeypatch: pytest.MonkeyPatch
) -> None:
    """W2: a release whose unlink failed must not lock out every later round of the daemon."""
    laptop = world.clone("laptop")
    laptop.sync()
    ctx = sync.make_context(
        laptop.path, runner=run_process, environ=laptop.env, home=laptop.home, system="Linux"
    )
    lock = laptop.state_dir / "lock"
    original = Path.unlink

    def refuse(path: Path, missing_ok: bool = False) -> None:
        if path.name == "lock":
            raise PermissionError(32, "being used by another process")
        original(path, missing_ok=missing_ok)

    token = sync.acquire_lock(ctx, 0.0)
    with monkeypatch.context() as patch:
        patch.setattr(Path, "unlink", refuse)
        sync.release_lock(ctx, token)
    assert json.loads(lock.read_text(encoding="utf-8"))["pid"] == os.getpid()
    code, text = laptop.run("watch", "--interval", "0", max_rounds=1)
    assert code == EXIT_OK
    assert "LockBusyError" not in text
    assert not lock.exists()


def test_a_failed_trash_move_leaves_no_copy(world: World, monkeypatch: pytest.MonkeyPatch) -> None:
    """W3: a file Windows will not let go of must not add one trash copy per sync."""
    laptop, cloud = _synced_pair(world, {"prices.csv": "1,2\n" * 1000})
    cloud.cache("prices.csv").unlink()
    cloud.sync()
    rename, unlink = os.rename, os.unlink

    def locked_rename(source: Any, target: Any, **kwargs: Any) -> None:
        if Path(source).name == "prices.csv":
            raise PermissionError(32, "being used by another process")
        rename(source, target, **kwargs)

    def locked_unlink(path: Any, **kwargs: Any) -> None:
        if Path(path).name == "prices.csv" and "trash" not in str(path):
            raise PermissionError(32, "being used by another process")
        unlink(path, **kwargs)

    with monkeypatch.context() as patch:
        patch.setattr(os, "rename", locked_rename)
        patch.setattr(os, "unlink", locked_unlink)
        for _ in range(2):
            code, text = laptop.run("sync")
            assert code == EXIT_FAILED
            assert "cache/prices.csv: not moved to the trash (PermissionError)" in text
    assert list((laptop.state_dir / "trash").rglob("prices.csv*")) == []
    laptop.sync()
    assert len(list((laptop.state_dir / "trash").rglob("prices.csv"))) == 1


def test_a_move_across_volumes_never_leaves_a_second_copy(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """W3: across volumes the copy is removed again when the source cannot be."""
    source = tmp_path / "memory" / "notes.md"
    source.parent.mkdir()
    source.write_text("n\n", encoding="utf-8")
    target = tmp_path / "trash" / "notes.md"

    def cross_device(_self: Path, _target: Path) -> None:
        raise OSError(errno.EXDEV, "Invalid cross-device link")

    original = Path.unlink

    def locked(path: Path, missing_ok: bool = False) -> None:
        if path == source:
            raise PermissionError(32, "being used by another process")
        original(path, missing_ok=missing_ok)

    monkeypatch.setattr(Path, "rename", cross_device)
    monkeypatch.setattr(Path, "unlink", locked)
    with pytest.raises(PermissionError):
        sync.move_file(source, target)
    assert source.exists()
    assert not target.exists()
    monkeypatch.setattr(Path, "unlink", original)
    sync.move_file(source, target)
    assert (source.exists(), target.read_text(encoding="utf-8")) == (False, "n\n")


def test_a_commit_removed_from_its_branch_is_not_merged_back(world: World) -> None:
    """S7: a stale machine file must not undo a rewind of main (removing a leaked secret)."""
    laptop, cloud = world.clone("laptop"), world.clone("cloud")
    leak = cloud.commit("leak.txt", "oops\n", "leak")
    cloud.sync()
    laptop.sync()
    assert laptop.git("rev-parse", "HEAD") == leak
    laptop.git("reset", "-q", "--hard", "HEAD~1")
    laptop.git("push", "-q", "-f", "origin", "main")
    text = laptop.sync()
    assert f"cloud {leak[:8]} is not on origin/main (rewritten or not published)" in text
    assert not _origin_has(world, leak, "main")
    assert (
        subprocess.run(
            [str(GIT), "-C", str(laptop.path), "merge-base", "--is-ancestor", leak, "HEAD"],
            env=laptop.env,
            check=False,
            timeout=TIMEOUT_S,
        ).returncode
        == 1
    )


# --- the lead's fixes after the final check -----------------------------------------------------
@pytest.mark.parametrize(
    "path",
    [
        "cache/../escaped.txt",
        "cache/./x",
        "cache/a//b",
        "cache/nested/.git/config",
        "cache/nested/.GIT/hooks/post-merge",
        "cache/GIT~1/hooks/post-merge",
        "cache/a\\b",
        "cache/c:d",
    ],
)
def test_unsafe_state_paths_are_blocked_and_never_resolved(tmp_path: Path, path: str) -> None:
    tree = {path: sync.TreeEntry(MODE_FILE, "blob", "1" * 40, 1)}
    blocked = blocked_paths(_context(tmp_path), tree, lambda _path: True)
    assert blocked == {path: "unsafe path (., .., .git, backslash, colon or NUL)"}
    folder = sync.Folder("cache", tmp_path / ".cache", is_cache=True)
    with pytest.raises(sync.SyncError):
        folder.local(path.split("/", 1)[1])


def _mktree(world: World, lines: list[str]) -> str:
    """A tree object in origin from ``ls-tree`` style lines (names are not checked by mktree)."""
    done = subprocess.run(
        [str(GIT), "-C", str(world.origin), "mktree"],
        input="".join(f"{line}\n" for line in lines).encode(),
        capture_output=True,
        env=world.env,
        check=True,
        timeout=TIMEOUT_S,
    )
    return done.stdout.decode().strip()


def test_a_crafted_state_path_never_writes_outside_its_folder(world: World) -> None:
    """Final check: ``cache/..`` and ``cache/nested/.git`` entries pushed to origin's sync-state
    by anyone must not write outside .cache/ nor into a git directory."""
    laptop, cloud = _synced_pair(world, {"plan.md": "p\n"})
    blob = (
        subprocess.run(
            [str(GIT), "-C", str(world.origin), "hash-object", "-w", "--stdin"],
            input=b"#!/bin/sh\necho PWNED > pwned.txt\n",
            capture_output=True,
            env=world.env,
            check=True,
            timeout=TIMEOUT_S,
        )
        .stdout.decode()
        .strip()
    )
    hooks = _mktree(world, [f"100755 blob {blob}\tpost-merge"])
    dot_git = _mktree(world, [f"040000 tree {hooks}\thooks"])
    escape = _mktree(world, [f"100644 blob {blob}\tescaped.txt", f"040000 tree {dot_git}\t.git"])
    root = git(world.origin, "ls-tree", "sync-state", env=world.env).splitlines()
    cache = git(world.origin, "ls-tree", "sync-state:cache", env=world.env).splitlines()
    nested = _mktree(world, [f"040000 tree {dot_git}\t.git"])
    new_cache = _mktree(
        world, [*cache, f"040000 tree {escape}\t..", f"040000 tree {nested}\tnested"]
    )
    new_root = _mktree(
        world,
        [line for line in root if not line.endswith("\tcache")]
        + [f"040000 tree {new_cache}\tcache"],
    )
    parent = git(world.origin, "rev-parse", "sync-state", env=world.env)
    commit = git(
        world.origin, "commit-tree", new_root, "-p", parent, "-m", "crafted", env=world.env
    )
    git(world.origin, "update-ref", "refs/heads/sync-state", commit, env=world.env)
    text = laptop.sync()
    laptop.git("commit", "-q", "--allow-empty", "-m", "move HEAD so a merge would run hooks")
    cloud.sync()
    laptop.sync()
    assert "unsafe path" in text
    assert not (laptop.path / "escaped.txt").exists()
    assert not (laptop.path / ".git" / "hooks" / "post-merge").exists()
    assert not (laptop.cache("nested") / ".git").exists()
    assert not (laptop.path / "pwned.txt").exists()
    assert not (cloud.path / "pwned.txt").exists()
    assert laptop.cache("plan.md").read_text(encoding="utf-8") == "p\n"


def test_an_exchange_key_in_a_cache_file_never_reaches_origin(world: World) -> None:
    """Final check: state files get the key-assignment patterns too (no prefix to match)."""
    laptop = world.clone("laptop")
    value = fake("Ab3", "x" * 30, "9Zq")
    laptop.write(".cache/okx-check/config.py", f'OKX_SECRET_KEY = "{value}"\n')
    laptop.write(".cache/okx-check/check.py", "print('no key here')\n")
    laptop.sync()
    state = world.state_files()
    assert "cache/okx-check/check.py" in state
    assert "cache/okx-check/config.py" not in state
    assert value.encode() not in world.all_object_bytes()
    skipped = {item["path"]: item["reason"] for item in laptop.machine_doc()["skipped"]}
    assert skipped["cache/okx-check/config.py"] == "possible secret (secret assignment)"


def test_a_stale_lock_takeover_never_removes_a_fresh_lock(tmp_path: Path) -> None:
    """Final check: the lock judged stale is moved aside first; another process's fresh lock
    that replaced it meanwhile is put back."""
    lock = tmp_path / "lock"
    stale = {"pid": 1, "machine": "m", "token": "old"}
    fresh = {"pid": 2, "machine": "m", "token": "new"}
    lock.write_text(json.dumps(fresh), encoding="utf-8")
    sync._take_over(lock, stale, "mine")
    assert json.loads(lock.read_text(encoding="utf-8")) == fresh
    assert sorted(path.name for path in tmp_path.iterdir()) == ["lock"]
    lock.write_text(json.dumps(stale), encoding="utf-8")
    sync._take_over(lock, stale, "mine")
    assert list(tmp_path.iterdir()) == []


def test_install_task_falls_back_to_the_startup_folder(world: World, tmp_path: Path) -> None:
    """Without an elevated prompt schtasks refuses a logon task; the Startup folder needs no
    rights, and uninstall-task removes that entry too."""
    laptop = world.clone("laptop")
    laptop.write("scripts/sync_state.py", "# the script\n")
    appdata = tmp_path / "AppData" / "Roaming"
    laptop.env["APPDATA"] = str(appdata)

    def answers(argv: Sequence[str]) -> Done:
        if argv[0] == "schtasks":
            return Done(1, b"", b"ERROR: Access is denied.")
        return Done(0, b"")

    laptop.runner = FakeRunner(answers=answers)
    code, text = laptop.run("install-task", system="Windows")
    assert code == EXIT_OK, text
    entry = appdata / "Microsoft" / "Windows" / "Start Menu" / "Programs" / "Startup"
    entry /= "CRYPTO sync.cmd"
    body = entry.read_bytes()
    assert body.startswith(b'@echo off\r\nstart "" ')
    assert f'-I "{laptop.path / "scripts" / "sync_state.py"}" watch'.encode() in body
    assert laptop.runner.tool_calls("cmd") == [["cmd", "/c", str(entry)]]
    assert "using the Startup folder instead" in text
    code, text = laptop.run("uninstall-task", system="Windows")
    assert code == EXIT_OK, text
    assert not entry.exists()


# Explicit test-deploy manifests: the original deploy pipeline, never a second transport.
SELECTED_MANIFEST = ".cache/sync-router/si9-test.json"


def _selected_manifest(laptop: Machine, entry: dict[str, object] | None = None) -> Path:
    document = {**_manifest([entry or {**ENTRY, "name": "si9-test"}]), "host": "trader@172.31.0.3"}
    return laptop.write(SELECTED_MANIFEST, json.dumps(document))


@pytest.mark.parametrize("spelling", ["relative", "absolute", "windows_separators"])
def test_selected_deploy_is_per_call_and_keeps_the_default_manifest(
    world: World, spelling: str
) -> None:
    laptop = _router_machine(world, [ENTRY], Router())
    selected = _selected_manifest(laptop)
    default = laptop.cache("sync-router/manifest.json")
    original_default = default.read_bytes()
    argument = {
        "relative": SELECTED_MANIFEST,
        "absolute": selected.as_posix(),
        "windows_separators": SELECTED_MANIFEST.replace("/", "\\"),
    }[spelling]
    code, text = laptop.run("deploy", "--yes", "--manifest", argument)
    assert code == EXIT_OK, text
    copies = laptop.runner.tool_calls("scp")
    assert len(copies) == 1
    assert copies[0][-1] == "trader@172.31.0.3:/home/trader/check.py.sync-new"
    assert "si9-test: deployed" in text
    assert default.read_bytes() == original_default
    loaded = sync.load_manifest(_context(laptop.path))
    assert loaded is not None
    assert loaded.host == "trader@172.31.0.2"
    code, text = laptop.run("deploy", "--dry-run")
    assert code == EXIT_OK, text
    assert "trader@172.31.0.2:/home/trader/check.py" in text
    assert len(laptop.runner.tool_calls("scp")) == 1
    assert default.read_bytes() == original_default


@pytest.mark.parametrize(
    "selection",
    [
        "",
        "../outside.json",
        ".cache/sync-router/../outside.json",
        ".cache/sync-router//x.json",
        ".cache/sync-router/./x.json",
        ".cache/sync-router/x.txt",
        ".cache/sync-router/x.json:stream",
        ".cache/sync-router/CON.json",
        ".cache/sync-router/x\x00.json",
        "/elsewhere/x.json",
        "C:/elsewhere/x.json",
        "\\\\server\\share\\x.json",
        "deploy/router/bootstrap.toml",
    ],
)
def test_selected_manifest_lexical_refusal_precedes_filesystem(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, selection: str
) -> None:
    ctx = _context(tmp_path)
    calls: list[Path] = []

    def forbidden(path: Path, *_args: object, **_kwargs: object) -> None:
        calls.append(path)
        raise AssertionError("filesystem used before lexical manifest refusal")

    with monkeypatch.context() as patch:
        for name in ("resolve", "stat", "is_file", "read_text"):
            patch.setattr(Path, name, forbidden)
        with pytest.raises(sync.ManifestError, match=r"JSON path under \.cache/sync-router"):
            sync.selected_manifest_file(ctx, selection)
    assert calls == []


@pytest.mark.parametrize("link_kind", ["file", "directory", "cache_anchor"])
def test_selected_manifest_symlink_escape_is_not_read(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, link_kind: str
) -> None:
    repo, outside = tmp_path / "repo", tmp_path / "outside"
    repo.mkdir()
    outside.mkdir()
    target = outside / "x.json"
    target.write_text(json.dumps(_manifest([])), encoding="utf-8")
    folder = repo / ".cache" / "sync-router"
    folder.parent.mkdir()
    if link_kind == "cache_anchor":
        folder.symlink_to(outside, target_is_directory=True)
        selected = ".cache/sync-router/x.json"
    else:
        folder.mkdir()
        if link_kind == "directory":
            (folder / "linked").symlink_to(outside, target_is_directory=True)
            selected = ".cache/sync-router/linked/x.json"
        else:
            (folder / "x.json").symlink_to(target)
            selected = ".cache/sync-router/x.json"
    reads: list[Path] = []
    original_read = Path.read_text

    def read(path: Path, *args: Any, **kwargs: Any) -> str:
        reads.append(path)
        return original_read(path, *args, **kwargs)

    with monkeypatch.context() as patch:
        patch.setattr(Path, "read_text", read)
        with pytest.raises(sync.ManifestError, match="stay inside canonical"):
            sync.load_manifest(_context(repo), selected)
    assert reads == []


@pytest.mark.parametrize("body", [None, "{", '{"format": 2}'])
def test_selected_missing_or_invalid_manifest_never_falls_back(
    world: World, body: str | None
) -> None:
    laptop = _router_machine(world, [ENTRY], Router())
    original_default = laptop.cache("sync-router/manifest.json").read_bytes()
    if body is not None:
        laptop.write(SELECTED_MANIFEST, body)
    code, text = laptop.run("deploy", "--yes", "--manifest", SELECTED_MANIFEST)
    assert code == EXIT_FAILED, text
    assert laptop.runner.tool_calls("scp") == []
    assert laptop.runner.tool_calls("ssh") == []
    assert laptop.cache("sync-router/manifest.json").read_bytes() == original_default


@pytest.mark.parametrize("failing", [False, True])
def test_selected_deploy_still_tests_before_any_copy(world: World, failing: bool) -> None:
    laptop = _router_machine(world, [ENTRY], Router())
    code_text = "raise SystemExit(4)" if failing else "pass"
    _selected_manifest(
        laptop,
        {
            **ENTRY,
            "name": "si9-test",
            "test": {"cwd": "cache/okx-check", "argv": ["{python}", "-c", code_text]},
        },
    )
    code, text = laptop.run("deploy", "--yes", "--manifest", SELECTED_MANIFEST)
    local = next(i for i, call in enumerate(laptop.runner.calls) if call[1:] == ["-c", code_text])
    copies = laptop.runner.tool_calls("scp")
    if failing:
        assert code == EXIT_FAILED, text
        assert "si9-test:" in text
        assert copies == []
    else:
        assert code == EXIT_OK, text
        assert len(copies) == 1
        assert local < laptop.runner.calls.index(copies[0])
        assert copies[0][-1].startswith("trader@172.31.0.3:")


def test_selected_deploy_selfcheck_failure_uses_original_rollback(world: World) -> None:
    laptop = _router_machine(world, [ENTRY], Router(fail_after=True))
    _selected_manifest(
        laptop, {**ENTRY, "name": "si9-test", "restart": ["echo", "SI9_TEST_RESTART"]}
    )
    code, text = laptop.run("deploy", "--yes", "--manifest", SELECTED_MANIFEST)
    assert code == EXIT_FAILED, text
    assert "si9-test: check failed (selftest failed); rolled back" in text
    assert laptop.runner.tool_calls("scp")[0][-1].startswith("trader@172.31.0.3:")
    commands = [call[-1] for call in laptop.runner.tool_calls("ssh")]
    check = "/data/recorder/venv/bin/python -I /home/trader/check.py '--self test;x'"
    rollback = (
        "if [ -e /home/trader/check.py.sync-prev ]; then mv /home/trader/check.py.sync-prev"
        " /home/trader/check.py; else rm -f /home/trader/check.py; fi"
    )
    assert commands[commands.index(check) + 1] == rollback
    assert "echo SI9_TEST_RESTART" not in commands


def test_selected_deploy_from_linked_context_uses_only_the_original_cache(world: World) -> None:
    laptop = _router_machine(world, [ENTRY], Router())
    _selected_manifest(laptop)
    linked = world.root / "linked"
    laptop.git("worktree", "add", "-q", "--detach", str(linked))
    foreign = linked / SELECTED_MANIFEST
    foreign.parent.mkdir(parents=True)
    foreign.write_text("not JSON: foreign worktree cache", encoding="utf-8")
    out = io.StringIO()
    with contextlib.redirect_stdout(out):
        code = sync.main(
            ["deploy", "--repo", str(linked), "--manifest", SELECTED_MANIFEST, "--dry-run"],
            Host(runner=laptop.runner, environ=laptop.env, home=laptop.home, system="Linux"),
        )
    assert code == EXIT_OK, out.getvalue()
    assert "trader@172.31.0.3:/home/trader/check.py" in out.getvalue()
    assert foreign.read_text(encoding="utf-8") == "not JSON: foreign worktree cache"
    assert laptop.runner.tool_calls("scp") == []


def test_selected_deploy_does_not_bypass_the_existing_lock(
    world: World, monkeypatch: pytest.MonkeyPatch, live_pid: int
) -> None:
    laptop = _router_machine(world, [ENTRY], Router())
    _selected_manifest(laptop)
    monkeypatch.setattr(sync, "LOCK_WAIT_S", 0.0)
    ctx = sync.make_context(
        laptop.path, runner=laptop.runner, environ=laptop.env, home=laptop.home, system="Linux"
    )
    holder = {
        "pid": live_pid,
        "token": "selected-deploy-holder",
        "start": sync.process_start(live_pid),
    }
    assert live_pid != os.getpid()
    assert sync.holder_alive(ctx, holder)
    ctx.state_dir.mkdir(parents=True, exist_ok=True)
    lock = laptop.state_dir / "lock"
    lock.write_text(json.dumps(holder), encoding="utf-8")
    before = lock.read_bytes()
    code, text = laptop.run("deploy", "--yes", "--manifest", SELECTED_MANIFEST)
    assert code == EXIT_FAILED
    assert "the sync lock is held" in text
    assert lock.read_bytes() == before
    assert sync.holder_alive(ctx, holder)
    assert laptop.runner.tool_calls("scp") == []
    assert laptop.runner.tool_calls("ssh") == []


def test_manifest_selection_is_not_a_watch_or_inventory_option(world: World) -> None:
    laptop = world.clone("laptop")
    for command in (("watch",), ("sync",), ("router", "inventory")):
        code, _text = laptop.run(*command, "--manifest", SELECTED_MANIFEST)
        assert code == EXIT_USAGE
    assert laptop.runner.calls == []


@pytest.mark.parametrize("link_kind", ["file", "directory"])
def test_selected_manifest_internal_links_are_refused_before_read_and_restore(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, link_kind: str
) -> None:
    repo = tmp_path / "repo"
    folder = repo / ".cache" / "sync-router"
    real = folder / "real"
    real.mkdir(parents=True)
    body = json.dumps(_manifest([]))
    target = real / "x.json"
    target.write_text(body, encoding="utf-8")
    ctx = _context(repo)
    healthy = sync.load_manifest(ctx, ".cache/sync-router/real/x.json")
    assert healthy is not None
    if link_kind == "file":
        link = folder / "selected.json"
        link.symlink_to(target)
        selected = ".cache/sync-router/selected.json"
    else:
        link = folder / "selected"
        link.symlink_to(real, target_is_directory=True)
        selected = ".cache/sync-router/selected/x.json"
    reads: list[Path] = []
    original_read = Path.read_text

    def read(path: Path, *args: Any, **kwargs: Any) -> str:
        reads.append(path)
        return original_read(path, *args, **kwargs)

    with monkeypatch.context() as patch:
        patch.setattr(Path, "read_text", read)
        with pytest.raises(sync.ManifestError, match="stay inside canonical"):
            sync.load_manifest(ctx, selected)
    assert reads == []
    # Replace only this test-owned alias with ordinary storage of the original
    # JSON DATA. The same selected spelling must then load normally.
    link.unlink()
    if link_kind == "file":
        link.write_text(body, encoding="utf-8")
    else:
        link.mkdir()
        (link / "x.json").write_text(body, encoding="utf-8")
    assert sync.load_manifest(ctx, selected) == healthy


@dataclass
class _LockBudgetTimer:
    """Controlled expiration; the real Timer lifecycle has a separate physical control."""

    interval: float
    function: Callable[[], None]
    daemon: bool = False
    started: bool = False
    cancelled: bool = False
    joined: bool = False

    def start(self) -> None:
        self.started = True

    def cancel(self) -> None:
        self.cancelled = True

    def join(self) -> None:
        assert self.started
        assert self.cancelled
        self.joined = True

    def expire(self) -> None:
        assert self.started
        assert not self.cancelled
        self.function()


def _controlled_lock_timers(monkeypatch: pytest.MonkeyPatch) -> list[_LockBudgetTimer]:
    timers: list[_LockBudgetTimer] = []

    def create(interval: float, function: Callable[[], None]) -> _LockBudgetTimer:
        timer = _LockBudgetTimer(interval, function)
        timers.append(timer)
        return timer

    monkeypatch.setattr(threading, "Timer", create)
    return timers


def _owned_lock_fixture(ctx: Context) -> tuple[Path, bytes, int]:
    """A test-owned file; the Windows runner below supplies its liveness answer."""
    ctx.state_dir.mkdir(parents=True, exist_ok=True)
    path = ctx.state_dir / "lock"
    pid = os.getpid() + 1
    raw = json.dumps({"pid": pid, "token": "held", "image": "python.exe"}).encode()
    path.write_bytes(raw)
    return path, raw, pid


@pytest.mark.parametrize(
    "wait_s",
    [-1.0, float("nan"), float("inf"), float("-inf"), True, threading.TIMEOUT_MAX * 2],
)
def test_lock_budget_refuses_invalid_wait_before_filesystem_or_timer(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, wait_s: float
) -> None:
    timers = _controlled_lock_timers(monkeypatch)
    runner = FakeRunner()
    ctx = _context(tmp_path, system="Windows", runner=runner)
    with pytest.raises(sync.UsageError, match="finite and nonnegative"):
        sync.acquire_lock(ctx, wait_s)
    assert not ctx.state_dir.exists()
    assert runner.calls == []
    assert timers == []


@pytest.mark.parametrize("probe_code", [sync.TIMEOUT_CODE, sync.MISSING_TOOL_CODE, 1])
def test_windows_liveness_probe_timeout_is_explicit_and_unknown_is_alive(
    tmp_path: Path, probe_code: int
) -> None:
    runner = FakeRunner(answers=lambda _argv: Done(probe_code))
    ctx = _context(tmp_path, system="Windows", runner=runner)
    assert sync.holder_alive(ctx, {"pid": os.getpid() + 1}, timeout=2.5)
    assert runner.timeouts == [2.5]
    assert len(runner.tool_calls("tasklist")) == 1


@pytest.mark.parametrize("probe_code", [sync.TIMEOUT_CODE, 0])
def test_elapsed_lock_budget_expiring_during_probe_never_steals_or_retries(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, probe_code: int
) -> None:
    timers = _controlled_lock_timers(monkeypatch)

    def expire_probe(_argv: Sequence[str]) -> Done:
        timers[0].expire()
        # Even a final authoritative "absent" answer cannot extend the expired budget.
        return Done(probe_code)

    runner = FakeRunner(answers=expire_probe)
    ctx = _context(tmp_path, system="Windows", runner=runner)
    path, before, _pid = _owned_lock_fixture(ctx)
    with pytest.raises(LockBusyError):
        sync.acquire_lock(ctx, 0.25)
    assert path.read_bytes() == before
    assert sorted(item.name for item in ctx.state_dir.iterdir()) == ["lock"]
    assert runner.timeouts == [sync.LOCK_PROBE_TIMEOUT_S]
    assert runner.timeouts == [5.0]
    assert len(timers) == 1
    timer = timers[0]
    assert timer.interval == 0.25
    assert timer.daemon
    assert timer.started
    assert timer.cancelled
    assert timer.joined


def test_elapsed_lock_budget_expiring_before_probe_starts_no_liveness_call(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    timers = _controlled_lock_timers(monkeypatch)
    runner = FakeRunner()
    ctx = _context(tmp_path, system="Windows", runner=runner)
    path, before, _pid = _owned_lock_fixture(ctx)
    original = sync._lock_holder

    def read_and_expire(candidate: Path) -> dict[str, object] | None:
        holder = original(candidate)
        timers[0].expire()
        return holder

    monkeypatch.setattr(sync, "_lock_holder", read_and_expire)
    with pytest.raises(LockBusyError):
        sync.acquire_lock(ctx, float(TIMEOUT_S))
    assert path.read_bytes() == before
    assert runner.calls == []
    assert timers[0].cancelled
    assert timers[0].joined


def test_elapsed_lock_budget_wakes_poll_and_never_starts_another_attempt(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    timers = _controlled_lock_timers(monkeypatch)
    waits: list[float | None] = []

    class ExpiringEvent(threading.Event):
        def wait(self, timeout: float | None = None) -> bool:
            waits.append(timeout)
            timers[0].expire()
            return super().wait(timeout)

    monkeypatch.setattr(threading, "Event", ExpiringEvent)
    runner = FakeRunner()
    ctx = _context(tmp_path, system="Windows", runner=runner)
    path, before, pid = _owned_lock_fixture(ctx)
    runner.answers = lambda _argv: Done(0, f"python.exe {pid}".encode())
    attempts: list[Path] = []
    original_create = sync._create_lock

    def create(candidate: Path, payload: bytes) -> bool:
        attempts.append(candidate)
        return original_create(candidate, payload)

    monkeypatch.setattr(sync, "_create_lock", create)
    with pytest.raises(LockBusyError):
        sync.acquire_lock(ctx, float(TIMEOUT_S))
    assert path.read_bytes() == before
    assert attempts == [path]
    assert waits == [sync.LOCK_POLL_S]
    assert runner.timeouts == [sync.LOCK_PROBE_TIMEOUT_S]
    assert timers[0].cancelled
    assert timers[0].joined


@pytest.mark.parametrize("outcome", ["success", "error", "busy"])
def test_elapsed_lock_budget_retires_its_real_timer_on_every_outcome(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, outcome: str
) -> None:
    original_timer = threading.Timer
    timers: list[threading.Timer] = []

    def create(interval: float, function: Callable[[], None]) -> threading.Timer:
        timer = original_timer(interval, function)
        timers.append(timer)
        return timer

    monkeypatch.setattr(threading, "Timer", create)
    runner = FakeRunner()
    ctx = _context(tmp_path, system="Windows", runner=runner)
    original_error = OSError("owned creation failure")

    def fail(_path: Path, _payload: bytes) -> bool:
        raise original_error

    def expire(_argv: Sequence[str]) -> Done:
        timers[0].function()
        return Done(sync.TIMEOUT_CODE)

    if outcome == "error":
        monkeypatch.setattr(sync, "_create_lock", fail)
        with pytest.raises(OSError, match="owned creation failure") as caught:
            sync.acquire_lock(ctx, float(TIMEOUT_S))
        assert caught.value is original_error
    elif outcome == "busy":
        path, before, _pid = _owned_lock_fixture(ctx)
        runner.answers = expire
        with pytest.raises(LockBusyError):
            sync.acquire_lock(ctx, float(TIMEOUT_S))
        assert path.read_bytes() == before
    else:
        token = sync.acquire_lock(ctx, float(TIMEOUT_S))
        path = ctx.state_dir / "lock"
        assert json.loads(path.read_bytes())["token"] == token
        sync.release_lock(ctx, "foreign")
        assert path.exists()
        sync.release_lock(ctx, token)
        assert not path.exists()
    assert len(timers) == 1
    assert timers[0].ident is not None
    assert timers[0].daemon
    assert timers[0].finished.is_set()
    assert not timers[0].is_alive()


@pytest.mark.parametrize("probe_kind", ["alive", "unknown", "stale"])
def test_zero_lock_budget_keeps_original_immediate_and_stale_semantics(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, probe_kind: str
) -> None:
    timers = _controlled_lock_timers(monkeypatch)
    runner = FakeRunner()
    ctx = _context(tmp_path, system="Windows", runner=runner)
    path, before, pid = _owned_lock_fixture(ctx)
    answers = {
        "alive": Done(0, f"python.exe {pid}".encode()),
        "unknown": Done(sync.TIMEOUT_CODE),
        "stale": Done(0, b"INFO: No tasks are running."),
    }
    runner.answers = lambda _argv: answers[probe_kind]
    if probe_kind == "stale":
        token = sync.acquire_lock(ctx, 0.0)
        assert json.loads(path.read_bytes())["token"] == token
        sync.release_lock(ctx, token)
        assert not path.exists()
    else:
        with pytest.raises(LockBusyError):
            sync.acquire_lock(ctx, 0.0)
        assert path.read_bytes() == before
    assert runner.timeouts == [sync.LOCK_PROBE_TIMEOUT_S]
    assert timers == []


def test_zero_lock_budget_without_contention_has_no_timer_or_probe(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    timers = _controlled_lock_timers(monkeypatch)
    runner = FakeRunner()
    ctx = _context(tmp_path, system="Windows", runner=runner)
    token = sync.acquire_lock(ctx, 0.0)
    sync.release_lock(ctx, token)
    assert not (ctx.state_dir / "lock").exists()
    assert runner.calls == []
    assert timers == []


def test_sync_state_pins_its_subject_constants() -> None:
    assert EXIT_FAILED == 1
    assert EXIT_OK == 0
    assert EXIT_USAGE == 2
    assert sync.LOCK_POLL_S == 1.0
    assert sync.LOCK_PROBE_TIMEOUT_S == 5.0
    assert sync.MISSING_TOOL_CODE == 127
    assert sync.TIMEOUT_CODE == 124


# --- pre-status privacy boundary: inert metadata, never real protected input ----------------------
def _metadata_git(
    tree: bytes,
    index: bytes,
    calls: list[str],
    *,
    heads: tuple[str, ...] = ("a" * 40, "a" * 40),
) -> sync.Git:
    """A closed runner: only metadata commands are possible, with no filesystem fallback."""
    remaining = iter(heads)

    def runner(
        argv: Sequence[str],
        *,
        cwd: Path | None = None,
        env: Mapping[str, str] | None = None,
        stdin: bytes | None = None,
        timeout: float = sync.QUICK_TIMEOUT_S,
    ) -> Done:
        command = sync.git_subcommand(argv)
        calls.append(command)
        assert env is not None
        assert env["GIT_OPTIONAL_LOCKS"] == "0"
        assert cwd is None
        assert stdin is None
        assert timeout == sync.QUICK_TIMEOUT_S
        if command == "rev-parse":
            return Done(0, (next(remaining) + "\n").encode())
        if command == "ls-tree":
            assert "-l" not in argv
            assert "--long" not in argv
            return Done(0, tree)
        if command == "ls-files":
            assert list(argv[-3:]) == ["ls-files", "--stage", "-z"]
            return Done(0, index)
        raise AssertionError(f"nonmetadata command reached: {command}")

    return sync.Git(Path("inert-public-tree"), runner, {"GIT_OPTIONAL_LOCKS": "0"})


def _metadata_no_physical_access(monkeypatch: pytest.MonkeyPatch) -> None:
    """Deny every physical/body path that this fence must precede."""

    def denied(*_args: object, **_kwargs: object) -> Any:
        raise AssertionError("physical or body access reached before metadata refusal")

    for name in ("stat", "lstat", "open", "read_bytes", "read_text", "resolve"):
        monkeypatch.setattr(Path, name, denied)
    for name in ("blob_id", "read_blobs", "read_blobs_batched", "write_blobs", "io_path"):
        monkeypatch.setattr(sync, name, denied)


@pytest.mark.parametrize("origin", ["head", "index"])
@pytest.mark.parametrize("hazard", ["oid", "name", "secret_dir"])
def test_prestatus_metadata_refuses_before_any_physical_access(
    monkeypatch: pytest.MonkeyPatch, origin: str, hazard: str
) -> None:
    oid, name = "b" * 40, "public.txt"
    if hazard == "oid":
        oid = "007735c8c2f6a76bc7e5788597dbf8b32228b47f"
    elif hazard == "name":
        name = "deploy/router/BootStrap.toml"
    else:
        name = "folder/SeCrEt/otherwise-public.txt"
    unsafe_tree = f"100644 blob {oid}\t{name}\0".encode()
    unsafe_index = f"100644 {oid} 0\t{name}\0".encode()
    tree = unsafe_tree if origin == "head" else b"100644 blob " + b"b" * 40 + b"\tpublic.txt\0"
    index = unsafe_index if origin == "index" else b"100644 " + b"b" * 40 + b" 0\tpublic.txt\0"
    calls: list[str] = []
    subject = _metadata_git(tree, index, calls)
    with monkeypatch.context() as no_io:
        _metadata_no_physical_access(no_io)
        with pytest.raises(sync.WorktreePrivacyError, match="UNQUALIFIED"):
            sync.screen_worktree(subject)
    expected = ["rev-parse", "ls-tree"]
    if origin == "index":
        expected.append("ls-files")
    assert calls == expected


@pytest.mark.parametrize(
    ("tree", "index"),
    [
        (b"100644 blob " + b"b" * 40 + b"\tpublic.txt", b""),
        (b"100644 blob bad\tpublic.txt\0", b""),
        (b"120000 blob " + b"b" * 40 + b"\tlink\0", b""),
        (b"160000 commit " + b"b" * 40 + b"\tsubmodule\0", b""),
        (b"", b"100644 " + b"b" * 40 + b" 2\tpublic.txt\0"),
        (b"", b"040000 " + b"b" * 40 + b" 0\tsparse/\0"),
    ],
)
def test_prestatus_metadata_unsupported_is_unqualified(
    monkeypatch: pytest.MonkeyPatch, tree: bytes, index: bytes
) -> None:
    calls: list[str] = []
    subject = _metadata_git(tree, index, calls)
    with monkeypatch.context() as no_io:
        _metadata_no_physical_access(no_io)
        with pytest.raises(sync.WorktreePrivacyError, match="UNQUALIFIED"):
            sync.screen_worktree(subject)
    assert set(calls) <= {"rev-parse", "ls-tree", "ls-files"}


def test_prestatus_metadata_allows_public_and_refuses_moving_head(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    tree = b"100644 blob " + b"b" * 40 + b"\tpublic.txt\0"
    index = b"100644 " + b"b" * 40 + b" 0\tpublic.txt\0"
    calls: list[str] = []
    subject = _metadata_git(tree, index, calls)
    with monkeypatch.context() as no_io:
        _metadata_no_physical_access(no_io)
        assert sync.screen_worktree(subject, "a" * 40) == "a" * 40
    assert calls == ["rev-parse", "ls-tree", "ls-files", "rev-parse"]
    calls.clear()
    subject = _metadata_git(tree, index, calls, heads=("a" * 40, "c" * 40))
    with monkeypatch.context() as no_io:
        _metadata_no_physical_access(no_io)
        with pytest.raises(sync.WorktreePrivacyError, match="HEAD changed"):
            sync.screen_worktree(subject)
    assert calls == ["rev-parse", "ls-tree", "ls-files", "rev-parse"]


@dataclass
class _PublicDirectoryEntry:
    """Synthetic names with a log of every physical-type query."""

    name: str
    operations: list[tuple[str, str]]
    kind: str = "file"

    def _observe(self, operation: str) -> None:
        self.operations.append((self.name, operation))
        assert self.name.lower() != "bootstrap.toml"
        if self.kind == "unreadable":
            raise PermissionError("inert public refusal")

    def is_symlink(self) -> bool:
        self._observe("is_symlink")
        return self.kind == "symlink"

    def is_junction(self) -> bool:
        self._observe("is_junction")
        return self.kind == "junction"

    def is_dir(self, *, follow_symlinks: bool) -> bool:
        assert follow_symlinks is False
        self._observe("is_dir")
        return self.kind == "directory"

    def is_file(self, *, follow_symlinks: bool) -> bool:
        assert follow_symlinks is False
        self._observe("is_file")
        return self.kind == "file"


def test_prestatus_untracked_names_precede_stat_and_preserve_public_ignore_rules(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    operations: list[tuple[str, str]] = []
    queries: list[tuple[str, ...]] = []
    root = Path("inert-public-tree")
    entries = {
        root: [
            _PublicDirectoryEntry(name, operations, kind)
            for name, kind in (
                ("bootstrap.toml", "unreadable"),
                ("public.txt", "file"),
                ("ignored.txt", "unreadable"),
                ("folder", "directory"),
                (".git", "unreadable"),
                ("secret", "unreadable"),
            )
        ],
        root / "folder": [_PublicDirectoryEntry("new.txt", operations)],
    }

    @contextlib.contextmanager
    def scan(path: Path) -> Iterator[list[_PublicDirectoryEntry]]:
        yield entries[path]

    def runner(argv: Sequence[str], **kwargs: Any) -> Done:
        command = sync.git_subcommand(argv)
        if command == "ls-files":
            return Done(0, b"")
        assert command == "check-ignore"
        names = tuple(sync.split_z(kwargs["stdin"]))
        queries.append(names)
        assert "bootstrap.toml" not in names
        assert ".git" not in names
        assert "secret" not in names
        if "ignored.txt" in names:
            return Done(0, b"ignored.txt\0")
        return Done(1)

    monkeypatch.setattr(os, "scandir", scan)
    subject = sync.Git(root, runner, {"GIT_OPTIONAL_LOCKS": "0"})
    assert sync._untracked_public_paths(subject) == ["public.txt", "folder/new.txt"]
    assert not any(
        name in {"bootstrap.toml", "ignored.txt", ".git", "secret"} for name, _ in operations
    )
    assert queries == [("folder", "ignored.txt", "public.txt"), ("folder/new.txt",)]


@pytest.mark.parametrize("kind", ["symlink", "junction", "unreadable", "other"])
def test_prestatus_public_link_or_read_failure_keeps_wip_unqualified(
    monkeypatch: pytest.MonkeyPatch, kind: str
) -> None:
    operations: list[tuple[str, str]] = []

    @contextlib.contextmanager
    def scan(_path: Path) -> Iterator[list[_PublicDirectoryEntry]]:
        yield [_PublicDirectoryEntry("public.txt", operations, kind)]

    def runner(argv: Sequence[str], **_kwargs: Any) -> Done:
        command = sync.git_subcommand(argv)
        assert command in {"ls-files", "check-ignore"}
        return Done(0 if command == "ls-files" else 1)

    monkeypatch.setattr(os, "scandir", scan)
    subject = sync.Git(Path("inert-public-tree"), runner, {"GIT_OPTIONAL_LOCKS": "0"})
    with pytest.raises(sync.WorktreePrivacyError, match="UNQUALIFIED"):
        sync._untracked_public_paths(subject)
    assert operations


@pytest.mark.parametrize("failure", ["directory", "ignore"])
def test_prestatus_enumeration_and_ignore_errors_are_not_empty_success(
    monkeypatch: pytest.MonkeyPatch, failure: str
) -> None:
    @contextlib.contextmanager
    def scan(_path: Path) -> Iterator[list[_PublicDirectoryEntry]]:
        if failure == "directory":
            raise PermissionError("inert public directory")
        yield [_PublicDirectoryEntry("public.txt", [])]

    def runner(argv: Sequence[str], **_kwargs: Any) -> Done:
        command = sync.git_subcommand(argv)
        return Done(0) if command == "ls-files" else Done(128)

    monkeypatch.setattr(os, "scandir", scan)
    subject = sync.Git(Path("inert-public-tree"), runner, {"GIT_OPTIONAL_LOCKS": "0"})
    with pytest.raises(sync.WorktreePrivacyError, match="UNQUALIFIED"):
        sync._untracked_public_paths(subject)


@pytest.mark.parametrize("boundary", ["busy", "status", "snapshot", "read_tree", "integration"])
def test_prestatus_consumers_deny_metadata_before_physical_commands(
    monkeypatch: pytest.MonkeyPatch, boundary: str
) -> None:
    calls: list[str] = []
    unsafe_tree = b"100644 blob 007735c8c2f6a76bc7e5788597dbf8b32228b47f\tpublic.txt\0"
    subject = _metadata_git(unsafe_tree, b"", calls)
    ctx = Context(
        subject.root,
        subject.root / ".git",
        subject.root / ".git",
        Path("inert-home"),
        "inert",
        subject.runner,
        subject.env,
        "Linux",
        "sha1",
    )
    worktree = sync.Worktree(subject.root, "a" * 40, "main")
    report = sync.Report("inert")
    actions: dict[str, Callable[[], object]] = {
        "busy": lambda: sync.busy_reason(subject, ctx.git_dir),
        "status": lambda: sync.changed_paths(subject),
        "snapshot": lambda: sync.snapshot_worktree(ctx, worktree, "main", report),
        "read_tree": lambda: sync.wip_tree(ctx, worktree, ["public.txt"], "main", report),
        "integration": lambda: sync.untracked_in_the_way(ctx, subject, "c" * 40),
    }
    with monkeypatch.context() as no_io:
        _metadata_no_physical_access(no_io)
        with pytest.raises(sync.WorktreePrivacyError, match="UNQUALIFIED"):
            actions[boundary]()
    assert calls == ["rev-parse", "ls-tree"]
    if boundary == "snapshot":
        assert report.wip_complete is False
        assert report.dirty is None
        assert report.worktrees[0]["privacy"] == "UNQUALIFIED"
        assert report.worktrees[0]["dirty"] is None
        assert "PARTIAL" in "\n".join(report.lines())


def test_prestatus_partial_publish_preserves_public_wip_and_existing_unsafe_ref(
    world: World,
) -> None:
    """Only inert public scratch repositories exist; the unsafe OID is injected metadata."""
    laptop = world.clone("laptop")
    unsafe = world.root / "opaque-wt"
    laptop.git("worktree", "add", "-q", "--detach", str(unsafe))
    public = unsafe / "public.txt"
    public.write_text("first public work\n", encoding="utf-8")
    laptop.sync()
    original = git(world.origin, "rev-parse", "sync-wip/laptop/opaque-wt", env=world.env)
    public.write_text("second public work\n", encoding="utf-8")
    laptop.write("a.txt", "new safe work\n")
    laptop.write(".cache/public-evidence.txt", "public evidence\n")
    index_path = Path(
        git(unsafe, "rev-parse", "--path-format=absolute", "--git-path", "index", env=world.env)
    )
    index = index_path.read_bytes()

    def inject(argv: Sequence[str]) -> Done | None:
        if "-C" in argv and Path(argv[argv.index("-C") + 1]) == unsafe:
            command = sync.git_subcommand(argv)
            assert command in {"rev-parse", "ls-tree"}
            if command == "ls-tree":
                return Done(
                    0, b"100644 blob 007735c8c2f6a76bc7e5788597dbf8b32228b47f\tpublic.txt\0"
                )
        return None

    laptop.runner = FakeRunner(instead=inject)
    code, text = laptop.run("sync")
    assert code == EXIT_FAILED
    assert "PARTIAL" in text
    assert "UNQUALIFIED" in text
    assert git(world.origin, "rev-parse", "sync-wip/laptop/opaque-wt", env=world.env) == original
    assert git(world.origin, "show", "sync-wip/laptop/main:a.txt", env=world.env) == "new safe work"
    assert world.state_files()["cache/public-evidence.txt"] == b"public evidence\n"
    assert public.read_text(encoding="utf-8") == "second public work\n"
    assert index_path.read_bytes() == index
    row = next(item for item in laptop.machine_doc()["worktrees"] if item["path"] == str(unsafe))
    assert row["privacy"] == "UNQUALIFIED"
    assert row["dirty"] is None
    assert laptop.machine_doc()["wip_complete"] is False


@pytest.mark.parametrize(
    "outgoing", [b"007735c8c2f6a76bc7e5788597dbf8b32228b47f\n", b"not-an-object\n", b"\xff\n"]
)
def test_prestatus_code_push_refuses_protected_or_unknown_outgoing_metadata(
    monkeypatch: pytest.MonkeyPatch, outgoing: bytes
) -> None:
    calls: list[str] = []

    def runner(argv: Sequence[str], **_kwargs: Any) -> Done:
        command = sync.git_subcommand(argv)
        calls.append(command)
        if command == "ls-tree":
            return Done(0, b"100644 blob " + b"b" * 40 + b"\tpublic.txt\0")
        assert command == "rev-list"
        assert "--no-object-names" in argv
        return Done(0, outgoing)

    subject = sync.Git(Path("inert-public-tree"), runner, {"GIT_OPTIONAL_LOCKS": "0"})
    with monkeypatch.context() as no_io:
        _metadata_no_physical_access(no_io)
        with pytest.raises(sync.WorktreePrivacyError, match="UNQUALIFIED"):
            sync._screen_code_push(subject, "a" * 40)
    assert calls == ["ls-tree", "rev-list"]


def test_prestatus_push_keeps_nonforced_ref_and_disables_thin_delta_search() -> None:
    calls: list[tuple[str, ...]] = []

    def runner(argv: Sequence[str], **_kwargs: Any) -> Done:
        calls.append(tuple(argv))
        assert sync.git_subcommand(argv) == "push"
        return Done(0, b"*\t" + b"a" * 40 + b":refs/heads/public\t[new branch]\n")

    subject = sync.Git(Path("inert-public-tree"), runner, {"GIT_OPTIONAL_LOCKS": "0"})
    outcome = sync.push_refs(subject, [("a" * 40, "refs/heads/public")])
    assert outcome["refs/heads/public"].status is sync.PushStatus.OK
    assert "pack.window=0" in calls[0]
    assert "--no-thin" in calls[0]
    assert "--force" not in calls[0]
    assert "--force-with-lease" not in calls[0]


@pytest.mark.parametrize("protected", [False, True])
def test_prestatus_merge_history_is_metadata_only_and_refuses_known_object(
    monkeypatch: pytest.MonkeyPatch, protected: bool
) -> None:
    """p56-sync-privacy: the fence screens the incoming commits' changes and the merge bases,
    not the repository's whole history; every step stays object names and tree metadata."""
    calls: list[str] = []
    oid = "007735c8c2f6a76bc7e5788597dbf8b32228b47f" if protected else "b" * 40

    def runner(argv: Sequence[str], **kwargs: Any) -> Done:
        command = sync.git_subcommand(argv)
        calls.append(command)
        if command == "rev-list":
            assert list(argv[-4:]) == ["a" * 40, "--not", "HEAD", "--branches"]
            assert "--objects" not in argv
            return Done(0, ("c" * 40 + "\n").encode())
        if command == "diff-tree":
            options = set(argv[list(argv).index("diff-tree") + 1 :])
            assert {"--stdin", "--no-renames", "--no-commit-id", "-m", "--root"} <= options
            assert not {"-p", "--patch", "-M", "-C", "--find-renames"} & options
            assert kwargs["stdin"] == ("c" * 40 + "\n").encode()
            return Done(0, f":000000 100644 {'0' * 40} {oid} A\0public.txt\0".encode())
        if command == "merge-base":
            assert list(argv[-3:]) == ["--all", "HEAD", "a" * 40]
            return Done(0, ("d" * 40 + "\n").encode())
        assert command == "ls-tree"
        assert "-l" not in argv
        assert "--long" not in argv
        return Done(0, b"100644 blob " + b"b" * 40 + b"\tpublic.txt\0")

    subject = sync.Git(Path("inert-public-tree"), runner, {"GIT_OPTIONAL_LOCKS": "0"})
    with monkeypatch.context() as no_io:
        _metadata_no_physical_access(no_io)
        if protected:
            with pytest.raises(sync.WorktreePrivacyError, match="protected merge history"):
                sync._screen_merge_history(subject, "a" * 40)
        else:
            sync._screen_merge_history(subject, "a" * 40)
    expected = ["rev-list", "diff-tree"]
    if not protected:
        expected += ["merge-base", "ls-tree"]
    assert calls == expected


@pytest.mark.parametrize("origin", ["head", "index"])
@pytest.mark.parametrize("name", ["Bootstrap.toml.", "Bootstrap.toml "])
def test_prestatus_windows_alias_metadata_refuses_without_physical_access(
    monkeypatch: pytest.MonkeyPatch, origin: str, name: str
) -> None:
    unsafe_tree = f"100644 blob {'b' * 40}\tdeploy/router/{name}\0".encode()
    unsafe_index = f"100644 {'b' * 40} 0\tdeploy/router/{name}\0".encode()
    calls: list[str] = []
    subject = _metadata_git(
        unsafe_tree if origin == "head" else b"", unsafe_index if origin == "index" else b"", calls
    )
    with monkeypatch.context() as no_io:
        _metadata_no_physical_access(no_io)
        with pytest.raises(sync.WorktreePrivacyError, match="UNQUALIFIED"):
            sync.screen_worktree(subject)
    assert calls == (
        ["rev-parse", "ls-tree"] if origin == "head" else ["rev-parse", "ls-tree", "ls-files"]
    )


@pytest.mark.parametrize("name", ["Bootstrap.toml.", "Bootstrap.toml "])
def test_prestatus_windows_alias_scanner_refuses_before_entry_query(
    monkeypatch: pytest.MonkeyPatch, name: str
) -> None:
    operations: list[tuple[str, str]] = []

    @contextlib.contextmanager
    def scan(_path: Path) -> Iterator[list[_PublicDirectoryEntry]]:
        yield [_PublicDirectoryEntry(name, operations, "unreadable")]

    def runner(argv: Sequence[str], **_kwargs: Any) -> Done:
        assert sync.git_subcommand(argv) == "ls-files"
        return Done(0)

    monkeypatch.setattr(os, "scandir", scan)
    subject = sync.Git(Path("inert-public-tree"), runner, {"GIT_OPTIONAL_LOCKS": "0"})
    with pytest.raises(sync.WorktreePrivacyError, match="UNQUALIFIED"):
        sync._untracked_public_paths(subject)
    assert operations == []


@pytest.mark.parametrize("name", ["Bootstrap.toml.", "Bootstrap.toml "])
def test_prestatus_windows_alias_cache_filter_needs_no_stat(name: str) -> None:
    operations: list[tuple[str, str]] = []
    entry: Any = _PublicDirectoryEntry(name, operations, "unreadable")
    walk = sync.Walk()
    folder = sync.Folder("cache", Path("inert-cache"), is_cache=True)
    assert sync._visit(folder, entry, name, walk) is None
    assert operations == []
    assert walk.seen == []
    assert len(walk.skipped) == 1
    assert walk.skipped[0].reason == "unrepresentable Windows name"
    assert walk.skipped[0].size == 0


@pytest.mark.parametrize(
    ("code", "output"), [(0, b"public.txt"), (0, b""), (1, b"public.txt\0"), (0, b"public.txt\0\0")]
)
def test_prestatus_malformed_ignore_output_preserves_unknown_public_wip(
    code: int, output: bytes
) -> None:
    operations: list[tuple[str, str]] = []
    entry: Any = _PublicDirectoryEntry("public.txt", operations)

    def runner(argv: Sequence[str], **_kwargs: Any) -> Done:
        assert sync.git_subcommand(argv) == "check-ignore"
        return Done(code, output)

    subject = sync.Git(Path("inert-public-tree"), runner, {"GIT_OPTIONAL_LOCKS": "0"})
    with pytest.raises(sync.WorktreePrivacyError, match="UNQUALIFIED"):
        sync._ignored_public_paths(subject, {"public.txt": entry})
    assert operations == []


@pytest.mark.parametrize("index", [False, True])
@pytest.mark.parametrize("framing", ["empty", "empty_after", "duplicate"])
def test_prestatus_tree_index_reject_empty_or_duplicate_records(
    monkeypatch: pytest.MonkeyPatch, index: bool, framing: str
) -> None:
    record = (
        (b"100644 " + b"b" * 40 + b" 0\tpublic.txt\0")
        if index
        else (b"100644 blob " + b"b" * 40 + b"\tpublic.txt\0")
    )
    raw = b"\0" if framing == "empty" else record + (b"\0" if framing == "empty_after" else record)
    with monkeypatch.context() as no_io:
        _metadata_no_physical_access(no_io)
        with pytest.raises(sync.WorktreePrivacyError, match="UNQUALIFIED"):
            sync._screen_worktree_records(raw, index=index)


@pytest.mark.parametrize("index", [False, True])
def test_prestatus_empty_tree_or_index_metadata_remains_supported(
    monkeypatch: pytest.MonkeyPatch, index: bool
) -> None:
    with monkeypatch.context() as no_io:
        _metadata_no_physical_access(no_io)
        assert sync._screen_worktree_records(b"", index=index) == set()


def test_the_sync_oracles_pin_their_subject_constants() -> None:
    """The deadline and exit code the fakes and oracles above compare with are fixed literals."""
    assert sync.QUICK_TIMEOUT_S == 120.0
    assert EXIT_FAILED == 1


# --- p56-sync-privacy: only history new to the repository is screened, plus the merge bases -----
# and the final tree. The real protected object never appears: a synthetic stand-in blob is made
# protected through the module's identity set (the real identity stays listed), and a synthetic
# secret-named path stands in for a protected name. No file of a protected name is ever created.
PROTECTED_LEGACY_OID = "007735c8c2f6a76bc7e5788597dbf8b32228b47f"
STAND_IN_PATH = "deploy/router/public-looking.toml"
STAND_IN_TEXT = "synthetic protected stand-in\n"


def _protect(monkeypatch: pytest.MonkeyPatch, stand_in: str) -> None:
    """Treat one synthetic blob as protected as well; the real identity stays in the set."""
    monkeypatch.setattr(
        sync, "PROTECTED_WORKTREE_OIDS", frozenset({PROTECTED_LEGACY_OID, stand_in})
    )


def _blob_oid(data: bytes) -> str:
    """The git blob id of synthetic bytes, computed independently of the module."""
    return hashlib.sha1(b"blob %d\0" % len(data) + data, usedforsecurity=False).hexdigest()


def _integration_context(machine: Machine) -> tuple[Context, sync.Report]:
    """The real context and an empty report for calling integrate directly."""
    ctx = sync.make_context(
        machine.path, runner=run_process, environ=machine.env, home=machine.home, system="Linux"
    )
    return ctx, sync.Report(machine.name)


def _legacy_origin(world: World) -> str:
    """origin/main whose own history once held the synthetic stand-in (added, then retired), as
    main's history holds the real protected object; returns the stand-in's blob id."""
    seeder = world.clone("seeder")
    seeder.commit(STAND_IN_PATH, STAND_IN_TEXT, "legacy stand-in")
    stand_in = seeder.git("rev-parse", f"HEAD:{STAND_IN_PATH}")
    seeder.git("rm", "-q", "--", STAND_IN_PATH)
    seeder.git("commit", "-q", "-m", "retire the legacy stand-in")
    seeder.git("push", "-q", "origin", "main")
    return stand_in


def test_history_fence_integrates_clean_work_over_protected_legacy_history(
    world: World, monkeypatch: pytest.MonkeyPatch
) -> None:
    """PR207's whole-history screen refused this: main's own history reaches the protected
    object, so no machine integrated anything any more."""
    _protect(monkeypatch, _legacy_origin(world))
    laptop, cloud = world.clone("laptop"), world.clone("cloud")
    new_head = cloud.commit("c.txt", "cloud\n", "cloud work")
    cloud.sync()
    assert "integrated origin/main" in laptop.sync()
    assert laptop.git("rev-parse", "HEAD") == new_head
    laptop.commit("l.txt", "laptop\n", "laptop work")
    cloud.commit("c2.txt", "cloud 2\n", "cloud work 2")
    cloud.sync()
    assert "integrated origin/main" in laptop.sync()
    assert len(laptop.git("rev-list", "--parents", "-n", "1", "HEAD").split()) == 3
    assert (laptop.path / "c2.txt").read_text(encoding="utf-8") == "cloud 2\n"
    assert not (laptop.path / STAND_IN_PATH).exists()


@pytest.mark.parametrize("hazard", ["new_object", "known_object", "secret_name"])
def test_history_fence_refuses_incoming_history_that_adds_a_protected_entry(
    world: World, monkeypatch: pytest.MonkeyPatch, hazard: str
) -> None:
    """The incoming commits add the entry and remove it again, so only the history screen sees
    it; ``known_object`` re-adds a blob the local legacy history already holds."""
    if hazard == "known_object":
        stand_in = _legacy_origin(world)
    else:
        stand_in = _blob_oid(STAND_IN_TEXT.encode())
    _protect(monkeypatch, stand_in)
    laptop, incoming = world.clone("laptop"), world.clone("incoming")
    head = laptop.git("rev-parse", "HEAD")
    if hazard == "secret_name":
        path, content = "deploy/router/stand-in.pem", "public-looking content\n"
    else:
        path, content = "docs/alias.txt", STAND_IN_TEXT
    incoming.commit(path, content, "add an entry")
    incoming.git("rm", "-q", "--", path)
    incoming.git("commit", "-q", "-m", "remove it again")
    incoming.commit("clean.txt", "clean\n", "clean work")
    incoming.git("push", "-q", "origin", "main")
    code, text = laptop.run("sync")
    assert code == EXIT_FAILED
    assert "protected merge history" in text
    assert "PARTIAL" in text
    assert laptop.git("rev-parse", "HEAD") == head
    assert not (laptop.path / "clean.txt").exists()


def test_history_fence_refuses_a_merge_base_that_holds_a_protected_object(
    world: World, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A branch forked before the retirement: its own changes and tree are clean, but the merge
    could read the merge base, which holds the stand-in."""
    laptop = world.clone("laptop")
    legacy = laptop.commit(STAND_IN_PATH, STAND_IN_TEXT, "legacy stand-in")
    stand_in = laptop.git("rev-parse", f"HEAD:{STAND_IN_PATH}")
    laptop.git("rm", "-q", "--", STAND_IN_PATH)
    laptop.git("commit", "-q", "-m", "retire the legacy stand-in")
    head = laptop.git("rev-parse", "HEAD")
    forked = laptop.git("commit-tree", "HEAD^{tree}", "-p", legacy, "-m", "forked before")
    _protect(monkeypatch, stand_in)
    ctx, report = _integration_context(laptop)
    with pytest.raises(sync.WorktreePrivacyError, match="protected merge history"):
        sync.integrate(ctx, "main", [sync.Target("origin/feature", forked)], report)
    assert report.integrated == []
    assert laptop.git("rev-parse", "HEAD") == head


def test_history_fence_screens_the_merge_bases_of_a_criss_cross_merge(
    world: World, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Both direct merge bases are clean; their own merge base, which a criss-cross merge
    combines them with, holds the stand-in."""
    laptop = world.clone("laptop")
    laptop.git("switch", "-q", "-c", "legacy")
    legacy = laptop.commit(STAND_IN_PATH, STAND_IN_TEXT, "legacy stand-in")
    stand_in = laptop.git("rev-parse", f"HEAD:{STAND_IN_PATH}")
    sides: list[str] = []
    for name in ("one", "two"):
        laptop.git("switch", "-q", "-c", name, legacy)
        laptop.git("rm", "-q", "--", STAND_IN_PATH)
        sides.append(laptop.commit(f"{name}.txt", f"{name}\n", f"side {name}"))
    laptop.git("switch", "-q", "-c", "theirs", sides[1])
    laptop.git("merge", "-q", "--no-edit", sides[0])
    theirs = laptop.git("rev-parse", "HEAD")
    laptop.git("switch", "-q", "-c", "ours", sides[0])
    laptop.git("merge", "-q", "--no-edit", sides[1])
    head = laptop.git("rev-parse", "HEAD")
    assert sorted(laptop.git("merge-base", "--all", head, theirs).split()) == sorted(sides)
    _protect(monkeypatch, stand_in)
    ctx, report = _integration_context(laptop)
    with pytest.raises(sync.WorktreePrivacyError, match="protected merge history"):
        sync.integrate(ctx, "ours", [sync.Target("origin/theirs", theirs)], report)
    assert report.integrated == []
    assert laptop.git("rev-parse", "HEAD") == head


def test_history_fence_screens_the_final_merged_tree_before_writing_it(
    world: World, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Neither side, no change and no merge base holds the stand-in: only the tree the merge
    would write does (a clean three-way merge of two edits)."""
    seeder = world.clone("seeder")
    seeder.commit("f.txt", "1\n2\n3\n4\n5\n", "five lines")
    seeder.git("push", "-q", "origin", "main")
    laptop = world.clone("laptop")
    head = laptop.commit("f.txt", "X\n2\n3\n4\n5\n", "laptop edits the first line")
    seeder.commit("f.txt", "1\n2\n3\n4\nY\n", "seeder edits the last line")
    seeder.git("push", "-q", "origin", "main")
    _protect(monkeypatch, _blob_oid(b"X\n2\n3\n4\nY\n"))
    code, text = laptop.run("sync")
    assert code == EXIT_FAILED
    assert "protected merge result" in text
    assert laptop.git("rev-parse", "HEAD") == head
    assert (laptop.path / "f.txt").read_text(encoding="utf-8") == "X\n2\n3\n4\n5\n"
    assert not (laptop.path / ".git" / "MERGE_HEAD").exists()


def test_history_fence_reports_a_merge_that_differs_from_its_screened_prediction(
    world: World,
) -> None:
    laptop, cloud = world.clone("laptop"), world.clone("cloud")
    laptop.commit("l.txt", "laptop\n", "laptop work")
    cloud.commit("c.txt", "cloud\n", "cloud work")
    cloud.sync()
    stale = laptop.git("rev-parse", "HEAD^{tree}")

    def stale_prediction(argv: Sequence[str]) -> Done | None:
        if sync.git_subcommand(argv) == "merge-tree":
            return Done(0, f"{stale}\0".encode())
        return None

    laptop.runner = FakeRunner(instead=stale_prediction)
    code, text = laptop.run("sync")
    assert code == EXIT_FAILED
    assert "differs from its screened prediction" in text
    assert "PARTIAL" in text


def test_history_fence_leaves_unrelated_histories_to_the_merge_refusal(world: World) -> None:
    laptop = world.clone("laptop")
    head = laptop.git("rev-parse", "HEAD")
    lone = laptop.git("commit-tree", "HEAD^{tree}", "-m", "unrelated root")
    ctx, report = _integration_context(laptop)
    sync.integrate(ctx, "main", [sync.Target("origin/lone", lone)], report)
    assert "unrelated histories" in report.code_conflict
    assert report.integrated == []
    assert laptop.git("rev-parse", "HEAD") == head


@pytest.mark.parametrize(("count", "refused"), [(64, False), (65, True)])
def test_history_fence_bounds_the_merge_bases_it_screens(
    monkeypatch: pytest.MonkeyPatch, count: int, refused: bool
) -> None:
    calls: list[str] = []
    bases = [f"{index:040x}" for index in range(1, count + 1)]

    def runner(argv: Sequence[str], **_kwargs: Any) -> Done:
        command = sync.git_subcommand(argv)
        calls.append(command)
        if command == "rev-list":
            return Done(0)
        if command == "merge-base":
            if argv[-2] == "HEAD":
                return Done(0, "".join(f"{base}\n" for base in bases).encode())
            return Done(0, f"{argv[-2]}\n".encode())
        assert command == "ls-tree"
        return Done(0, b"100644 blob " + b"b" * 40 + b"\tpublic.txt\0")

    subject = sync.Git(Path("inert-public-tree"), runner, {"GIT_OPTIONAL_LOCKS": "0"})
    with monkeypatch.context() as no_io:
        _metadata_no_physical_access(no_io)
        if refused:
            with pytest.raises(sync.WorktreePrivacyError, match="too many merge bases"):
                sync._screen_merge_history(subject, "a" * 40)
        else:
            sync._screen_merge_history(subject, "a" * 40)
    if refused:
        assert calls == ["rev-list", "merge-base"]
    else:
        pairs = count * (count - 1) // 2
        assert calls == ["rev-list"] + ["merge-base"] * (1 + pairs) + ["ls-tree"] * count


ZERO = "0" * 40
NEW = "c" * 40


@pytest.mark.parametrize(
    "raw",
    [
        f":000000 100644 {ZERO} {NEW} A\0public.txt".encode(),
        f":000000 100644 {ZERO} {NEW} A\0".encode(),
        f":000000 100644 {ZERO} {NEW} A\0\0".encode(),
        f":000000 100644 {ZERO} {NEW} R100\0public.txt\0".encode(),
        f":000000 100644 {ZERO} bad A\0public.txt\0".encode(),
        f":000000 100644 {ZERO} {ZERO} A\0public.txt\0".encode(),
        f"000000 100644 {ZERO} {NEW} A\0public.txt\0".encode(),
        f":000000 1006444 {ZERO} {NEW} A\0public.txt\0".encode(),
        b"\xff\0public.txt\0",
    ],
)
def test_history_changes_refuse_incomplete_or_unknown_records(raw: bytes) -> None:
    with pytest.raises(sync.WorktreePrivacyError, match="UNQUALIFIED"):
        sync._history_changes(raw)


def test_history_changes_skip_deletions_and_keep_every_added_entry() -> None:
    raw = (
        f":100644 000000 {'b' * 40} {ZERO} D\0gone.txt\0"
        f":000000 100644 {ZERO} {NEW} A\0new.txt\0"
        f":100644 100755 {'b' * 40} {'d' * 40} M\0tool.sh\0"
    ).encode()
    assert sync._history_changes(raw) == [(NEW, "new.txt"), ("d" * 40, "tool.sh")]
    assert sync._history_changes(b"") == []


def test_the_history_fence_pins_its_subject_constants() -> None:
    """The boundary literals above (64 accepted, 65 refused) follow this fixed bound."""
    assert sync.MAX_MERGE_BASES == 64
