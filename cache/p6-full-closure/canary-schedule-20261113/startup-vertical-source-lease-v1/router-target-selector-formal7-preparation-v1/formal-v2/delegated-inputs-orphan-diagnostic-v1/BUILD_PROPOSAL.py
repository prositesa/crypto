from pathlib import Path
import hashlib

P = Path(__file__).parent
original = P.parent / "DELEGATED_INPUTS.py"
raw = original.read_bytes()
assert hashlib.sha256(raw).hexdigest() == "1ea4266d7a81917b168b02f3150b591de1079dbc7c76713f1b6859a9a9ed70e5"
source = raw.decode("utf-8")
replacement = r'''
class PackageProgress:
    """Append-only bounded facts. A partial journal is never capture acceptance."""
    def __init__(self, path, record_manifest):
        self.path = path
        self.sequence = 0
        component(path.name)
        require(path.is_absolute() and path.is_relative_to(P) and ".." not in path.relative_to(P).parts,
                "unowned package checkpoint")
        require(stat.S_ISDIR(metadata(path.parent, P).st_mode), "checkpoint parent")
        self.stream = path.open("xb")
        self.emit("BEGIN", {"helper_sha256": digest(Path(__file__).read_bytes()),
                            "record_manifest": record_manifest,
                            "scope": "STATIC_PACKAGE_FACTS_NOT_CAPTURE_ACCEPTANCE"})

    def emit(self, kind, data):
        self.sequence += 1
        self.stream.write((json.dumps({"sequence": self.sequence, "kind": kind, "data": data},
                                      sort_keys=True) + "\n").encode("utf-8"))
        self.stream.flush()
        os.fsync(self.stream.fileno())

    def close(self):
        self.stream.close()


def checkpoint_package_candidates(path):
    """Return already captured bounded facts, not permission to skip current input proof.

    The owner must qualify the same frozen toolchain generation before reusing
    these facts. This function never treats metadata equality as content proof.
    """
    raw = safe_file(path, P)
    frames = [json.loads(line) for line in raw.splitlines()]
    require(frames and frames[0]["kind"] == "BEGIN", "checkpoint missing BEGIN")
    require([frame["sequence"] for frame in frames] == list(range(1, len(frames) + 1)), "checkpoint sequence")
    packages = {}
    for frame in frames:
        if frame["kind"] == "STATIC_PACKAGE_COMPLETE":
            item = frame["data"]
            require(item["distribution"] not in packages, "duplicate package checkpoint")
            packages[item["distribution"]] = item
    return {"status": "CANDIDATE_FACTS_REQUIRE_SAME_FROZEN_INPUT_QUALIFICATION",
            "begin": frames[0]["data"], "packages": packages,
            "terminal": frames[-1]["kind"], "source_sha256": digest(raw)}


def bytecode_source_metadata(path):
    if path.parent.name != "__pycache__":
        require(path.suffix == ".pyc", "not bytecode")
        return path.with_suffix(".py"), True, False
    match = re.fullmatch(r"(.+)\.(cpython-[0-9]+)(?:\.opt-[0-9]+|-pytest-[A-Za-z0-9_.-]+)?\.pyc", path.name)
    require(match is not None, "unknown tagged bytecode name")
    source = path.parent.parent / (match.group(1) + ".py")
    normal = re.fullmatch(r"(.+)\." + re.escape(sys.implementation.cache_tag) + r"(?:\.opt-[12])?\.pyc", path.name) is not None
    return source, normal, True


def classify_bytecode(path, owners, selected_infos, namespace_dirs, module_names):
    source, normal, tagged = bytecode_source_metadata(path)
    source_owners = set(owners.get(source, ()))
    selected = bool(source_owners & selected_infos) or any(path.is_relative_to(root) for root in namespace_dirs)
    if source.parent == SITE and source.stem in module_names:
        selected = True
    if selected:
        require(normal and bool(source_owners & selected_infos), "selected bytecode has no authenticated normal source")
        return "EXECUTED_NAMESPACE", source, source_owners
    require(tagged and source_owners, "unowned or legacy bytecode outside selected namespace")
    return "OUTSIDE_EXECUTED_NAMESPACE", source, source_owners


def distribution_capture(candidates, checkpoint_path=None):
    """All installed static inputs; bytecode execution proof only for the fixed13."""
    result, verified, records, owners, roots, deferred = {}, {}, {}, {}, set(), set()
    progress = None
    stage, active = "RECORD_METADATA", None
    failure = None
    try:
        infos = [path for path, info in candidates if stat.S_ISDIR(info.st_mode) and path.name.endswith(".dist-info")]
        selected_infos = set()
        for prefix in PACKAGES:
            matches = [info.name for info in infos if info.name.startswith(prefix + "-")]
            require(len(matches) == 1, "ambiguous selected distribution: " + prefix)
            selected_infos.add(matches[0])
        declarations = {}
        for info in sorted(infos):
            active = info.name
            record_raw = safe_file(info / "RECORD", V)
            rows, seen = [], set()
            for values in csv.reader(io.StringIO(record_raw.decode("utf-8"))):
                require(len(values) == 3, "malformed RECORD row")
                named, encoded, size = values
                path = record_path(named)
                require(path not in seen, "duplicate RECORD path")
                seen.add(path)
                metadata(path, V)
                declaration = (encoded, size)
                require(path not in declarations or declarations[path] == declaration, "conflicting installed RECORD owners")
                declarations[path] = declaration
                owners.setdefault(path, set()).add(info.name)
                rows.append((path, encoded, size))
                if path.suffix == ".pyc":
                    deferred.add(path)
                if path.is_relative_to(SITE):
                    roots.add(SITE / path.relative_to(SITE).parts[0])
            records[info.name] = {"record_sha256": digest(record_raw), "rows": rows}
        manifest = {name: {"record_sha256": record["record_sha256"], "rows": len(record["rows"])}
                    for name, record in records.items()}
        if checkpoint_path is not None:
            progress = PackageProgress(checkpoint_path, manifest)
        selected_paths = {path for path, who in owners.items() if who & selected_infos}
        namespace_dirs, module_names = set(), set()
        for path in selected_paths:
            if not path.is_relative_to(SITE):
                continue
            top = SITE / path.relative_to(SITE).parts[0]
            if top.name == "__pycache__" or top.name.endswith(".dist-info"):
                continue
            if stat.S_ISDIR(metadata(top, V).st_mode):
                namespace_dirs.add(top)
                module_names.add(top.name)
            else:
                module_names.add(top.name.split(".", 1)[0])
        stage = "STATIC_PACKAGE_INTEGRITY"
        for name, record in records.items():
            active = name
            rows = {}
            for path, encoded, size in record["rows"]:
                relative = path.relative_to(V).as_posix()
                if path.suffix == ".pyc":
                    rows[relative] = {"kind": "BYTECODE_CLASSIFICATION_PENDING", "record_digest": encoded, "record_size": size}
                    continue
                if not encoded:
                    require(path == SITE / name / "RECORD", "unhashed static installed input")
                    rows[relative] = {"sha256": record["record_sha256"], "kind": "OWN_RECORD_SELF"}
                    continue
                algorithm, expected = encoded.split("=", 1)
                require(algorithm == "sha256" and re.fullmatch(r"\d+", size) is not None, "unsupported installed digest/size")
                if path not in verified:
                    data = safe_file(path, V)
                    actual = base64.urlsafe_b64encode(hashlib.sha256(data).digest()).rstrip(b"=").decode("ascii")
                    require(actual == expected and len(data) == int(size), "installed RECORD mismatch: " + relative)
                    verified[path] = digest(data)
                rows[relative] = {"sha256": verified[path], "kind": "RECORD_HASHED"}
            result[name] = {"record_sha256": record["record_sha256"], "files": rows}
            if progress is not None:
                progress.emit("STATIC_PACKAGE_COMPLETE", {"distribution": name, **result[name]})
        stage, active = "NAMESPACE_CENSUS", None
        known = set(owners)
        shared = SITE / "__pycache__"
        if not absent(shared, V):
            roots.add(shared)
        stack = list(roots)
        while stack:
            path = stack.pop()
            mode = metadata(path, V).st_mode
            if stat.S_ISDIR(mode):
                stack.extend(child for child, _ in entries(path, V))
            elif path.suffix == ".pyc":
                deferred.add(path)
            else:
                require(path in known, "unrecorded installed static input")
        known_top = roots | {shared}
        require(all(path in known_top for path, _ in candidates), "unrecorded top-level installed input")
        compiled, outside = {}, {}
        stage = "BYTECODE_EXECUTION_CLASSIFICATION"
        for path in sorted(deferred):
            active = path.relative_to(V).as_posix()
            category, source, source_owners = classify_bytecode(path, owners, selected_infos, namespace_dirs, module_names)
            if category == "OUTSIDE_EXECUTED_NAMESPACE":
                require(source in verified, "outside bytecode source integrity absent")
                outside[active] = {"status": category, "source": source.relative_to(V).as_posix(),
                                   "source_owners": sorted(source_owners), "source_sha256": verified[source],
                                   "bytecode_body_read": False}
                if progress is not None:
                    progress.emit("OUTSIDE_EXECUTED_NAMESPACE", {"path": active, **outside[active]})
                continue
            proof = authenticate_pyc(path, V, verified)
            for info_name in owners.get(path, ()):
                encoded, size = declarations[path]
                if encoded:
                    algorithm, expected = encoded.split("=", 1)
                    actual = base64.urlsafe_b64encode(bytes.fromhex(proof["sha256"])).rstrip(b"=").decode("ascii")
                    require(algorithm == "sha256" and actual == expected and metadata(path, V).st_size == int(size), "selected bytecode RECORD mismatch")
            compiled[active] = proof
            if progress is not None:
                progress.emit("EXECUTED_BYTECODE_COMPLETE", {"path": active, **proof})
        namespace = {"selected_distributions": sorted(selected_infos), "outside_executed_namespace": outside,
                     "all_static_distributions": sorted(records)}
        if progress is not None:
            progress.emit("DISTRIBUTION_COMPLETE_CAPTURE_REMAINING", {"static_packages": len(result),
                          "selected_bytecode": len(compiled), "outside_bytecode": len(outside)})
        return result, compiled, namespace
    except BaseException as error:
        failure = error
        if progress is not None:
            try:
                progress.emit("ERROR", {"stage": stage, "path": active, "type": type(error).__name__, "message": str(error)})
            except BaseException as checkpoint_error:
                error.add_note("Checkpoint error: " + type(checkpoint_error).__name__)
        raise
    finally:
        if progress is not None:
            try:
                progress.close()
            except BaseException as close_error:
                if failure is not None:
                    failure.add_note("Checkpoint close error: " + type(close_error).__name__)
                else:
                    raise


'''
start = source.index("def distribution_capture(candidates):\n")
end = source.index("def optional_orjson(candidates):\n", start)
source = source[:start] + replacement.lstrip("\n") + source[end:]
old = '    result["packages"], result["compiled_caches"] = distribution_capture(candidates)\n'
new = '    result["packages"], result["compiled_caches"], result["bytecode_namespaces"] = distribution_capture(candidates, output.with_suffix(".package-progress.jsonl"))\n'
assert source.count(old) == 1
source = source.replace(old, new)
compile(source, str(P / "PROPOSED_DELEGATED_INPUTS.py"), "exec")
target = P / "PROPOSED_DELEGATED_INPUTS.py"
assert not target.exists()
target.write_bytes(source.encode("utf-8"))
print(hashlib.sha256(target.read_bytes()).hexdigest())
