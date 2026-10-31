"""Cache-only unbound V5 preparation. Does not import project/Gate or run Docker."""

from pathlib import Path
import ast
import copy
import hashlib
import json

HERE = Path(__file__).resolve().parent
OLD = HERE.parents[1] / "root-native-wrapper-v1/group-ir22-first-v1"


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def dump(node):
    return ast.dump(node, include_attributes=False)


def definition(tree, name):
    return next(n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name == name)


def assigned(function, name):
    return next(
        n
        for n in function.body
        if isinstance(n, ast.Assign)
        and any(isinstance(t, ast.Name) and t.id == name for t in n.targets)
    )


def replacement(tree, name, text):
    old = definition(tree, name)
    tree.body[tree.body.index(old)] = ast.parse(text).body[0]


class Metadata(ast.NodeTransformer):
    def visit_Constant(self, node):
        if type(node.value) is str:
            value = node.value.replace("root-group-ir22-first", "root-daemon-relay")
            value = value.replace("native-root-clock-group-ir22", "native-root-clock-daemon-relay")
            return ast.copy_location(ast.Constant(value), node)
        return node


def main():
    assert (
        sha(HERE / "CLAIM.json")
        == "2530d0ad43da0e36058623559238b92f2d0f189a417df12104ce6326e878910e"
    )
    originals = {}
    for name in (
        "runner.template.py",
        "container_driver.template.py",
        "frozen_inputs.py",
        "finalize.py",
        "requirements.json",
    ):
        assert (HERE / ("retained-" + name)).read_bytes() == (OLD / name).read_bytes()
        originals[name] = sha(OLD / name)
    outer_old = ast.parse((OLD / "runner.template.py").read_text(encoding="utf-8"))
    inner_old = ast.parse((OLD / "container_driver.template.py").read_text(encoding="utf-8"))
    outer = Metadata().visit(copy.deepcopy(outer_old))
    inner = Metadata().visit(copy.deepcopy(inner_old))
    next(
        n
        for n in inner.body
        if isinstance(n, ast.Assign)
        and any(isinstance(t, ast.Name) and t.id == "CONTROLS" for t in n.targets)
    ).value = ast.Constant(None)
    judges = ast.parse((HERE / "judges.py").read_text(encoding="utf-8"))
    # Embed the pure DATA judges: no extra mounted/unchecked runtime module.
    for tree in (outer, inner):
        tree.body.insert(
            1, ast.ImportFrom(module="__future__", names=[ast.alias(name="annotations")], level=0)
        )
        tree.body[2:2] = [
            copy.deepcopy(n)
            for n in judges.body
            if isinstance(n, (ast.Import, ast.ImportFrom))
            and not (isinstance(n, ast.ImportFrom) and n.module == "__future__")
        ]
        tree.body += [copy.deepcopy(n) for n in judges.body if isinstance(n, ast.FunctionDef)]
        imports_seen = set()
        body = []
        for node in tree.body:
            if isinstance(node, (ast.Import, ast.ImportFrom)):
                key = dump(node)
                if key in imports_seen:
                    continue
                imports_seen.add(key)
            body.append(node)
        tree.body = body
    replacement(
        inner,
        "loaded_sources",
        """def loaded_sources():
    found = {}
    for module in tuple(sys.modules.values()):
        name = getattr(module, "__file__", None)
        if type(name) is not str:
            continue
        if name.startswith("/src/"):
            raise AssertionError("SOURCE_BIND_IMPORT_REFUSED")
        if name.startswith("/work/"):
            relative = Path(name).relative_to(WORK).as_posix()
            assert relative in FILES and digest(Path(name)) == FILES[relative]
            found[relative] = digest(Path(name))
        if name == str(STAGED):
            assert not STAGED.exists() and not STAGED.is_symlink()
            found["FIXED_ROOT_COORDINATOR_REMOVED"] = True
    return found
""",
    )
    replacement(
        inner,
        "worker",
        """def worker(path, function, close_fd):
    os.setsid()
    if close_fd >= 0:
        os.close(close_fd)
    assert sys.dont_write_bytecode and os.getpid() == os.getpgrp() == os.getsid(0)
    assert sys.gettrace() is None and sys.getprofile() is None
    namespace = runpy.run_path(str(WORK / path), run_name="clock_root_relay")
    control = namespace[function]
    assert control.__code__.co_filename == str(WORK / path)
    before = descriptors()
    root = root_identity()
    assert children() == []
    failure = None
    cleanup_error = None
    complete = False
    modules = {}
    try:
        control()
    except BaseException as error:
        failure = error
    try:
        assert children() == []
        no_waitable_children()
        after = descriptors()
        assert after == before
        assert root_identity() == root
        assert sys.gettrace() is None and sys.getprofile() is None
        modules = loaded_sources()
        assert path not in modules or modules[path] == FILES[path]
        complete = True
    except BaseException as error:
        cleanup_error = error
        after = descriptors()
    print(json.dumps({
        "status":"CLOCK_PRIMITIVE_WORKER_FINAL", "function":function,
        "pid":os.getpid(), "session":os.getsid(0),
        "raw_function_returned":failure is None,
        "error_class":None if failure is None else type(failure).__name__,
        "cleanup_error_class":None if cleanup_error is None else type(cleanup_error).__name__,
        "fd_before":before, "fd_after":after, "children_after":children(),
        "root":root, "loaded_sources":modules, "cleanup_complete":complete,
        "wrapper_untraced":sys.gettrace() is None and sys.getprofile() is None,
    }), flush=True)
    if failure is not None:
        raise failure
    if cleanup_error is not None:
        raise cleanup_error
""",
    )
    run = definition(inner, "run_control")
    # Native fork/pidfd/pipe/45s timeout/5s kill/reap/FD-finally block exact.
    start = next(
        i
        for i, n in enumerate(run.body)
        if isinstance(n, ast.Assign)
        and any(isinstance(t, ast.Name) and t.id == "proof_name" for t in n.targets)
    )
    finish = next(i for i, n in enumerate(run.body) if isinstance(n, ast.Return))
    run.body[start:finish] = ast.parse("""
for row in rows:
    print(json.dumps(row), flush=True)
assert status in (0, 256) and eof and len(finals) == 1
assert finals[0]["pid"] == finals[0]["session"] == pid
assert finals[0]["function"] == function and finals[0]["cleanup_complete"]
assert finals[0]["raw_function_returned"] is (status == 0)
assert finals[0]["wrapper_untraced"] is True
assert finals[0]["cleanup_error_class"] is None
""").body
    replacement(
        inner,
        "main",
        """def main():
    global FILES
    sys.excepthook = closed_hook
    assert sys.dont_write_bytecode
    assert BINDING["format"] == "p6.clock.root-daemon-relay.bound.v1"
    assert sys.argv[1:] == [BINDING["manifest_sha256"],BINDING["head"],BINDING["archive_sha256"],str(BINDING["file_count"])]
    assert sys.version.split()[0] == "3.14.8" and os.uname().machine == "x86_64"
    assert Path.cwd() == WORK
    sys.path[:0] = [str(WORK),str(WORK/"src")]
    assert digest(MANIFEST) == BINDING["manifest_sha256"]
    FILES = json.loads(MANIFEST.read_text(encoding="utf-8"))["files"]
    assert len(FILES) == BINDING["file_count"]
    assert inventory(Path("/src")) == FILES
    assert os.statvfs("/src").f_flag & os.ST_RDONLY
    initial_work = inventory(WORK)
    assert all(initial_work[name] == pin for name,pin in FILES.items())
    root = root_identity()
    process_before = processes()
    assert children() == []
    no_waitable_children()
    fds = descriptors()
    root_mount = _private_rootfs_view(Path("/run"))
    fixed_parent_mount = _private_rootfs_view(Path("/usr/local/lib"))
    assert fixture_absence()
    failed = False
    returned = []
    checks = {}
    print(json.dumps({"status":"CLOCK_DRIVER_PRECONDITIONS", "root":root,
       "source_readonly":True,"cwd":"/work","requested_controls":1,
       "run_mount":root_mount,"fixed_parent_mount":fixed_parent_mount,
       "fixture_paths_absent":True,"phase_ready":False}),flush=True)
    try:
        assert len(CONTROLS) == 1
        for path,function in CONTROLS:
            returned.append(run_control(path,function,-1))
            assert processes() == process_before and children() == []
            no_waitable_children()
            if returned[-1]["native_wait_status"] != 0:
                raise AssertionError("AUTHORED_CONTROL_RED")
    except BaseException:
        failed = True
        raise
    finally:
        complete = False
        try:
            checks["root_staged_source_removed"] = fixture_absence()
            checks["source_identity_held"] = inventory(Path("/src")) == FILES
            checks["work_identity_held"] = inventory(WORK) == initial_work
            checks["root_identity_held"] = root_identity() == root
            checks["fd_identity_held"] = descriptors() == fds
            checks["process_identity_held"] = processes() == process_before
            checks["children_after"] = children()
            no_waitable_children()
            checks["run_mount_identity_held"] = _private_rootfs_view(Path("/run")) == root_mount
            checks["fixed_parent_mount_identity_held"] = _private_rootfs_view(Path("/usr/local/lib")) == fixed_parent_mount
            complete = all(value for key,value in checks.items() if key != "children_after") and checks["children_after"] == []
        finally:
            print(json.dumps({"status":"CLOCK_DRIVER_FINAL","original_failure_reraised":failed,
                "controls_requested":1,"returned":returned,"native_cleanup_complete":bool(complete),
                "checks":checks,"fixture_owns_staging":True,
                "full_installed_factory_or_P0":False,"phase_ready":False}),flush=True)
        if not failed and not complete:
            raise RuntimeError("CLOCK_NATIVE_CLEANUP_UNCONFIRMED")
""",
    )
    inner.body.append(
        ast.parse("""def fixture_absence():
    for path in (Path("/usr/local/lib/trader-vps"), Path("/run/brain")):
        try:
            path.lstat()
        except FileNotFoundError:
            continue
        return False
    return True
""").body[0]
    )
    # Main guard must follow appended helper definitions.
    for tree in (outer, inner):
        guards = [
            n
            for n in tree.body
            if isinstance(n, ast.If) and ast.unparse(n.test) == "__name__ == '__main__'"
        ]
        for n in guards:
            tree.body.remove(n)
            tree.body.append(n)
    omain = definition(outer, "main")
    omain.body = [
        node
        for node in omain.body
        if not (
            isinstance(node, ast.Assign)
            and any(
                isinstance(target, ast.Name) and target.id in {"observers", "groups"}
                for target in node.targets
            )
        )
    ]
    assigned(omain, "names").value = ast.parse(
        "set(requirements['native_functions'].values())", mode="eval"
    ).body
    driver = assigned(omain, "driver")

    class DriverDelta(ast.NodeTransformer):
        def visit_UnaryOp(self, node):
            if ast.unparse(node) == "not final[0]['original_failure_reraised']":
                return ast.parse(
                    "final[0]['original_failure_reraised'] is (completed.exit_code != 0)",
                    mode="eval",
                ).body
            return self.generic_visit(node)

        def visit_Subscript(self, node):
            if ast.unparse(node) == "final[0]['direct_probe_and_manual_group_only']":
                return ast.parse("final[0]['fixture_owns_staging']", mode="eval").body
            if (
                isinstance(node.slice, ast.Constant)
                and node.slice.value == "full_daemon_or_central_reaper_or_P0"
            ):
                node.slice.value = "full_installed_factory_or_P0"
            return self.generic_visit(node)

    driver.value = DriverDelta().visit(driver.value)
    assigned(omain, "proof_ok").value = ast.parse(
        "outer_authored_proof(objects,workers,final,requirements,names,completed.exit_code)",
        mode="eval",
    ).body
    insert = omain.body.index(assigned(omain, "proof_ok"))
    omain.body.insert(
        insert,
        ast.parse(
            "authored = judge_authored(objects,requirements['control_kind'],requirements['stage_hashes'])"
        ).body[0],
    )
    update = next(
        n
        for n in omain.body
        if isinstance(n, ast.Expr)
        and isinstance(n.value, ast.Call)
        and ast.unparse(n.value.func) == "receipt.update"
    )
    for keyword in update.value.keywords:
        if keyword.arg == "root_proofs":
            keyword.value = ast.parse(
                "[row for row in objects if type(row) is dict and 'event' in row]", mode="eval"
            ).body
        if keyword.arg == "full_daemon_or_central_reaper_acceptance":
            keyword.arg = "full_installed_factory_acceptance"
        if keyword.arg == "group_control_executed":
            keyword.arg = "relay_or_causal_control_executed"
    update.value.keywords += [
        ast.keyword(
            arg="causal_evidence_held",
            value=ast.parse(
                "bool(resources and driver and proof_ok and authored['causal_violation'] and completed.exit_code != 0)",
                mode="eval",
            ).body,
        )
    ]
    for n in ast.walk(update):
        if isinstance(n, ast.Constant) and n.value == "BOUNDED_NATIVE_ROOT_GROUP1_IR22_PASS_ONLY":
            n.value = "BOUNDED_CLOCK_ENGINE_OR_SAFETY_CONTROL_PASS_ONLY"
    outer.body.insert(
        -1,
        ast.parse("""def outer_authored_proof(objects,workers,final,requirements,names,exit_code):
    judged=judge_authored(objects,requirements["control_kind"],requirements["stage_hashes"])
    if not judged["held"] or len(workers)!=1 or len(final)!=1:return False
    worker=workers[0]
    if set(worker)!={"status","function","pid","session","raw_function_returned","error_class","cleanup_error_class","fd_before","fd_after","children_after","root","loaded_sources","cleanup_complete","wrapper_untraced"}:return False
    if {worker["function"]}!=names or type(worker["pid"]) is not int or worker["pid"]<=0 or worker["pid"]!=worker["session"]:return False
    if type(worker["session"]) is not int:return False
    if set(worker["root"])!={"pid","uid","gid","cap_eff","cap_bnd"}:return False
    if worker["root"]["pid"]!=worker["pid"] or type(worker["root"]["pid"]) is not int:return False
    if any(type(n) is not int for key in ("uid","gid") for n in worker["root"][key]):return False
    if worker["root"]["uid"]!=[0,0,0] or worker["root"]["gid"]!=[0,0,0]:return False
    if not (worker["root"]["cap_eff"]==worker["root"]["cap_bnd"]=="00000000a80425fb"):return False
    if worker["cleanup_complete"] is not True or worker["wrapper_untraced"] is not True or worker["children_after"]!=[] or worker["fd_before"]!=worker["fd_after"] or worker["cleanup_error_class"] is not None:return False
    failed=judged["causal_violation"]
    if worker["raw_function_returned"] is not (not failed):return False
    if worker["error_class"] != ("AssertionError" if failed else None):return False
    returned=final[0]["returned"]
    if len(returned)!=1 or {returned[0]["function"]}!=names:return False
    row=returned[0]
    if set(row)!={"function","worker_pid","native_wait_status","eof","pidfd_owned_and_closed","reaped"}:return False
    if type(row["native_wait_status"]) is not int or row["native_wait_status"]!=(256 if failed else 0):return False
    if type(row["worker_pid"]) is not int or row["worker_pid"]!=worker["pid"] or any(row[key] is not True for key in ("eof","pidfd_owned_and_closed","reaped")):return False
    if set(final[0])!={"status","original_failure_reraised","controls_requested","returned","native_cleanup_complete","checks","fixture_owns_staging","full_installed_factory_or_P0","phase_ready"}:return False
    if type(final[0]["controls_requested"]) is not int or final[0]["controls_requested"]!=1:return False
    return (exit_code!=0) if failed else exit_code==0
""").body[0],
    )
    # Resource invariant and passed conjunction are byte/AST-identical, not reimplemented.
    for name in ("resources", "passed"):
        assert dump(assigned(definition(outer_old, "main"), name)) == dump(assigned(omain, name)), (
            name
        )
    held = {}
    for label, old, new, allowed in [
        ("outer", outer_old, outer, {"main"}),
        ("inner", inner_old, inner, {"main", "loaded_sources", "worker", "run_control"}),
    ]:
        olddefs = {n.name: n for n in old.body if isinstance(n, ast.FunctionDef)}
        newdefs = {n.name: n for n in new.body if isinstance(n, ast.FunctionDef)}
        held[label] = [name for name in olddefs if name not in allowed]
        assert all(dump(olddefs[name]) == dump(newdefs[name]) for name in held[label])
    for name, tree in [("runner.template.py", outer), ("container_driver.template.py", inner)]:
        ast.fix_missing_locations(tree)
        text = ast.unparse(tree) + "\n"
        compile(text, name, "exec")
        (HERE / name).write_text(text, encoding="utf-8", newline="\n")
    common = ast.parse((OLD / "frozen_inputs.py").read_text(encoding="utf-8"))

    class NewSnapshot(ast.NodeTransformer):
        def visit_Constant(self, node):
            if node.value == "f3988d512916b49c0e88bd9d9b192388b81bb266":
                return ast.copy_location(
                    ast.Constant("18c626f10464b4ae83a642239598b9bf2eff711a"), node
                )
            if type(node.value) is int and node.value == 2030:
                return ast.copy_location(ast.Constant(2031), node)
            return node

    common = NewSnapshot().visit(common)
    validate = definition(common, "validate")

    class ShortExportLease(ast.NodeTransformer):
        def visit_Call(self, node):
            if ast.unparse(node) == "frozen.is_relative_to(CACHE.resolve())":
                return ast.parse(
                    "frozen in {Path('C:/Users/NSDAA/CRYPTO/.cache/clock-relay18c-p').resolve(), Path('C:/Users/NSDAA/CRYPTO/.cache/clock-relay18c-n').resolve()}",
                    mode="eval",
                ).body
            return self.generic_visit(node)

    ShortExportLease().visit(validate)
    ast.fix_missing_locations(common)
    (HERE / "frozen_inputs.py").write_text(
        ast.unparse(common) + "\n", encoding="utf-8", newline="\n"
    )
    requirements = json.loads((OLD / "requirements.json").read_text(encoding="utf-8"))
    requirements.update(
        format="p6.clock.root-daemon-relay.requirements.v1",
        expected_step="native-root-clock-daemon-relay",
        expected_head=None,
        expected_file_count=None,
        expected_archive_sha256=None,
    )
    selector = "tests/unit/deploy/test_brain_clock_daemon_relay.py"
    requirements["critical_paths"] += [
        selector,
        "deploy/router/brain_runtime_policy.py",
        "src/trader_safebox/attestd/helper_client.py",
    ]
    requirements["expected_critical_pins"].update(
        {
            selector: "bda59945e56725e85b42dd09e1e043b966b29aeed538bb38ac23af9e91669644",
            "src/trader_safebox/attestd/helper_client.py": "16bd6784d414e2e73e4bbced45cb9282a2581671c3632fa0c4320dc557508d43",
        }
    )
    source = Path(
        "C:/Users/NSDAA/CRYPTO/.claude/worktrees/wf_9d669769-6a3-9/deploy/router/brain_runtime_policy.py"
    )
    requirements["expected_critical_pins"]["deploy/router/brain_runtime_policy.py"] = sha(source)
    budget_tree = ast.parse(source.read_text(encoding="utf-8"))
    default = next(
        n.value
        for n in budget_tree.body
        if isinstance(n, ast.AnnAssign) and n.target.id == "_DEFAULTS"
    )
    data = {
        "format": "brain.runtime-policy.v1",
        **{k.arg: ast.literal_eval(k.value) for k in default.keywords},
    }
    budget_hash = hashlib.sha256(
        (json.dumps(data, sort_keys=True, separators=(",", ":")) + "\n").encode("ascii")
    ).hexdigest()
    requirements["stage_hashes"] = {
        "/usr/local/lib/trader-vps/" + Path(name).name: pin
        for name, pin in requirements["expected_critical_pins"].items()
        if name
        in [
            "deploy/router/" + x
            for x in (
                "brain_spawn_helper.py",
                "brain_root_policy.py",
                "brain_account_homes.py",
                "brain_clock_probe.py",
                "brain_startup_coordinator.py",
            )
        ]
    }
    requirements["stage_hashes"]["/run/brain/runtime-policy.json"] = budget_hash
    requirements["native_functions"] = {}
    requirements["cases"] = []
    requirements["control_kind"] = None
    (HERE / "requirements-unbound.json").write_text(
        json.dumps(requirements, indent=2) + "\n", encoding="utf-8"
    )
    (HERE / "AST-resource-proof.json").write_text(
        json.dumps(
            {
                "resource_and_passed_AST_exact": True,
                "helpers_AST_exact": held,
                "originals_sha256": originals,
                "no_Gate_project_import_or_native_execution": True,
                "approved_bounded_deltas": [
                    "fixture-only staging instead of prestaging",
                    "postfailure worker cleanup proof without converting RED",
                    "typed closed authored receipt judges",
                    "separate bound single positive or negative control",
                ],
            },
            indent=2,
        )
        + "\n",
        encoding="utf-8",
    )
    print(
        json.dumps(
            {
                "templates_prepared": True,
                "bound": False,
                "native_executed": False,
                "stage_hashes": requirements["stage_hashes"],
            }
        )
    )


if __name__ == "__main__":
    main()
