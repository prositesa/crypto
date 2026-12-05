"""Build UNAPPLIED bounded hunks; never execute any offered IMAGE code."""

from __future__ import annotations

import ast
import difflib
import hashlib
import json
import subprocess
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent / "p8-ollama-services-9174-20261202"
HEAD = "56b20c6f55621372c17736506fe6142ebcdd0ffa"


def source(name: str) -> str:
    return subprocess.check_output(["git", "-C", str(ROOT), "show", f"{HEAD}:{name}"]).decode()


def replace_once(text: str, before: str, after: str) -> str:
    if text.count(before) != 1:
        raise ValueError("SOURCE_CONTEXT_CHANGED")
    return text.replace(before, after, 1)


BIRTH = r'''
class _OllamaPublicationInstaller(Protocol):
    def _rename_new(self, parent: int, source: str, target: str) -> None: ...


def _ollama_publication_installer() -> _OllamaPublicationInstaller:
    # One fixed existing IMAGE implementation, never a caller module selector.
    if "brain_cli_install" not in sys.modules:
        _load_image("brain_cli_install")
    return cast("_OllamaPublicationInstaller", sys.modules["brain_cli_install"])


class _OllamaPublicationBirth:
    """Private bytes custody only; original Kernel lifetime binding is NOT implemented.

    This object deliberately has no accept/withdraw-after-worker API. A pidfd
    becoming readable does not establish original group/EOF/retiring-IO barriers.
    The Root owner must retain this object before its future fixed fork. No
    current IMAGE call site constructs or dispatches it.
    """

    def __init__(
        self,
        server: server_module.OwnedOllamaServer,
        installed: server_module.InstalledOllamaDescriptor,
    ) -> None:
        if server.root_parent_pid != os.getpid() or server.installed is not installed:
            raise StartupHeldError("OLLAMA_ORIGINAL_ROOT_GRAPH_REQUIRED")
        # All graph facts are rechecked against held native handles. No PID/FD
        # number, caller boolean, path or response establishes this custody.
        server.publication_fds(installed)
        self.server, self.installed = server, installed
        self._installer = _ollama_publication_installer()
        self.parent = -1
        self.file: int | None = None
        self.temporary = ".ollama." + secrets.token_hex(8)
        self.name = "ollama.json"
        self._renamed = False
        self._close_error: BaseException | None = None
        try:
            helper._root_parents(OBSERVATIONS)  # noqa: SLF001 -- Original immutable parent guard.
            created = _create_observations()
            self.parent = os.open(
                OBSERVATIONS, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW | os.O_CLOEXEC
            )
            if created:
                os.fchmod(self.parent, _DIRECTORY_MODE)
            info = os.fstat(self.parent)
            self.parent_identity = _directory_identity(info)
            if (
                info.st_uid != 0
                or stat.S_IMODE(info.st_mode) != _DIRECTORY_MODE
                or self.parent_identity != _directory_identity(OBSERVATIONS.lstat())
            ):
                raise StartupHeldError("OBSERVATION_DIRECTORY_REFUSED")
            # A previous v1/v2 record must be retired through its actual retained
            # owner AFTER original barriers, before this birth is constructed.
            # Matching bytes/owner/mode never permit adoption or replacement.
            if _target(self.parent, self.name) is not None:
                raise StartupHeldError("OLLAMA_PUBLICATION_PRIOR_OWNER_REQUIRED")
            self.file = os.open(
                self.temporary,
                os.O_RDWR | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW | os.O_CLOEXEC,
                _PUBLIC_MODE,
                dir_fd=self.parent,
            )
            os.fchmod(self.file, _PUBLIC_MODE)
            self.birth = _target_identity(os.fstat(self.file))
            self._directory()
        except BaseException as primary:
            # Constructor has not returned or handed resources to a fork. This
            # one unshared constructor rollback is not worker retirement.
            try:
                self._discard_unshared_constructor_birth()
                self._close_unlinked()
            except BaseException as cleanup:
                vars(primary)["ollama_publication_debt"] = self
                raise BaseExceptionGroup("Ollama publication birth", [primary, cleanup]) from primary
            raise

    def _directory(self) -> None:
        if (
            self.parent < 0
            or self.parent_identity != _directory_identity(os.fstat(self.parent))
            or self.parent_identity != _directory_identity(OBSERVATIONS.lstat())
        ):
            raise StartupHeldError("OBSERVATION_DIRECTORY_CHANGED")

    def inherited_fds(self) -> tuple[int, ...]:
        self._directory()
        if self.file is None:
            raise StartupHeldError("OBSERVATION_CUSTODY_UNAVAILABLE")
        return (*self.server.publication_fds(self.installed), self.parent, self.file)

    def write_once(self, value: dict[str, object]) -> tuple[str, int]:
        """Only DATA; no completed/accepted observation or process retirement claim."""
        if os.getpid() == self.server.root_parent_pid or os.getppid() != self.server.root_parent_pid:
            raise StartupHeldError("OLLAMA_FIXED_INHERITED_WORKER_REQUIRED")
        self.inherited_fds()
        if self.file is None or value.get("provider_id") != "ollama":
            raise StartupHeldError("OLLAMA_PUBLICATION_INPUT_REFUSED")
        if (
            os.fstat(self.file).st_size != 0
            or _target_identity(_target(self.parent, self.temporary)) != self.birth
        ):
            raise StartupHeldError("OBSERVATION_BIRTH_CHANGED")
        data = _canonical(value)
        if not 0 < len(data) <= _OBSERVATION_CAP:
            raise StartupHeldError("OBSERVATION_LIMIT")
        try:
            _write_all(self.file, data)
            os.fsync(self.file)
            self._directory()
            if _target_identity(_target(self.parent, self.temporary)) != _target_identity(
                os.fstat(self.file)
            ):
                raise StartupHeldError("OBSERVATION_BIRTH_CHANGED")
            # Atomic NO_REPLACE, including a foreign arrival AFTER any earlier
            # check. Never replace a matching or apparently Root-owned target.
            self._installer._rename_new(self.parent, self.temporary, self.name)  # noqa: SLF001 -- Same original atomic installer primitive.
            self._renamed = True
            os.fsync(self.parent)
            if self.read_owned_bytes() != data:
                raise StartupHeldError("OBSERVATION_OWNED_BYTES_CHANGED")
        except BaseException as primary:
            vars(primary)["ollama_publication_debt"] = self
            raise
        return hashlib.sha256(data).hexdigest(), len(data)

    def read_owned_bytes(self) -> bytes:
        """An owned DATA read, never acceptance of a worker, group or success."""
        self._directory()
        if self.file is None:
            raise StartupHeldError("OBSERVATION_CUSTODY_UNAVAILABLE")
        info = os.fstat(self.file)
        own = _target_identity(info)
        published = _target_identity(_target(self.parent, self.name)) == own
        name = self.name if published else self.temporary
        if (
            not stat.S_ISREG(info.st_mode)
            or info.st_uid != 0
            or info.st_nlink != 1
            or stat.S_IMODE(info.st_mode) != _PUBLIC_MODE
            or not 0 < info.st_size <= _OBSERVATION_CAP
            or _target_identity(_target(self.parent, name)) != own
        ):
            raise StartupHeldError("OBSERVATION_OWNED_INODE_CHANGED")
        data = os.pread(self.file, _OBSERVATION_CAP + 1, 0)
        if (
            len(data) != info.st_size
            or _target_identity(os.fstat(self.file)) != own
            or _target_identity(_target(self.parent, name)) != own
        ):
            raise StartupHeldError("OBSERVATION_OWNED_BYTES_CHANGED")
        return data

    def _discard_unshared_constructor_birth(self) -> None:
        if self.file is None:
            return
        self._directory()
        info = os.fstat(self.file)
        own = _target_identity(info)
        if (
            info.st_size != 0
            or info.st_nlink != 1
            or _target_identity(_target(self.parent, self.temporary)) != own
        ):
            raise StartupHeldError("OLLAMA_PUBLICATION_UNSHARED_ROLLBACK_DEBT")
        tombstone = ".ollama-unshared-retire-" + secrets.token_hex(8)
        self._installer._rename_new(self.parent, self.temporary, tombstone)  # noqa: SLF001 -- Existing NO_REPLACE preserves any foreign destination.
        after = _target_identity(os.fstat(self.file))
        # rename legitimately advances ctime. Keep every other before-field,
        # and compare the named leaf to the actual held descriptor AFTER rename.
        if (
            after is None
            or own is None
            or after[:8] != own[:8]
            or _target_identity(_target(self.parent, tombstone)) != after
        ):
            self._installer._rename_new(self.parent, tombstone, self.temporary)  # noqa: SLF001 -- Restore without overwriting a new foreign leaf.
            raise StartupHeldError("OLLAMA_PUBLICATION_UNSHARED_ROLLBACK_DEBT")
        os.unlink(tombstone, dir_fd=self.parent)
        os.fsync(self.parent)

    def _close_unlinked(self) -> None:
        # Only the failed, not-yet-exposed constructor calls this method. There
        # is intentionally NO public close/withdraw-after-worker API to guess
        # whether original Child/group/EOF/retiring IO are really finished.
        if self._close_error is not None:
            raise self._close_error
        errors: list[BaseException] = []
        if self.file is not None and os.fstat(self.file).st_nlink != 0:
            raise StartupHeldError("OLLAMA_PUBLICATION_LINK_DEBT")
        for name in ("file", "parent"):
            descriptor = getattr(self, name)
            if descriptor is None or descriptor < 0:
                continue
            try:
                os.close(descriptor)
            except BaseException as error:
                errors.append(error)
            else:
                setattr(self, name, None if name == "file" else -1)
        if errors:
            self._close_error = errors[0] if len(errors) == 1 else BaseExceptionGroup(
                "Ollama publication constructor close", errors
            )
            vars(self._close_error)["ollama_publication_debt"] = self
            raise self._close_error
'''


