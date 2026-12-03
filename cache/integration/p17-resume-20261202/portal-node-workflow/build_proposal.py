"""Text-only candidate assembly. Never imports/executes proposed Gate/workflow/child code."""

import difflib
import hashlib
import json
import subprocess
from pathlib import Path

ROOT = Path('C:/Users/NSDAA/.codex/worktrees/phase17-closure/CRYPTO')
CACHE = Path('C:/Users/NSDAA/CRYPTO/.cache/integration/p17-resume-20261202/portal-node-workflow')
CANON = Path('C:/Users/NSDAA/CRYPTO/_wf/claude-85437152')
if (CACHE / 'packet.manifest.json').exists():
    raise SystemExit('sealed cache candidate: create a new owner-reviewed packet instead')
records = []


def change(text, before, after):
    if text.count(before) != 1:
        raise ValueError('candidate anchor is not unique: ' + before[:90])
    return text.replace(before, after, 1)


def formatted(text):
    result = subprocess.run(['C:/Users/NSDAA/CRYPTO/.venv/Scripts/ruff.exe', 'format', '--stdin-filename', 'scripts/node_fragment.py', '-'], input=text.encode(), capture_output=True)
    if result.returncode:
        raise ValueError(result.stderr.decode())
    return result.stdout.decode()


def emit(name, before, after, output):
    path = CACHE / output
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(after, encoding='utf-8', newline='\n')
    patch = ''.join(difflib.unified_diff(before.splitlines(True), after.splitlines(True), fromfile='a/' + name, tofile='b/' + name))
    (CACHE / (Path(output).name + '.patch')).write_text(patch, encoding='utf-8', newline='\n')
    records.append({'path': name, 'candidate': output, 'base_sha256': hashlib.sha256(before.encode()).hexdigest(), 'candidate_sha256': hashlib.sha256(after.encode()).hexdigest(), 'patch_sha256': hashlib.sha256(patch.encode()).hexdigest()})


GATE_HELPER = '''def _portal_node_module() -> Any:  # noqa: ANN401 -- One fixed Gate-owned helper.
    path = ROOT / "scripts/linux_portal_node_control.py"
    name = "_closed_portal_node_control"
    spec = importlib.util.spec_from_file_location(name, path)
    if spec is None or spec.loader is None:
        raise InfraError("closed Node helper unavailable")
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


'''
GATE_HELPER = formatted(GATE_HELPER)
head = subprocess.check_output(['git', 'rev-parse', 'HEAD'], cwd=ROOT, text=True).strip()
gate_before = subprocess.check_output(['git', 'show', head + ':scripts/linux_gate.py'], cwd=ROOT).decode()
gate = change(gate_before, 'def _dispatch(args: argparse.Namespace) -> int:', GATE_HELPER + 'def _dispatch(args: argparse.Namespace) -> int:')
gate = change(gate, '    run = commands.add_parser("run", help="one command with network, no secrets")', '    node = commands.add_parser("portal-node-contracts", help="offline x86 Node component")\n    node.add_argument("--label", required=True)\n    run = commands.add_parser("run", help="one command with network, no secrets")')
gate = change(gate, 'def _dispatch(args: argparse.Namespace) -> int:', 'def _dispatch(args: argparse.Namespace) -> int:  # noqa: PLR0911 -- Finite closed dispatch.')
gate = change(gate, '    job = _router_job_of(args)\n', '''    if args.command == "portal-node-contracts":
        module = _portal_node_module()
        try:
            return int(module.outer(sys.modules[__name__], label))
        except (module.NodeInfraError, OSError, ValueError, subprocess.TimeoutExpired) as error:
            raise InfraError("closed Node setup/report unavailable") from error
    job = _router_job_of(args)
''')
emit('scripts/linux_gate.py', gate_before, gate, 'source/scripts/linux_gate.py')

