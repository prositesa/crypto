from pathlib import Path
import hashlib

D = Path(__file__).parent
base = D.parent / 'DELEGATED_INPUTS.py'
raw = base.read_bytes()
assert hashlib.sha256(raw).hexdigest() == 'db9c85b3ef8fb0729a5ba19119afabe0e89552caec200a12709b3eb7cae766f6'
text = raw.decode('utf-8')

normalize = '''def require_source_filename(value, source, root):
    """Qualify spelling lexically; never resolve or open a code object's filename."""
    require(isinstance(value, str), "nontext code filename")
    named = Path(value.removeprefix("\\\\\\\\?\\\\"))
    boundary = Path(str(root).removeprefix("\\\\\\\\?\\\\"))
    require(named.is_absolute(), "relative code filename")
    try:
        relative = named.relative_to(boundary)
    except ValueError as error:
        raise RuntimeError("code filename outside authenticated root") from error
    parts = []
    for part in relative.parts:
        require(part.casefold() != "bootstrap.toml", "protected code filename")
        if part == "..":
            require(parts, "code filename escapes authenticated root")
            parts.pop()
        elif part != ".":
            parts.append(component(part))
    normalized = boundary.joinpath(*parts)
    expected = str(source).removeprefix("\\\\\\\\?\\\\")
    require(os.path.normcase(str(normalized)) == os.path.normcase(expected),
            "pyc source filename escapes authenticated source")


'''
text = text.replace('def authenticate_pyc(path, root, verified_sources):', normalize + 'def authenticate_pyc(path, root, verified_sources):')
text = text.replace('    expected_filename = os.path.normcase(str(source).removeprefix("\\\\\\\\?\\\\"))\n', '')
text = text.replace('        require(Path(item.co_filename).is_absolute()\n                and os.path.normcase(item.co_filename.removeprefix("\\\\\\\\?\\\\")) == expected_filename,\n                "pyc source filename escapes authenticated source")', '        require_source_filename(item.co_filename, source, root)')
assert 'expected_filename' not in text
text = text.replace('    selected = bool(source_owners & selected_infos) or any(path.is_relative_to(root) for root in namespace_dirs)', '''    # Only SITE is a Python search root here. The recorded Scripts utilities are
    # outside actual -m mypy's F/base/SITE/pth roots; ownership is not execution.
    selected = (source.is_relative_to(SITE) and bool(source_owners & selected_infos)) or any(path.is_relative_to(root) for root in namespace_dirs)
    if not source.is_relative_to(SITE):
        require(source.is_relative_to(V / "Scripts"), "unqualified non-SITE bytecode")
        require(not any(source.is_relative_to(root) for root in namespace_dirs), "Scripts unexpectedly enters import roots")''')