def prepared() -> tuple[dict[str, str], dict[str, str]]:
    names = (
        "deploy/router/brain_startup.py",
        "deploy/router/brain_root_policy.py",
        "deploy/router/brain_ollama_server.py",
    )
    before = {name: source(name) for name in names}
    after = dict(before)
    name = names[2]
    text = after[name]
    text = replace_once(
        text,
        "        try:\n            self._pidfd = os.dup(child.pid_fd)",
        """        try:
            self._parent_pid, self._parent_ppid = os.getpid(), os.getppid()
            self._parent_start = _birth(
                _read(_PROC / str(self._parent_pid) / "stat"),
                self._parent_pid,
                self._parent_ppid,
            )
            self._parent_pidfd = os.pidfd_open(self._parent_pid, 0)
            self._owned.append(self._parent_pidfd)
            _pidfd_owner(self._parent_pidfd, self._parent_pid)
            self._pidfd = os.dup(child.pid_fd)""",
    )
    text = replace_once(
        text,
        "        _budget(self.clock, deadline_ns)\n        pid = self.child.pid",
        """        _budget(self.clock, deadline_ns)
        if os.getpid() != self._parent_pid and os.getppid() != self._parent_pid:
            raise ServerHeldError("SERVER_ORIGINAL_ROOT_PARENT_REQUIRED")
        _pidfd_owner(self._parent_pidfd, self._parent_pid, clock=self.clock, deadline_ns=deadline_ns)
        if _birth(
            _read(_PROC / str(self._parent_pid) / "stat", clock=self.clock, deadline_ns=deadline_ns),
            self._parent_pid,
            self._parent_ppid,
        ) != self._parent_start:
            raise ServerHeldError("SERVER_ROOT_PARENT_IDENTITY")
        _uids(
            _read(_PROC / str(self._parent_pid) / "status", clock=self.clock, deadline_ns=deadline_ns),
            0,
        )
        pid = self.child.pid""",
    )
    text = replace_once(text, "                pid,\n                os.getpid(),", "                pid,\n                self._parent_pid,")
    marker = "    def observe(self, *, deadline_ns: int | None = None) -> ServerObservation:"
    additions = '''    @property
    def root_parent_pid(self) -> int:
        return self._parent_pid

    @property
    def root_parent_start_ticks(self) -> int:
        return self._parent_start

    def publication_fds(self, installed: InstalledOllamaDescriptor) -> tuple[int, ...]:
        """Same original native graph; this is NOT a fork/acceptance capability."""
        if self.installed is not installed or self._probe is not None:
            raise ServerHeldError("SERVER_ORIGINAL_DESCRIPTOR_REQUIRED")
        self._process()
        descriptors = (*self._owned, *installed._owned)  # noqa: SLF001 -- Same concrete public installed-descriptor owner, not a caller FD list.
        if self.child.pid_fd is None:
            raise ServerHeldError("SERVER_RETAINED_CHILD_REQUIRED")
        descriptors = (*descriptors, self.child.pid_fd)
        for descriptor in descriptors:
            if os.get_inheritable(descriptor):
                raise ServerHeldError("SERVER_PUBLICATION_FD_CHANGED")
            os.fstat(descriptor)
        return tuple(sorted(set(descriptors)))

'''
    text = replace_once(text, marker, additions + marker)
    after[name] = text

    name = names[1]
    text = after[name]
    anchor = '        env = tuple((name, _render(text, values)) for name, text in row.env)\n'
    text = replace_once(text, anchor, anchor + '''        if row.provider == "ollama" and command == "VERSION":
            if sum(name == "OLLAMA_HOST" for name, _text in env) != 1:
                raise helper.HeldError("Ollama VERSION environment unavailable")
            env = tuple(
                (name, "127.0.0.1:0" if name == "OLLAMA_HOST" else text)
                for name, text in env
            )
''')
    after[name] = text

    name = names[0]
    text = after[name]
    text = replace_once(text, "from typing import TYPE_CHECKING, Final, NoReturn", "from typing import TYPE_CHECKING, Final, NoReturn, Protocol, cast")
    text = replace_once(text, 'if TYPE_CHECKING or __package__ == "deploy.router":\n', 'if TYPE_CHECKING:\n    from deploy.router import brain_ollama_server as server_module\n\n\nif TYPE_CHECKING or __package__ == "deploy.router":\n')
    parser = '''_OLLAMA_CLI_LINE_COUNT: Final = 2


def _ollama_parse_cli_version(raw: bytes) -> tuple[str, str]:
    lines = raw.splitlines(keepends=True)
    if (
        len(lines) != _OLLAMA_CLI_LINE_COUNT
        or lines[0] != b"Warning: could not connect to a running Ollama instance\\n"
    ):
        raise RuntimeError("CLI_VERSION_UNOBSERVED")
    matched = re.fullmatch(
        rb"Warning: client version is ([0-9]{1,6}\\.[0-9]{1,6}\\.[0-9]{1,6})\\n", lines[1]
    )
    if matched is None:
        raise RuntimeError("CLI_VERSION_UNOBSERVED")
    return matched[1].decode("ascii"), hashlib.sha256(lines[1]).hexdigest()


'''
    text = replace_once(text, "def parse_version(provider: str, stdout: bytes) -> str:", parser + "def parse_version(provider: str, stdout: bytes) -> str:")
    text = replace_once(text, "    pattern = _VERSION_PATTERNS.get(provider)", '''    if type(stdout) is not bytes or not 0 < len(stdout) <= _CAP:
        raise StartupHeldError("CLI_VERSION_UNOBSERVED")
    if provider == "ollama":
        try:
            actual, _public_line_sha256 = _ollama_parse_cli_version(stdout)
        except RuntimeError:
            raise StartupHeldError("CLI_VERSION_UNOBSERVED") from None
        return actual
    pattern = _VERSION_PATTERNS.get(provider)''')
    text = replace_once(text, "def _publish(provider: str, value: dict[str, object]) -> Path:\n", BIRTH.lstrip() + '\n\n\ndef _publish(provider: str, value: dict[str, object]) -> Path:\n    if provider == "ollama":\n        raise StartupHeldError("OLLAMA_ORIGINAL_INHERITED_PUBLICATION_REQUIRED")\n')
    text = replace_once(text, "def _observe(\n", "def _observe_value(\n")
    text = replace_once(text, '    return _publish(\n        provider,\n        {\n            "format": "brain.startup.v1",', '    return {\n            "format": "brain.startup.v1",')
    text = replace_once(text, '        },\n    )\n\n\ndef observe(\n', '        }\n\n\n' + '''def _observe(
    trusted_release: Path,
    provider: str,
    model_fields: dict[str, str],
    *,
    timeout_ms: int,
    frame_timeout_ms: int,
    cleanup_timeout_ms: int,
) -> Path:
    if provider == "ollama":
        raise StartupHeldError("OLLAMA_ORIGINAL_INHERITED_PUBLICATION_REQUIRED")
    value = _observe_value(
        trusted_release, provider, model_fields,
        timeout_ms=timeout_ms, frame_timeout_ms=frame_timeout_ms,
        cleanup_timeout_ms=cleanup_timeout_ms,
    )
    return _publish(provider, value)


def observe(
''')
    # Only the internal DATA factor changes its result type; public v1 methods
    # still call _observe and return the same Path/observation bytes.
    tree = ast.parse(text)
    node = next(n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name == "_observe_value")
    rows = text.splitlines(keepends=True)
    signature = "".join(rows[node.lineno - 1:node.body[0].lineno - 1])
    text = replace_once(text, signature, signature.replace(") -> Path:", ") -> dict[str, object]:"))
    after[name] = text
    for path, content in after.items():
        compile(content, path, "exec")
    return before, after


def write_offer(before: dict[str, str], after: dict[str, str]) -> None:
    patch = "".join(
        "".join(difflib.unified_diff(before[name].splitlines(keepends=True), after[name].splitlines(keepends=True), fromfile="a/" + name, tofile="b/" + name))
        for name in before
    ).encode()
    target = HERE / "inherited-root-publication.closed-parts.patch"
    with target.open("xb") as stream:
        stream.write(patch)
    print(json.dumps({"patch": str(target), "bytes": len(patch), "sha256": hashlib.sha256(patch).hexdigest(), "status": "PARTIAL_OFFER_UNAPPLIED_KERNEL_UNBOUND", "compile": "PASS3_IN_MEMORY_ONLY"}))


if __name__ == "__main__":
    write_offer(*prepared())