RECEIPT_HELPERS = '''NODE_CASE = "portal-v2-contracts"
NODE_QUALIFICATION = "PORTAL_V2_NODE_CONTRACTS_ONLY"
NODE_COMMAND = "portal-node-contracts"
NODE_PROFILE = "deps/profiles/portal-v2-node-amd64.json"
NODE_DOCKERFILE = "scripts/linux-portal-node-runner.Dockerfile"
NODE_CONTROL = "scripts/linux_portal_node_control.py"


def node_case_args(label: str, case: str) -> list[str]:
    if case != NODE_CASE:
        raise ReceiptRefusedError("NODE_CASE: unknown closed development case")
    return [NODE_COMMAND, "--label", label]


def _node_control(wt: Path) -> Any:  # noqa: ANN401 -- Original protected fixed helper only.
    name = "_receipt_closed_portal_node"
    spec = importlib.util.spec_from_file_location(name, wt / NODE_CONTROL)
    if spec is None or spec.loader is None:
        raise ReceiptRefusedError("NODE_CASE: fixed helper unavailable")
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


def node_case_source(wt: Path) -> dict[str, Any]:
    names = (NODE_PROFILE, NODE_DOCKERFILE, NODE_CONTROL)
    tracked = git(wt, "ls-files", "-s", "--", *names).stdout.splitlines()
    if len(tracked) != len(names) or any(not row.startswith("100") for row in tracked):
        raise ReceiptRefusedError("NODE_CASE: tracked regular profile/Dockerfile/helper required")
    for name in names:
        path = wt / name
        if path.is_symlink() or path.is_junction() or not path.resolve().is_relative_to(wt):
            raise ReceiptRefusedError("NODE_CASE: linked input refused")
    helper = _node_control(wt)
    body, profile, _dockerfile = helper.profile_at(wt)
    inputs = {name: hashlib.sha256((wt / name).read_bytes()).hexdigest() for name in names}
    if profile["control"] != {"path": NODE_CONTROL, "sha256": inputs[NODE_CONTROL]}:
        raise ReceiptRefusedError("NODE_CASE: helper source association differs")
    source_names = tuple(profile["source_inputs_sha256"])
    tracked = git(wt, "ls-files", "-s", "--", *source_names).stdout.splitlines()
    if len(tracked) != len(source_names) or any(not row.startswith("100") for row in tracked):
        raise ReceiptRefusedError("NODE_CASE: complete tracked frozen input closure required")
    return {"source_inputs_sha256": {**profile["source_inputs_sha256"], **inputs},
            "portal_node_expected": {"parent_id": profile["parent"]["id"],
                                     "profile_sha256": hashlib.sha256(body).hexdigest(),
                                     "kind": "DEVELOPMENT_NODE_ONLY"}}


def node_case_terminal(wt: Path, label: str, run: dict[str, Any]) -> dict[str, Any]:
    unknown = {"verdict": "UNKNOWN", "proven": False, "qualification": "UNQUALIFIED"}
    try:
        if (run["state"] != "TERMINAL" or run["identity"] != "PROVEN_CLEAN_AND_UNCHANGED"
                or type(run["child_pid"]) is not int or run["child_pid"] <= 0
                or not unchanged(run["before"], run["after"]) or len(run["result_lines"]) != 1):
            return unknown
        path = _browser_summary(wt, label)  # Same bounded regular-file/namespace observer.
        if path is None:
            return unknown
        raw = path.read_bytes()
        summary = json.loads(raw)
        helper = _node_control(wt)
        _body, profile, _dockerfile = helper.profile_at(wt)
        image = summary["portal_node"]
        held = {key: value for key, value in image.items() if key not in {"tag", "id"}}
        verdict = {0: "GREEN", 1: "RED", 3: "INFRA"}.get(run["exit"])
        if (not helper.terminal(summary, profile) or summary["label"] != label
                or summary["head"] != run["before"]["head"] or summary["verdict"] != verdict
                or held != run["scope"]["portal_node_expected"]
                or re.fullmatch(r"trader-linux-portal-node-test:[a-f0-9]{12}", image["tag"]) is None
                or re.fullmatch(r"sha256:[a-f0-9]{64}", image["id"]) is None
                or image["id"] == held["parent_id"]
                or run["result_lines"][0] != (f"{'GREEN' if verdict == 'GREEN' else 'RED'} {label}: "
                    f"portal-node-contracts {verdict}")):
            return unknown
    except (OSError, KeyError, TypeError, ValueError, AttributeError, RuntimeError):
        return unknown
    return {"verdict": verdict, "proven": True,
            "qualification": NODE_QUALIFICATION if verdict == "GREEN" else "UNQUALIFIED",
            "summary_member": f"linux-gate/{path.parent.name}/summary.json",
            "summary_sha256": hashlib.sha256(raw).hexdigest(), "portal_node": image}


'''
RECEIPT_HELPERS = formatted(RECEIPT_HELPERS)
receipt_before = (CANON / 'run_with_receipt.py').read_text()
receipt = change(receipt_before, 'def browser_case_args(label: str, case: str) -> list[str]:', RECEIPT_HELPERS + 'def browser_case_args(label: str, case: str) -> list[str]:')
if 'import importlib.util' not in receipt:
    receipt = change(receipt, 'import hashlib\n', 'import hashlib\nimport importlib.util\n')
