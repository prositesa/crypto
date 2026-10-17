"""The three-way sync of the project (scripts/sync_state.py, task SYNC of 2026-10-17).

Hermetic: a bare "origin" repository in a temporary directory and two or three clones ("laptop",
"cloud", "third"), each with its own home directory and SYNC_MACHINE; the git identity comes from
the environment (GIT_CONFIG_GLOBAL points at a file of this test, GIT_CONFIG_NOSYSTEM=1). Real
git runs every git path; ssh, scp, schtasks and tasklist are always faked through the injected
runner, so nothing leaves the machine. Fake secrets are assembled at run time, so no literal that
looks like a key exists in this file.
"""

import contextlib
import hashlib
import io
import json
import os
import shutil
import stat
import subprocess
import sys
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import pytest
from scripts import sync_state as sync
from scripts.sync_state import (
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
FAKE_TOOLS = frozenset({"ssh", "scp", "schtasks", "tasklist"})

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
    calls: list[list[str]] = field(default_factory=list)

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
        if self.before is not None:
            self.before(argv)
        if Path(argv[0]).name in FAKE_TOOLS:
            return self.answers(argv)
        return run_process(argv, cwd=cwd, env=env, stdin=stdin, timeout=timeout)

    def tool_calls(self, tool: str) -> list[list[str]]:
        """The recorded calls of one faked tool."""
        return [call for call in self.calls if Path(call[0]).name == tool]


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
        names = git(self.origin, "ls-tree", "-r", "-z", "--name-only", "sync-state", env=self.env)
        return {
            name: subprocess.run(
                [str(GIT), "-C", str(self.origin), "cat-file", "blob", f"sync-state:{name}"],
                capture_output=True,
                env=self.env,
                check=True,
                timeout=TIMEOUT_S,
            ).stdout
            for name in names.split("\0")
            if name
        }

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


@pytest.mark.parametrize(("label", "text"), sorted(FAKE_SECRETS.items()))
def test_every_content_pattern_is_found(label: str, text: str) -> None:
    assert (
        content_reason(b"before\n" + text.encode() + b"\nafter\n") == f"possible secret ({label})"
    )


def test_content_patterns_spare_binary_and_ordinary_text() -> None:
    assert content_reason(b"\0" + FAKE_SECRETS["aws key"].encode()) is None
    assert content_reason(b"sk-short and AKIA too short, github_pat_x\n") is None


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
    world: World, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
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
        json.dumps({"pid": os.getpid(), "token": "other"}), encoding="utf-8"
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


def test_the_lock_waits_for_a_live_holder_and_takes_over_a_stale_one(world: World) -> None:
    laptop = world.clone("laptop")
    laptop.sync()
    ctx = sync.make_context(
        laptop.path, runner=run_process, environ=laptop.env, home=laptop.home, system="Linux"
    )
    lock = laptop.state_dir / "lock"
    lock.write_text(
        json.dumps({"pid": os.getpid(), "machine": "laptop", "token": "x"}), encoding="utf-8"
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


def test_break_lock_forces_the_lock(world: World, monkeypatch: pytest.MonkeyPatch) -> None:
    laptop = world.clone("laptop")
    laptop.sync()
    monkeypatch.setattr(sync, "LOCK_WAIT_S", 0.0)
    (laptop.state_dir / "lock").write_text(
        json.dumps({"pid": os.getpid(), "token": "x"}), encoding="utf-8"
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
    code, _ = machine.run("install-task", system="Windows")
    assert code == EXIT_OK
    create, run = machine.runner.tool_calls("schtasks")
    assert create[:9] == [
        "schtasks",
        "/Create",
        "/F",
        "/SC",
        "ONLOGON",
        "/RL",
        "LIMITED",
        "/TN",
        "CRYPTO sync",
    ]
    command = create[10]
    assert command.endswith(f'-I "{spaced / "scripts" / "sync_state.py"}" watch --repo "{spaced}"')
    assert command.startswith('"')
    assert run == ["schtasks", "/Run", "/TN", "CRYPTO sync"]
    assert subprocess.list2cmdline(create).count('\\"') == 6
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
    assert ssh[10:12] == ["StrictHostKeyChecking=accept-new", "trader@172.31.0.2"]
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
