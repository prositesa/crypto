from pathlib import Path
import ast
root=Path(r'C:/Users/NSDAA/CRYPTO/.cache/p7-claude-provider/continuation-20261124/s1')
source=(root/'before/deploy/router/trader_release.py').read_text(encoding='utf-8')
replacements={
'_CliResources': '''@dataclass(slots=True)
class _CliResources:
    """Retire real CLI descriptors once, preserving the first operation failure."""

    held: dict[int, tuple[str, Directory | None]] = field(default_factory=dict)
    primary: BaseException | None = None
    later: list[BaseException] = field(default_factory=list)

    def remember(self, error: BaseException) -> None:
        if self.primary is None:
            self.primary = error
        elif error is not self.primary and all(error is not item for item in self.later):
            self.later.append(error)

    def hold(self, fd: int, label: str, directory: Directory | None = None) -> None:
        if fd in self.held:
            raise ReleaseError("CLI_DESCRIPTOR_ALREADY_HELD")
        self.held[fd] = label, directory

    def close(self, fd: int) -> None:
        _, directory = self.held.pop(fd)
        if directory is not None:
            directory.fd = -1
        try:
            os.close(fd)
        except BaseException as error:
            prior = self.primary
            self.remember(error)
            if prior is None:
                raise

    def finish(self) -> None:
        for fd in reversed(tuple(self.held)):
            with suppress(BaseException):  # close records every failure before re-raising.
                self.close(fd)
        if self.primary is not None:
            if self.later:
                causes = ([self.primary.__cause__] if self.primary.__cause__ is not None else [])
                raise self.primary from BaseExceptionGroup(
                    "CLI_INTAKE_CLEANUP_FAILED", [*causes, *self.later]
                )
            raise self.primary
''',
'_cli_session': '''@contextmanager
def _cli_session(root: Directory) -> Iterator[_CliDirectory]:
    resources = _CliResources()
    try:
        yield _CliDirectory(root, "", root.fd, resources, borrowed=True)
    except BaseException as error:  # noqa: BLE001 - preserve cancellation through cleanup.
        resources.remember(error)
    finally:
        resources.finish()
''',
'_cli_failed': '''def _cli_remove_stage(versions: _CliDirectory, name: str) -> None:
    """Remove only this job's exclusive temporary name and its fixed regular files."""
    versions.check()
    try:
        fd = os.open(name, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW, dir_fd=versions.fd)
    except FileNotFoundError:
        return  # Atomic publication already consumed this job's temporary name.
    versions.resources.hold(fd, "cleanup:" + name)
    try:
        details = os.fstat(fd)
        if details.st_uid != versions.owner or details.st_mode & 0o022:
            raise ReleaseError("CLI_STAGE_OWNER_REFUSED")
        entries = os.listdir(fd)
        if set(entries) - {CLI_BUNDLE, CLI_RECORD}:
            raise ReleaseError("CLI_STAGE_MEMBERS_REFUSED")
        for member in entries:
            info = os.stat(member, dir_fd=fd, follow_symlinks=False)
            if (
                not stat.S_ISREG(info.st_mode)
                or info.st_uid != versions.owner
                or info.st_nlink != 1
            ):
                raise ReleaseError("CLI_STAGE_MEMBER_REFUSED")
            os.unlink(member, dir_fd=fd)
    except BaseException as error:
        versions.resources.remember(error)
        raise
    finally:
        versions.resources.close(fd)
    os.rmdir(name, dir_fd=versions.fd)
    os.fsync(versions.fd)
''',
'_cli_write': '''def _cli_write(
    versions: _CliDirectory, provider: str, version: str, data: bytes
) -> dict[str, object]:
    """Publish an exclusive temporary intake; always clean this job's temporary name."""
    row: dict[str, object] = {
        "v": 1,
        "provider": provider,
        "version": version,
        "bundle_sha256": rm.digest(data),
        "bundle_bytes": len(data),
        "state": CLI_PENDING,
    }
    name = "stage-" + secrets.token_hex(16)
    created = False
    stage = None
    try:
        versions.check()
        os.mkdir(name, 0o750, dir_fd=versions.fd)
        created = True
        os.chown(name, versions.owner, versions.group, dir_fd=versions.fd, follow_symlinks=False)
        stage = versions.child(name)
        stage.write(CLI_BUNDLE, data)
        content = (json.dumps(row, sort_keys=True, separators=(",", ":")) + "\\n").encode("ascii")
        stage.write(CLI_RECORD, content)
        os.fsync(stage.fd)
        stage.close()
        _rename_new(versions, name, version)
    except BaseException as error:  # noqa: BLE001 - preserve first failure and cancellation.
        versions.resources.remember(error)
        raise
    finally:
        if stage is not None:
            try:
                stage.close()
            except BaseException as error:  # noqa: BLE001 - finish reports retirement failures.
                versions.resources.remember(error)
        if created:
            try:
                _cli_remove_stage(versions, name)
            except BaseException as error:  # noqa: BLE001 - finish preserves any earlier failure.
                versions.resources.remember(error)
    return row
''',
'_cli_native_result': '''def _cli_native_result(root: Directory, words: tuple[str, ...]) -> dict[str, object]:
    """Retire actual CLI descriptors before main emits its result."""
    resources = _CliResources()
    resources.hold(root.fd, "root", root)
    result: dict[str, object] = {}
    try:
        receiver = Receiver(root, NativeCommands(), None, None)
        if words[0] == "cli-install":
            result = receiver.cli_install(words[1], words[2], read_bundle(sys.stdin.buffer))
        else:
            result = receiver.cli_listing()
    except BaseException as error:  # noqa: BLE001 - preserve first failure through root close.
        resources.remember(error)
    finally:
        resources.finish()
    return result
''',
'_command_failure': '''def _command_failure() -> str:
    return '{"state":"REFUSED","reason":"RELEASE_COMMAND_REFUSED"}\\n'
'''
}
tree=ast.parse(source)
lines=source.splitlines(keepends=True)
changes=[]
for node in tree.body:
    if isinstance(node,(ast.FunctionDef,ast.ClassDef)):
        if node.name=='_CliIntakeFailure':
            start=min([node.lineno]+[d.lineno for d in node.decorator_list])-1
            changes.append((start,node.end_lineno,''))
        if node.name in replacements:
            start=min([node.lineno]+[d.lineno for d in node.decorator_list])-1
            changes.append((start,node.end_lineno,replacements[node.name]))