receipt = change(receipt, '    browser_case: str | None = None,\n', '    browser_case: str | None = None,\n    node_case: str | None = None,\n')
receipt = change(receipt, '    browser_source = None\n', '''    node_source = None
    if node_case is not None:
        if (args != node_case_args(label, node_case) or diagnostic or native_case is not None
                or browser_case is not None or native_batch is not None or batch_part is not None
                or final_delta is not None or expected is None or pre is None or delta is None
                or re.fullmatch(r"[0-9a-f]{40}", delta) is None
                or pre.args != [sys.executable, "-I", str(PREGATE), str(wt), "--base", delta]):
            raise ReceiptRefusedError("NODE_CASE: isolated x86 B/full frozen pre-gate required")
        if present(wt / ".cache/linux-gate" / label):
            raise ReceiptRefusedError("LABEL_USED: preserve original Node logs")
        node_source = node_case_source(wt)
    elif args and args[0] == NODE_COMMAND:
        raise ReceiptRefusedError("NODE_CASE: explicit closed qualifier case required")
    browser_source = None
''')
receipt = change(receipt, '    if args and args[0] in ("pytest", "router-pytest") and not diagnostic:\n', '    if (\n        args and (args[0] in ("pytest", "router-pytest") or node_source is not None)\n        and not diagnostic\n    ):\n')
receipt = change(receipt, '        leg = "B" if native_case is not None else command_leg(args)', '        leg = "B" if native_case is not None or node_source is not None else command_leg(args)')
receipt = change(receipt, '        elif final_delta is not None:\n', '''        elif node_source is not None:
            scope = {"base": against, "leg": "B", "target": "x86", "node_case": node_case,
                     "qualification": NODE_QUALIFICATION, "pytest_leg_accepted": False,
                     "phase_accepted": False, **node_source}
        elif final_delta is not None:
''')
receipt = change(receipt, '        if native_case is None and browser_source is None:', '        if native_case is None and browser_source is None and node_source is None:')
receipt = change(receipt, '    for path in (local, receipt_path):\n        write_json(path, record)\n    mark.unlink()', '''    if node_source is not None:
        record["node_case_result"] = node_case_terminal(wt, label, record)
    for path in (local, receipt_path):
        write_json(path, record)
    if node_source is not None and not record["node_case_result"]["proven"]:
        # Retain the original actual marker/lock on unproved container/session retirement.
        return 3, record
    mark.unlink()''')
receipt = change(receipt, '    if browser_source is not None:\n        return (code if record["browser_case_result"]["proven"] else 3), record', '    if node_source is not None:\n        return (code if record["node_case_result"]["proven"] else 3), record\n    if browser_source is not None:\n        return (code if record["browser_case_result"]["proven"] else 3), record')
receipt = change(receipt, '# noqa: C901, PLR0912, PLR0915 -- One guarded child/receipt/lock lifetime.', '# noqa: C901, PLR0912, PLR0913, PLR0915 -- One guarded child/receipt/lock lifetime.')
emit('_wf/claude-85437152/run_with_receipt.py', receipt_before, receipt, 'workflow/run_with_receipt.py')

qualify_before = (CANON / 'qualify.py').read_text()
q = change(qualify_before, '    values = list(sys.argv[1:] if argv is None else argv)', '''    parser.add_argument("--node-case", choices=(receipt.NODE_CASE,), default=argparse.SUPPRESS,
                        help="closed offline x86 development Node component only")
    values = list(sys.argv[1:] if argv is None else argv)''')
q = change(q, '    if args.browser_case is not None and (', '''    if getattr(args, "node_case", None) is not None and (
        args.leg != "B" or args.target != "x86" or split != len(values)
        or args.diagnostic or args.show_passing_output or args.router_reason or args.browser_case
        or args.native_case or args.native_batch or args.join_native_batch or args.focused_proof
        or args.final_delta or args.join_final_delta
        or args.recover_native or args.admit_native_recovery
    ):
        parser.error("Node case requires isolated x86 B, full pre-gate and no manual selectors")
    if args.browser_case is not None and (''')
q = change(q, '    browser_summary: tuple[str, str] | None = None,', '    browser_summary: tuple[str, str] | None = None,\n    node_summary: tuple[str, str] | None = None,')
q = change(q, '    with zipfile.ZipFile(destination, "x", compression=zipfile.ZIP_DEFLATED) as saved:', '''    if node_summary is not None and before.get(node_summary[0]) != node_summary[1]:
        raise RuntimeError("Node summary changed after terminal validation")
    with zipfile.ZipFile(destination, "x", compression=zipfile.ZIP_DEFLATED) as saved:''')