resume_helpers = '''def load_resume(contract_path, expected_sha, work):
    """The reviewed immutable-input lease, not metadata equality, admits reuse."""
    raw = safe_file(contract_path, P)
    require(digest(raw) == expected_sha, "resume contract identity")
    contract = json.loads(raw)
    expected = {
        "schema": "DELEGATED_INPUTS_RESUME_V1",
        "status": "REVIEWED_IMMUTABLE_INPUT_REUSE",
        "source_head": "ba89f2ecc668a007fc9ac7c1502e3b19c045b7e3",
        "source_tree": "1b1bd8c7d6273422a23c63e1a1e6bb80610c7823",
        "source_count": 2487,
        "prior_helper_sha256": "db9c85b3ef8fb0729a5ba19119afabe0e89552caec200a12709b3eb7cae766f6",
        "journal_sha256": "5ed155fd89c0c23bbb037d9fc2808bfd9fe9fa7333b9fb9f0bda85adb415a149",
        "journal_frames": 4075,
        "static_packages": 61,
        "executed_bytecode": 1160,
        "outside_bytecode": 2852,
        "venv_and_rsrc_unchanged_since_prior_capture": True,
        "no_intervening_package_install_or_mutation": True,
        "no_intervening_delegate_or_project_execution": True,
        "actual_mypy_argv": [str(V / "Scripts/python.exe"), "-m", "mypy", "--strict", *CHANGED3],
        "actual_mypy_cwd": str(work),
        "scripts_not_on_python_import_path": True,
    }
    require(all(contract.get(key) == value for key, value in expected.items()), "resume contract scope/lease")
    require(isinstance(contract.get("lease_evidence_sha256"), str)
            and re.fullmatch(r"[0-9a-f]{64}", contract["lease_evidence_sha256"]), "missing reviewed lease evidence")
    require(contract.get("helper_sha256") == digest(Path(__file__).read_bytes()), "resume helper identity")
    require(git(work, "rev-parse", "HEAD").decode().strip() == contract["source_head"]
            and git(work, "rev-parse", "HEAD^{tree}").decode().strip() == contract["source_tree"], "resume frozen source identity")
    journal = P / "source-cut-v1/INPUT_BEFORE2.package-progress.jsonl"
    raw = safe_file(journal, P)
    require(digest(raw) == contract["journal_sha256"] and raw.endswith(b"\\n"), "resume journal identity/completeness")
    frames = [json.loads(line) for line in raw.splitlines()]
    require(len(frames) == contract["journal_frames"]
            and [frame["sequence"] for frame in frames] == list(range(1, len(frames) + 1)), "resume journal sequence")
    require(frames[0]["kind"] == "BEGIN" and frames[0]["data"]["helper_sha256"] == contract["prior_helper_sha256"], "resume journal origin")
    require(frames[-1] == {"sequence": 4075, "kind": "ERROR", "data": {
        "stage": "BYTECODE_EXECUTION_CLASSIFICATION", "path": "Scripts/__pycache__/pywin32_postinstall.cpython-314.pyc",
        "type": "RuntimeError", "message": "pyc source filename escapes authenticated source"}}, "unexpected prior failure")
    packages, compiled, outside = {}, {}, {}
    for frame in frames[1:-1]:
        kind, item = frame["kind"], frame["data"]
        require(kind in ("STATIC_PACKAGE_COMPLETE", "EXECUTED_BYTECODE_COMPLETE", "OUTSIDE_EXECUTED_NAMESPACE"), "unknown resume frame")
        target, key = ((packages, "distribution") if kind == "STATIC_PACKAGE_COMPLETE" else
                       (compiled, "path") if kind == "EXECUTED_BYTECODE_COMPLETE" else (outside, "path"))
        require(item[key] not in target, "duplicate resume fact")
        target[item[key]] = {name: value for name, value in item.items() if name != key}
    require((len(packages), len(compiled), len(outside)) == (61, 1160, 2852)
            and not (set(compiled) & set(outside)), "resume fact counts")
    return {"contract_sha256": expected_sha, "contract": contract, "manifest": frames[0]["data"]["record_manifest"],
            "packages": packages, "compiled": compiled, "outside": outside}


def reuse_static(name, record, resume, verified):
    saved = resume["packages"].get(name)
    require(saved is not None and saved["record_sha256"] == record["record_sha256"], "resume static RECORD identity")
    expected_names = {path.relative_to(V).as_posix() for path, _, _ in record["rows"]}
    require(set(saved["files"]) == expected_names, "resume static path set")
    for path, encoded, size in record["rows"]:
        fact = saved["files"][path.relative_to(V).as_posix()]
        if path.suffix == ".pyc":
            require(fact == {"kind": "BYTECODE_CLASSIFICATION_PENDING", "record_digest": encoded, "record_size": size}, "resume pending bytecode declaration")
        elif not encoded:
            require(path == SITE / name / "RECORD" and fact == {"sha256": record["record_sha256"], "kind": "OWN_RECORD_SELF"}, "resume RECORD self")
        else:
            algorithm, expected = encoded.split("=", 1)
            require(algorithm == "sha256" and re.fullmatch(r"[0-9a-f]{64}", fact.get("sha256", ""))
                    and fact.get("kind") == "RECORD_HASHED" and size.isdigit(), "resume static digest form")
            actual = base64.urlsafe_b64encode(bytes.fromhex(fact["sha256"])).rstrip(b"=").decode("ascii")
            require(actual == expected and metadata(path, V).st_size == int(size), "resume static declaration/current size")
            require(path not in verified or verified[path] == fact["sha256"], "resume conflicting static digest")
            verified[path] = fact["sha256"]
    return saved


def input_metadata_stamp(owners):
    # A current before/after mutation fence supplements the explicit prior lease.
    return {path.relative_to(V).as_posix(): (info.st_dev, info.st_ino, info.st_size, info.st_mtime_ns)
            for path in sorted(owners) for info in (metadata(path, V),)}


'''
text = text.replace('def distribution_capture(candidates, checkpoint_path=None):', resume_helpers + 'def distribution_capture(candidates, checkpoint_path=None, resume=None):')
text = text.replace('        if checkpoint_path is not None:\n            progress = PackageProgress(checkpoint_path, manifest)', '''        if resume is not None:
            require(manifest == resume["manifest"] and set(records) == set(resume["packages"]), "resume current RECORD context changed")
        before_metadata = input_metadata_stamp(owners)
        if checkpoint_path is not None:
            progress = PackageProgress(checkpoint_path, manifest)
            if resume is not None:
                progress.emit("RESUME_SOURCE", {"contract_sha256": resume["contract_sha256"],
                              "prior_journal_sha256": resume["contract"]["journal_sha256"],
                              "prior_frames": resume["contract"]["journal_frames"]})''')
