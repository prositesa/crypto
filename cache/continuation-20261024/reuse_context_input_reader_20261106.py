from pathlib import Path
import hashlib,json
R=Path('C:/Users/NSDAA/CRYPTO');T=R/'.claude/worktrees/p6-image-input-identity'
C=R/'.cache/p6-full-closure/image-input-identity-20261106/source-capture-smoke-99d1'
p=T/'scripts/container_checks.py';before=p.read_bytes();s=before.decode('utf-8')
(C/'container_checks.before_io_reuse.py').write_bytes(before)
(C/'FIRST_SMOKE_FAILURE.json').write_text(json.dumps({'status':'HOST_SMOKE_RED_BEFORE_GIT_CAPTURE_NO_NATIVE_IMAGE_TEST','source_sha256':hashlib.sha256(before).hexdigest(),'failure':'CONTEXT_INPUT_IDENTITY','actual_evidence':'FAILED_WINDOWS_METADATA_OBSERVATION.json shows same nativefile/dev/inode/size/write but CPythonWindows fstat andlstat st_ctime_ns semanticsdiffer. KnownexistingB10 auditedreader already handlesnativeChangeTime.','repair':'Reuse SAMEexistingbuild_image_context._directory/_read (Windowsnativeheldhandle+BasicInfoandPOSIXheldFD), no metadatafield omission/guardwaiver. Helper stillunwired/incomplete.'},indent=2)+'\n',encoding='utf-8')
s=s.replace('import os\n','').replace('import subprocess\n','import subprocess\nimport sys\n',1)
marker='SOURCE_FILES: Final = ('
at=s.index(marker)
addition='''# Isolated development CLI imports only this repository's existing audited context reader.
if __package__ in {None, ""}:
    sys.path.insert(0, str(Path(__file__).resolve(strict=True).parents[1]))

from scripts.deploy import build_image_context as context_builder

'''
s=s[:at]+addition+s[at:]
start=s.index('def _input_identity(');stop=s.index('def _context_source_name(',start)
replacement='''def _context_input(path: Path, maximum: int) -> bytes:
    """Reuse B10's native held-handle/FD reader, including Windows ChangeTime checks."""
    absolute = path.absolute()
    try:
        context_builder._directory(absolute.parent)
        return context_builder._read(absolute, maximum)
    except (context_builder.ContextError, OSError, AttributeError):
        raise ControlError("CONTEXT_INPUT_REFUSED") from None


'''
s=s[:start]+replacement+s[stop:]
assert p.read_bytes()==before
p.write_text(s,encoding='utf-8')