q = change(q, '    if args.browser_case is not None:\n        require_unused_browser_label(output, args.label)', '    if args.browser_case is not None or getattr(args, "node_case", None) is not None:\n        require_unused_browser_label(output, args.label)')
q = change(q, '    receipt.write_json(output / "source.json", data)\n    created, can_remove, code = False, False, 3', '''    if getattr(args, "node_case", None) is not None:
        data.update(node_case=getattr(args, "node_case", None), qualification="UNQUALIFIED",
                    pytest_leg_accepted=False, phase_accepted=False)
    receipt.write_json(output / "source.json", data)
    created, can_remove, code = False, False, 3''')
q = change(q, '                elif args.browser_case is not None:\n                    code, can_remove = browser_case', '                elif getattr(args, "node_case", None) is not None:\n                    code, can_remove = node_case(frozen, args, before, pre, base, output, data)\n                elif args.browser_case is not None:\n                    code, can_remove = browser_case')
q = change(q, '    browser_proof = data.get("browser_child_result", {})', '    browser_proof = data.get("browser_child_result", {})\n    node_proof = data.get("node_child_result", {})')
q = change(q, '            **({"browser_summary": browser_summary} if browser_summary is not None else {}),', '''            **({"browser_summary": browser_summary} if browser_summary is not None else {}),
            **({"node_summary": (node_proof["summary_member"], node_proof["summary_sha256"])}
               if node_proof.get("proven") else {}),''')
q = change(q, '        elif args.browser_case is not None:\n            data["status"] = "BROWSER_CASE_PRESERVATION_UNPROVEN"', '        elif getattr(args, "node_case", None) is not None:\n            data["status"] = "NODE_CASE_PRESERVATION_UNPROVEN"\n        elif args.browser_case is not None:\n            data["status"] = "BROWSER_CASE_PRESERVATION_UNPROVEN"')
q = change(q, '    if browser_proof:\n', '''    if node_proof:
        if data["status"] == "NODE_CASE_PRESERVING" and data.get("worktree_removed") is True:
            data.update(
                status={
                    "GREEN": "GREEN", "RED": "RED", "INFRA": "UNQUALIFIED",
                }[node_proof["verdict"]],
                qualification=node_proof["qualification"], node_case_result=node_proof,
            )
        else:
            data["node_case_result"] = {
                "verdict": "UNKNOWN", "proven": False, "qualification": "UNQUALIFIED",
            }
            code = 3
    if browser_proof:
''')
NODE_QUALIFY = '''def node_case(frozen: Path, args: argparse.Namespace, before: dict[str, Any],
              pre: subprocess.CompletedProcess[str], base: str, output: Path,
              data: dict[str, Any]) -> tuple[int, bool]:
    """Reuse the original frozen/pre-gate/receipt/lock/archive owner, no second runner."""
    data.update(status="NODE_CASE_RUNNING", leg_launched="POSSIBLE_UNTIL_RECEIPT")
    receipt.write_json(output / "source.json", data)
    code, run = receipt.run_receipted(
        frozen, args.label, receipt.node_case_args(args.label, getattr(args, "node_case", None)),
        delta=base, pre=pre, expected=before, node_case=getattr(args, "node_case", None),
    )
    proof = run["node_case_result"]
    data.update(status="NODE_CASE_PRESERVING" if proof["proven"] else "NODE_CASE_TERMINALITY_OR_IDENTITY_UNPROVEN",
                node_child_result=proof,
                receipt=str(CANON / ".cache/integration/receipts" / f"{args.label}.json"),
                gate_exit=run["exit"], leg_launched=run["child_pid"] is not None)
    return code, proof["proven"] is True


'''
NODE_QUALIFY = formatted(NODE_QUALIFY)
q = change(q, 'def focused_leg(', NODE_QUALIFY + 'def focused_leg(')
q = change(q, 'def options(argv: list[str] | None = None) -> argparse.Namespace:', 'def options(argv: list[str] | None = None) -> argparse.Namespace:  # noqa: C901, PLR0912, PLR0915 -- Original closed-mode parser.')
emit('_wf/claude-85437152/qualify.py', qualify_before, q, 'workflow/qualify.py')
(CACHE / 'base-records.json').write_text(json.dumps({'status':'CACHE_ONLY_CANDIDATE_UNRUN','source_head':head,'canonical_files_read_only':True,'patches':records},indent=2)+'\n',encoding='utf-8',newline='\n')
print(json.dumps({'assembled':len(records),'source_head':head,'canonical_written':False}))