text = text.replace('            rows = {}\n            for path, encoded, size in record["rows"]:', '''            if resume is not None:
                result[name] = reuse_static(name, record, resume, verified)
                if progress is not None:
                    progress.emit("STATIC_PACKAGE_REUSED", {"distribution": name, **result[name]})
                continue
            rows = {}
            for path, encoded, size in record["rows"]:''')
text = text.replace('        stage = "BYTECODE_EXECUTION_CLASSIFICATION"\n        for path in sorted(deferred):', '''        stage = "BYTECODE_EXECUTION_CLASSIFICATION"
        if resume is not None:
            require(set(resume["compiled"]) | set(resume["outside"]) <= {path.relative_to(V).as_posix() for path in deferred}, "resume bytecode missing from current census")
        for path in sorted(deferred):''')
text = text.replace('            proof = authenticate_pyc(path, V, verified)', '''            if resume is not None and active in resume["compiled"]:
                proof = resume["compiled"][active]
                require(proof.get("source_sha256") == verified.get(source)
                        and re.fullmatch(r"[0-9a-f]{64}", proof.get("sha256", ""))
                        and proof.get("mode") in ("hash", "timestamp") and proof.get("optimize") in (0, 1, 2), "resume bytecode proof/source identity")
                reused = True
            else:
                require(resume is None or active not in resume["outside"], "previously outside bytecode now enters execution namespace")
                proof = authenticate_pyc(path, V, verified)
                reused = False''')
text = text.replace('progress.emit("EXECUTED_BYTECODE_COMPLETE", {"path": active, **proof})', 'progress.emit("EXECUTED_BYTECODE_REUSED" if reused else "EXECUTED_BYTECODE_COMPLETE", {"path": active, **proof})')
text = text.replace('        namespace = {"selected_distributions": sorted(selected_infos),', '''        require(input_metadata_stamp(owners) == before_metadata, "installed metadata drift during resume/capture")
        namespace = {"selected_distributions": sorted(selected_infos),''')
text = text.replace('def capture(work, output):', 'def capture(work, output, resume=None):')
text = text.replace('distribution_capture(candidates, output.with_suffix(".package-progress.jsonl"))', 'distribution_capture(candidates, output.with_suffix(".package-progress.jsonl"), resume=resume)')
text = text.replace('    parser.add_argument("--output", type=Path)', '    parser.add_argument("--output", type=Path)\n    parser.add_argument("--resume-contract", type=Path)\n    parser.add_argument("--resume-contract-sha256")')
text = text.replace('    if not args.execute or args.worktree is None or args.output is None:', '    if not args.execute or args.worktree is None or args.output is None or args.resume_contract is None or args.resume_contract_sha256 is None:')
text = text.replace('    capture(args.worktree, args.output)', '    resume = load_resume(args.resume_contract, args.resume_contract_sha256, args.worktree)\n    capture(args.worktree, args.output, resume=resume)')
text = text.replace('    result["configuration"] = qualify_config(work)', '''    if resume is not None:
        result["reuse"] = {"contract_sha256": resume["contract_sha256"],
                           "prior_journal_sha256": resume["contract"]["journal_sha256"],
                           "static_packages": len(resume["packages"]),
                           "prior_compiled_facts": len(resume["compiled"]),
                           "current_compiled_facts": len(result["compiled_caches"])}
    result["configuration"] = qualify_config(work)''')
(D/'PROPOSED_DELEGATED_INPUTS.py').write_bytes(text.encode('utf-8'))
print(hashlib.sha256(text.encode('utf-8')).hexdigest())
