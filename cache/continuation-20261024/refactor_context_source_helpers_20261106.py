from pathlib import Path
R=Path('C:/Users/NSDAA/CRYPTO')
p=R/'.claude/worktrees/p6-image-input-identity/scripts/container_checks.py'
s=p.read_text(encoding='utf-8')
old=s
s=s.replace('MAX_CONTEXT_FILES: Final = 10_000','MAX_CONTEXT_FILES: Final = 10_000\n_MIN_PRINTABLE: Final = 32\n_ASCII_DEL: Final = 127')
s=s.replace('ord(character) < 32 or ord(character) == 127','ord(character) < _MIN_PRINTABLE or ord(character) == _ASCII_DEL')
start=s.index('    directories = {',s.index('def frozen_context_source('))
stop=s.index('    if (\n        _context_input(inventory, MAX_REPLY)',start)
block=s[start:stop]
assert block.endswith('    if set(files) != set(pins):\n        raise ControlError("CONTEXT_SOURCE_ARCHIVE")\n')
helper='''def _context_zip_files(
    archive_bytes: bytes,
    head: str,
    pins: dict[str, str],
    blobs: dict[str, tuple[str, str]],
) -> dict[str, bytes]:
'''+block+'    return files\n\n\n'
s=s[:start]+'    files = _context_zip_files(archive_bytes, head, cast("dict[str, str]", pins), blobs)\n'+s[stop:]
at=s.index('def frozen_context_source(')
s=s[:at]+helper+s[at:]
s=s.replace('def frozen_context_source(inventory: Path, archive: Path) -> FrozenContextSource:','def _frozen_context_source(inventory: Path, archive: Path) -> FrozenContextSource:',1)
wrapper='''def frozen_context_source(inventory: Path, archive: Path) -> FrozenContextSource:
    """Closed source-capture boundary; malformed input never echoes native exceptions."""
    try:
        return _frozen_context_source(inventory, archive)
    except ControlError:
        raise
    except (
        OSError,
        ValueError,
        RuntimeError,
        EOFError,
        NotImplementedError,
        zipfile.BadZipFile,
        subprocess.SubprocessError,
    ):
        raise ControlError("CONTEXT_SOURCE_REFUSED") from None


'''
at=s.index('@dataclass(frozen=True)\nclass Resource:')
s=s[:at]+wrapper+s[at:]
assert p.read_text(encoding='utf-8')==old
p.write_text(s,encoding='utf-8')
