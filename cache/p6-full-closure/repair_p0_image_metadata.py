from pathlib import Path
import hashlib
import json
import os

ROOT=Path('C:/Users/NSDAA/CRYPTO');WORK=ROOT/'.claude/worktrees/wf_9d669769-6a3-9';HERE=ROOT/'.cache/p6-full-closure/p0-native-router-kit-20261031/windows-metadata-repair-v3';HERE.mkdir(exist_ok=False)
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
names=['scripts/router_p0_image.py','tests/unit/deploy/test_p0_probe.py'];base=ROOT/'.cache/router/trader-vps-0.1.2-arm64.tar';named=base.lstat()
with base.open('rb') as f:opened=os.fstat(f.fileno());after=base.lstat()
fields=['st_dev','st_ino','st_mode','st_uid','st_gid','st_nlink','st_size','st_mtime_ns','st_ctime_ns'];differences={k:{'named':getattr(named,k),'opened':getattr(opened,k),'named_after':getattr(after,k)} for k in fields if getattr(named,k)!=getattr(opened,k)}
assert set(differences)=={'st_ctime_ns'} and all(getattr(named,k)==getattr(after,k) for k in fields)
claim=dict(format='p6.p0-actual-Windows-file-stat-domain-remedy.v3',owner='ROOT01a187fc/win-naji; parent-only',existing_only=names,before_CAS={n:sha(WORK/n) for n in names},actual_failure='Image first actual Windows build refused INPUT_CHANGED before output creation. Native lstat vs fstat differs ONLY st_ctime_ns on the unchanged retained base; first log preserved.',actual_differences=differences,scope='Keep full ctime/mtime/inode/owner/size/mode snapshots within EACH API domain; link path and opened file by identical other native fields, then check path against path snapshot and descriptor against descriptor snapshot. Never drop both mutation clocks or weaken base descriptor/hash/OCI/regular/singlelink/exclusive output guards. Fix input and output capture consistently; no probe/runtime change.',new_controls='Simulated distinct ctime domains only (explicit DATA) on actual files +same-domain ctime mutation refusal and native output digest. Actual Windows build validates real host behavior; original Linux unit controls remain required.',native='Focused new and concretely affected pure OCI tests +actual Windows image build NEXT; no ARM execution/hardware/P0 acceptance.',phase_closed=False)
(HERE/'CLAIM.json').write_text(json.dumps(claim,indent=2)+'\n',encoding='utf-8')
for n in names:
    p=HERE/'before'/n;p.parent.mkdir(parents=True,exist_ok=True);p.write_bytes((WORK/n).read_bytes())
p=WORK/names[0];text=p.read_text(encoding='utf-8');start=text.index('def _input(');end=text.index('\n\ndef _manifest(',start)
text=text[:start]+'''def _same_entry(named: os.stat_result, opened: os.stat_result) -> bool:
    # Windows path/handle APIs expose different ctime meanings. Each complete
    # timestamp is still checked within its own API domain before and after IO.
    return _stamp(named)[:-1] == _stamp(opened)[:-1]


def _input(path: Path, limit: int) -> tuple[BinaryIO, tuple[os.stat_result, os.stat_result]]:
    named = path.lstat()
    if not stat.S_ISREG(named.st_mode) or named.st_nlink != 1 or not 0 < named.st_size <= limit:
        raise ImageError("INPUT_FILE")
    stream = path.open("rb")
    opened = os.fstat(stream.fileno())
    if not _same_entry(named, opened):
        stream.close()
        raise ImageError("INPUT_CHANGED")
    return stream, (named, opened)


def _check_input(
    path: Path, stream: BinaryIO, before: tuple[os.stat_result, os.stat_result]
) -> None:
    named, opened = before
    if _stamp(os.fstat(stream.fileno())) != _stamp(opened) or _stamp(path.lstat()) != _stamp(named):
        raise ImageError("INPUT_CHANGED")
'''+text[end:]
text=text.replace('''    if _stamp(path.lstat()) != _stamp(after_write):
        raise ImageError("OUTPUT_CHANGED")''','''    named = path.lstat()
    if not _same_entry(named, after_write):
        raise ImageError("OUTPUT_CHANGED")''')
text=text.replace('''        path.lstat()
    ) != _stamp(after_write):''','''        path.lstat()
    ) != _stamp(named):''')
p.write_text(text,encoding='utf-8',newline='\n')
p=WORK/names[1];text=p.read_text(encoding='utf-8');text+='''

def shifted_ctime(info: os.stat_result, shift: int) -> os.stat_result:
    """DATA: distinct path/handle ctime semantics, never a measured hardware fact."""
    return os.stat_result(
        tuple(info),
        {"st_atime_ns": info.st_atime_ns, "st_mtime_ns": info.st_mtime_ns,
         "st_ctime_ns": info.st_ctime_ns + shift},
    )


@pytest.mark.parametrize("mutation", ["path", "descriptor"])
def test_image_input_keeps_both_ctime_domains_and_refuses_each_native_change(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, mutation: str
) -> None:
    path = tmp_path / "input.bin"
    path.write_bytes(b"unchanged")
    native = Path.lstat
    shift = 1_000_000_000
    named_mutated = False

    def lstat(owner: Path) -> os.stat_result:
        result = native(owner)
        return shifted_ctime(result, shift + int(named_mutated)) if owner == path else result

    monkeypatch.setattr(Path, "lstat", lstat)
    stream, before = image._input(path, 100)
    with stream:
        image._check_input(path, stream, before)
        if mutation == "path":
            named_mutated = True
        else:
            native_fstat = os.fstat

            def fstat(fd: int) -> os.stat_result:
                result = native_fstat(fd)
                return shifted_ctime(result, 1) if fd == stream.fileno() else result

            monkeypatch.setattr(os, "fstat", fstat)
        with pytest.raises(image.ImageError, match="^INPUT_CHANGED$"):
            image._check_input(path, stream, before)


def test_image_output_digest_links_actual_file_without_equating_ctime_domains(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    path = tmp_path / "output.bin"
    native = Path.lstat

    def lstat(owner: Path) -> os.stat_result:
        result = native(owner)
        return shifted_ctime(result, 1_000_000_000) if owner == path else result

    monkeypatch.setattr(Path, "lstat", lstat)
    with path.open("x+b") as stream:
        stream.write(b"actual output")
        stream.flush()
        os.fsync(stream.fileno())
        digest_, size = image._output_digest(path, stream)
    assert digest_ == hashlib.sha256(b"actual output").hexdigest()
    assert size == len(b"actual output")
''';p.write_text(text,encoding='utf-8',newline='\n')
print(json.dumps(dict(files=names,actual_differences=differences,statics='UNRUN',native='UNRUN')),flush=True)
