"""Private207 extraction of qualified source/pin helpers; no native execution entrypoint."""
from pathlib import Path
import hashlib, json, os, re, stat, subprocess, zipfile
R = Path("C:/Users/NSDAA/CRYPTO")
B = R / ".cache/p6-full-closure/canary-schedule-20261113/startup-vertical-source-lease-v1"
P = Path(__file__).parent
PYTHON = "C:/Python314/python.exe"
DENIED = "007735c8c2f6a76bc7e5788597dbf8b32228b47f"
SOURCE3 = {'scripts/sync_state.py': 'c0605db73378d921fb00cd751253a374b2af46a4bc97c2e01f59b6e382466719', 'tests/unit/scaffold/test_sync_state.py': 'ec60d2aef62df6c63560b1e0929bd57e07e103c5412f9df47c3ccd889c41cc7b'}
ORIGINAL = {'run_with_receipt.py': '845695485b40e79b69cfa258260bb698f6058bab58610603cee364f03132d3db', 'pregate.py': '42f09de2ed39fcfc74b8e9bc51a6e4c424839bcb1abd65dec5f89db8a07d2ae9', 'self_oracle_guard.py': 'd01b18e0ecee4e6acccbe1c4fc9aa1d50455c3a6d84be1bb0b880a33160acc58'}

def require(value, message):
    if not value:
        raise RuntimeError(message)

def sha(raw):
    return hashlib.sha256(raw).hexdigest()

def save(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes((json.dumps(value, indent=2, ensure_ascii=True) + "\n").encode("utf-8"))

def error_record(error):
    return {"type": type(error).__name__, "message": str(error)}

def git(tree, *args):
    return subprocess.check_output(
        ["git", "-c", "core.fsmonitor=false", "-C", str(tree), *args],
        env={**os.environ, "GIT_OPTIONAL_LOCKS": "0"},
    )

def safe_name(name):
    require(isinstance(name, str) and re.fullmatch(r"[A-Za-z0-9_./\[\]-]+", name), "unsupported name")
    reserved = {"CON", "PRN", "AUX", "NUL", "CLOCK$", "CONIN$", "CONOUT$"}
    reserved |= {f"{prefix}{i}" for prefix in ("COM", "LPT") for i in range(1, 10)}
    for part in name.split("/"):
        require(part not in ("", ".", "..") and not part.endswith((".", " "))
                and part.split(".", 1)[0].upper() not in reserved, "ambiguous name")
    require(name.rsplit("/", 1)[-1].casefold() != "bootstrap.toml", "protected name")
    return name

def metadata(raw, *, index=False):
    require(raw and raw.endswith(b"\0") and b"\0\0" not in raw, "incomplete metadata")
    rows, folded = {}, set()
    for entry in raw[:-1].split(b"\0"):
        fields, named = entry.split(b"\t", 1)
        a, b, c = fields.decode("ascii").split()
        mode, kind, oid = (a, "blob", b) if index else (a, b, c)
        require(not index or c == "0", "non-stage-zero index")
        name = safe_name(named.decode("utf-8"))
        require(mode in ("100644", "100755") and kind == "blob", "unsupported object")
        require(re.fullmatch(r"[0-9a-f]{40}", oid) and oid != DENIED, "protected object")
        require(name not in rows and name.casefold() not in folded, "ambiguous tree")
        rows[name] = (mode, oid)
        folded.add(name.casefold())
    return rows

def capture(tree, cut, output):
    """Metadata exclusion precedes every tracked physical path/read/status."""
    require(git(tree, "rev-parse", "HEAD").decode().strip() == cut["head"], "HEAD drift")
    require(git(tree, "rev-parse", "HEAD^{tree}").decode().strip() == cut["tree"], "tree drift")
    raw = git(tree, "ls-tree", "-r", "-z", "HEAD")
    rows = metadata(raw)
    index = git(tree, "ls-files", "--stage", "-z")
    require(metadata(index, index=True) == rows and len(rows) == cut["count"], "index/census drift")
    save(output.with_suffix(".metadata.json"), {"source": cut, "rows": rows, "index_sha256": sha(index)})
    hashes = {}
    with zipfile.ZipFile(output, "x", compression=zipfile.ZIP_DEFLATED) as archive:
        for name, (_, oid) in rows.items():
            leaf = tree
            for component in name.split("/"):
                leaf = leaf / component
                info = leaf.lstat()
                require(not stat.S_ISLNK(info.st_mode) and not (getattr(info, "st_file_attributes", 0) & 0x400), "reparse source")
            require(stat.S_ISREG(info.st_mode), "nonregular source")
            body = leaf.read_bytes()
            require(hashlib.sha1(b"blob " + str(len(body)).encode() + b"\0" + body).hexdigest() == oid, "physical blob mismatch")
            hashes[name] = sha(body)
            archive.writestr(name, body)
    require(git(tree, "ls-tree", "-r", "-z", "HEAD") == raw
            and git(tree, "ls-files", "--stage", "-z") == index
            and git(tree, "rev-parse", "HEAD").decode().strip() == cut["head"], "capture drift")
    require(not git(tree, "status", "--porcelain").strip(), "dirty source")
    require(all(hashes.get(name) == digest for name, digest in SOURCE3.items()), "source3 changed")
    save(output.with_suffix(".hashes.json"), hashes)
    return hashes

def pinned_bytes(record):
    path = Path(record["path"])
    require(path.is_absolute() and path.is_relative_to(B), "unowned evidence path")
    relative = path.relative_to(B)
    require(relative.parts and all(part not in ("", ".", "..") for part in relative.parts), "evidence traversal")
    leaf = B
    for part in relative.parts:
        safe_name(part)
        leaf = leaf / part
        info = leaf.lstat()
        require(not stat.S_ISLNK(info.st_mode) and not (getattr(info, "st_file_attributes", 0) & 0x400), "reparse evidence")
    require(stat.S_ISREG(info.st_mode) and path.resolve().is_relative_to(B.resolve()), "nonregular or escaped evidence")
    raw = path.read_bytes()
    require(sha(raw) == record["sha256"], "evidence pin drift")
    return raw

def pinned_json(record):
    return json.loads(pinned_bytes(record))

def check_tools(tools):
    for path, raw in tools.items():
        require(path.read_bytes() == raw, "owned tool changed: " + path.name)

def check_refs(cut, expected_refs):
    require(git(R, "rev-parse", "origin/main").decode().strip() == expected_refs["origin_main"], "origin drift")
    require(git(R, "merge-base", expected_refs["origin_main"], cut["head"]).decode().strip()
            == expected_refs["default_merge_base"], "default base drift")