for start,end,value in sorted(changes,reverse=True):
    lines[start:end]=[value]
source=''.join(lines)
old='''            # Pending obligation BEFORE mkdir. A failed first stat leaves identity unknown.
            self.resources.stage, self.resources.identity = name, None
            self.resources.phase = "CREATION_UNKNOWN"
            os.mkdir(name, 0o750, dir_fd=self.fd)
            created = os.stat(name, dir_fd=self.fd, follow_symlinks=False)
            self.resources.identity = _identity(created)
            os.chown(name, self.owner, self.group, dir_fd=self.fd, follow_symlinks=False)
            child = self.child(name)
            if child.identity != self.resources.identity:
                raise ReleaseError("CLEANUP_IDENTITY_REFUSED")  # noqa: TRY301 - capture first error.
'''
new='''            os.mkdir(name, 0o750, dir_fd=self.fd)
            os.chown(name, self.owner, self.group, dir_fd=self.fd, follow_symlinks=False)
            child = self.child(name)
'''
assert old in source
source=source.replace(old,new).replace('from dataclasses import dataclass, field, fields, replace','from dataclasses import dataclass, field, fields').replace('Final, NoReturn, Protocol','Final, Protocol')
source=source.replace('_cli_session(self.root, version)','_cli_session(self.root)').replace('_cli_session(self.root, None)','_cli_session(self.root)')
source=source.replace('''                        "state": "HOLD",
                        "reason": "UNPUBLISHED_INTAKE",''','''                        "reason": "UNPUBLISHED_INTAKE",''')
source=source.replace('except (OSError, ValueError, subprocess.SubprocessError) as error:\n        sys.stdout.write(_command_failure(words, error))','except (OSError, ValueError, subprocess.SubprocessError):\n        sys.stdout.write(_command_failure())')
assert '_CliIntakeFailure' not in source
assert '.phase' not in source
f=root/'candidate/deploy/router/trader_release.py'
f.parent.mkdir(parents=True,exist_ok=True)
f.write_text(source,encoding='utf-8',newline='\n')
print('candidate source AST nodes',len(ast.parse(source).body))
