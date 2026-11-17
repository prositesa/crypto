from pathlib import Path
import difflib
import hashlib

D = Path(__file__).parent
raw = (D.parent / 'DELEGATED_INPUTS.py').read_bytes()
assert hashlib.sha256(raw).hexdigest() == '5347bd1b854a9a53531984b6f14e5bf2ee0fc134667ae48d36d37bf112b6f3ff'
text = raw.decode('utf-8')
new = '''CPYTHON_SOURCE_LOADER_SHA256 = "3562b2fe92d20c72c29d21614c354703989974cb9cd867b57c56d2f0484c0dd9"


def qualify_editable_pyc(path, root, verified_sources, loader_sha256):
    """Only stale timestamp-tagged caches can avoid reading their inactive body.

    The pinned SourceLoader validates timestamp/size before _compile_bytecode.
    Legacy, valid-header, hash-mode and unknown caches retain strict auth.
    """
    require(loader_sha256 == CPYTHON_SOURCE_LOADER_SHA256, "unqualified CPython source loader")
    if path.parent.name != "__pycache__":
        return authenticate_pyc(path, root, verified_sources)
    source, optimize = source_of_pyc(path)
    require(source in verified_sources, "editable cache lacks authenticated source")
    info = metadata(path, root)
    require(stat.S_ISREG(info.st_mode), "nonregular editable bytecode")
    with path.open("rb") as stream:
        header = stream.read(16)
    after = metadata(path, root)
    require((info.st_dev, info.st_ino, info.st_size, info.st_mtime_ns) ==
            (after.st_dev, after.st_ino, after.st_size, after.st_mtime_ns), "editable cache changed during header read")
    if len(header) == 16 and header[:4] == importlib.util.MAGIC_NUMBER and struct.unpack("<I", header[4:8])[0] == 0:
        source_data = safe_file(source, root)
        require(digest(source_data) == verified_sources[source], "editable source changed")
        source_info = metadata(source, root)
        old_mtime, old_size = struct.unpack("<II", header[8:16])
        current_mtime = int(source_info.st_mtime) & 0xFFFFFFFF
        current_size = len(source_data)
        if old_mtime != current_mtime or old_size != current_size:
            return {"status": "STALE_INACTIVE", "mode": "timestamp", "optimize": optimize,
                    "header_sha256": digest(header), "header_mtime": old_mtime, "header_size": old_size,
                    "current_source_mtime": current_mtime, "current_source_size": current_size,
                    "source_sha256": verified_sources[source], "bytecode_payload_read": False,
                    "source_loader_sha256": loader_sha256}
    return authenticate_pyc(path, root, verified_sources)


'''
text = text.replace('def git(tree, *args):', new + 'def git(tree, *args):')
text = text.replace('def capture(work, output, resume=None):', 'def capture(work, output, resume=None, completed_distribution=None):')
text = text.replace('    result["packages"], result["compiled_caches"], result["bytecode_namespaces"] = distribution_capture(candidates, output.with_suffix(".package-progress.jsonl"), resume=resume)', '''    if completed_distribution is None:
        result["packages"], result["compiled_caches"], result["bytecode_namespaces"] = distribution_capture(candidates, output.with_suffix(".package-progress.jsonl"), resume=resume)
    else:
        require(resume is None, "two distribution admission paths")
        result["packages"], result["compiled_caches"], result["bytecode_namespaces"] = completed_distribution
        result["distribution_reuse"] = "REVIEWED_COMPLETED_JOURNAL_TAIL_ONLY"''')
text = text.replace('    result["editable_compiled_caches"] = {path.relative_to(R).as_posix(): authenticate_pyc(path, R, verified_src) for path in sorted(pycs)}', '''    loader_sha256 = digest(safe_file(BASE / "Lib/importlib/_bootstrap_external.py", BASE))
    require(loader_sha256 == CPYTHON_SOURCE_LOADER_SHA256, "CPython source loader drift")
    result["editable_source_loader_sha256"] = loader_sha256
    # Durable completed-tail checkpoint before any editable-cache classification.
    with output.with_suffix(".tail-inputs.json").open("xb") as stream:
        stream.write((json.dumps({**result, "status": "TAIL_INPUTS_COMPLETE_EDITABLE_CACHE_CLASSIFICATION_PENDING"}, indent=2) + "\\n").encode("utf-8"))
    result["editable_compiled_caches"] = {path.relative_to(R).as_posix(): qualify_editable_pyc(path, R, verified_src, loader_sha256) for path in sorted(pycs)}''')
assert text != raw.decode('utf-8') and 'qualify_editable_pyc(path, R' in text
(D / 'PROPOSED_DELEGATED_INPUTS.py').write_bytes(text.encode('utf-8'))
(D / 'DIFF_FROM_5347.patch').write_text(''.join(difflib.unified_diff(raw.decode('utf-8').splitlines(True), text.splitlines(True), fromfile='DELEGATED_INPUTS.5347.py', tofile='DELEGATED_INPUTS.stale.py')), encoding='utf-8')
print(hashlib.sha256(text.encode('utf-8')).hexdigest())
