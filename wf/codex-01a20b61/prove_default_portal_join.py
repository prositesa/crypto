"""Exact finite Source16+returned cleanup-test join; static only, no product import."""
import argparse
import ast
import copy
import hashlib
import json
import re
import subprocess
import tomllib
import zipfile
from pathlib import Path

C = Path("C:/Users/NSDAA/CRYPTO")
W = C / ".claude/worktrees/p6-default-portal-ca-01a20b61"
O = C / ".cache/integration/p6-default-portal-ca-01a20b61/final-repair-v1"
HEAD = "448f20fa5e757fdff798219c79291532ba7efe25"
RETURNED = "5297da69b3cd0ef480ecb0e43ff61cdb69dc1477"
FIRST = json.loads((C / ".cache/integration/p6-default-portal-ca-01a20b61/issuer-source-v1/source-guard.json").read_bytes())["files"]
FIRST["tests/unit/dash/test_server_inherited_tls.py"] = "91c8f3f097f59f7ae5482aff2bd6400bf9cbf920fa1be0bd37fbb8d101360bb4"
TAIL = (
    "deploy/router/supervisor.py", "deploy/router/supervisor_image.py", "deploy/router/portal_tls.py",
    "deploy/router/Dockerfile", "scripts/deploy/build_image_context.py",
    "tests/unit/deploy/test_portal_tls.py", "tests/unit/deploy/test_image_context.py",
    "tests/unit/deploy/test_brain_clock_daemon_relay.py",
)
CLEANUP_TEST = "tests/unit/deploy/test_supervisor_fork_cleanup.py"
KERNEL_METHODS = {"__init__", "start", "_start_tick", "_reap_known_children", "_reap", "_reap_remaining_children", "tick", "_abort", "_dispatch_event", "serve", "_close_finished_resources", "close"}


def git(*args):
    return subprocess.run(["git", "-C", str(W), *args], check=True, capture_output=True).stdout


def normalized_kernel(raw):
    tree = ast.parse(raw)
    for node in tree.body:
        if isinstance(node, ast.If) and isinstance(node.test, ast.Name) and node.test.id == "TYPE_CHECKING":
            node.body = [row for row in node.body if not isinstance(row, ast.ImportFrom) or row.module != "deploy.router.portal_tls"]
        if isinstance(node, ast.ClassDef) and node.name == "Supervisor":
            node.body = [row for row in node.body if not isinstance(row, ast.FunctionDef) or row.name not in {"bind_portal_tls", "_start_portal"}]
            for row in node.body:
                if isinstance(row, ast.FunctionDef) and row.name in KERNEL_METHODS:
                    row.body = []
    return ast.dump(tree, include_attributes=False)


def normalized_image(raw):
    tree = ast.parse(raw)
    tree.body = [node for node in tree.body if not isinstance(node, ast.ClassDef) or node.name != "PortalTlsModule"]
    for node in tree.body:
        if isinstance(node, ast.Import):
            node.names = [name for name in node.names if name.name != "tempfile"]
        if isinstance(node, ast.If) and isinstance(node.test, ast.Name) and node.test.id == "TYPE_CHECKING":
            node.body = [row for row in node.body if not isinstance(row, ast.ImportFrom) or not any(name.name == "portal_tls" for name in row.names)]
        if isinstance(node, ast.FunctionDef) and node.name in {"ensure_tls", "run_services"}:
            node.body = []
        if isinstance(node, ast.AnnAssign) and isinstance(node.target, ast.Name) and node.target.id == "KERNEL_SHA":
            node.value = ast.Constant(value="CURRENT_NATIVE_KERNEL")
    tree.body = [node for node in tree.body if not isinstance(node, ast.Import) or node.names]
    return ast.dump(tree, include_attributes=False)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--repo", type=Path, required=True)
    parser.add_argument("--head", required=True)
    args = parser.parse_args()
    if args.repo.resolve() != W.resolve() or args.head != HEAD or git("rev-parse", "HEAD").decode().strip() != HEAD:
        raise RuntimeError("exact joined source head required")
    changed = set(git("diff", "HEAD", "--name-only", "-z").decode().split("\0")) - {""}
    if changed != set(TAIL) | {"docs/HANDOFF.md", "docs/spec/lessons.md"} or git("ls-files", "--others", "--exclude-standard", "-z"):
        raise RuntimeError("exact leased tail8 plus HF/lesson only")
    for path, digest in FIRST.items():
        if hashlib.sha256((W / path).read_bytes()).hexdigest() != digest:
            raise RuntimeError("reviewed firstslice/helper source held: " + path)
    kernel = (W / TAIL[0]).read_bytes()
    old_kernel = git("show", RETURNED + ":" + TAIL[0])
    if normalized_kernel(kernel) != normalized_kernel(old_kernel):
        raise RuntimeError("all non-hook native Kernel AST must remain exact returned5297")
    old_tree, new_tree = ast.parse(old_kernel), ast.parse(kernel)
    held = ("Child", "_fork_exec", "_spawn_secondary", "_close_spawn_owned", "_HelperGroup", "_rollback_spawn", "_private_read", "_child_exec")
    for name in held:
        left = next(node for node in old_tree.body if isinstance(node, (ast.ClassDef, ast.FunctionDef)) and node.name == name)
        right = next(node for node in new_tree.body if isinstance(node, (ast.ClassDef, ast.FunctionDef)) and node.name == name)
        if ast.get_source_segment(old_kernel.decode(), left) != ast.get_source_segment(kernel.decode(), right):
            raise RuntimeError("actual native cleanup/UID/FD producer segment must stay byte-exact: " + name)
    if (W / CLEANUP_TEST).read_bytes() != git("show", RETURNED + ":" + CLEANUP_TEST):
        raise RuntimeError("reuse exact reviewed cleanup4/test5a250")
    image = (W / TAIL[1]).read_bytes()
    if normalized_image(image) != normalized_image(git("show", HEAD + ":" + TAIL[1])):
        raise RuntimeError("all other IMAGE AST/private/source guards must remain held")
    digest = hashlib.sha256(kernel).hexdigest()
    if re.search(rb'^KERNEL_SHA: Final = "([0-9a-f]{64})"$', image, re.M).group(1).decode() != digest:
        raise RuntimeError("actual IMAGE Kernel pin must match")
    relay = (W / TAIL[-1]).read_bytes()
    old_relay = git("show", HEAD + ":" + TAIL[-1])
    if relay.replace(digest.encode(), b"da03a2552c1423131cc5c983b9c3965e68202e2d11a859edadaac2be51b1970d", 1) != old_relay:
        raise RuntimeError("only the ONE released relay pin row may change")
    if b'mode = 0o555 if name == "brain_account_homes.py" else 0o644' not in image:
        raise RuntimeError("actual Mode0555 fix held")
    docker = (W / TAIL[3]).read_bytes()
    if docker.replace(b"portal_tls.py ", b"", 1) != git("show", HEAD + ":" + TAIL[3]):
        raise RuntimeError("Docker delta is exact one Root module COPY token")
    builder = ast.parse((W / TAIL[4]).read_bytes())
    old_builder = ast.parse(git("show", HEAD + ":" + TAIL[4]))
    names = next(node for node in builder.body if isinstance(node, ast.ImportFrom) and node.module == "scripts.deploy.build_sbox_bootstrap")
    if [name.name for name in names.names] != ["WHEEL_NAME", "BootstrapBuildError", "distribution", "release_distribution"]:
        raise RuntimeError("literal current builder4 ABI held")
    for tree in (builder, old_builder):
        node = next(node for node in tree.body if isinstance(node, ast.AnnAssign) and isinstance(node.target, ast.Name) and node.target.id == "ROUTER_FILES")
        node.value = ast.Constant(value="CONTEXTUAL_ROOT_MODULE_COPY")
    if ast.dump(builder, include_attributes=False) != ast.dump(old_builder, include_attributes=False):
        raise RuntimeError("all other image builder AST held")
    manifest = tomllib.loads((W / "src/trader_safebox/data/MANIFEST.toml").read_text(encoding="utf-8"))
    if len(manifest["file"]) != 342:
        raise RuntimeError("actual342 manifest rows required")
    for row in manifest["file"]:
        path = (W / row["path"]).resolve()
        if not path.is_relative_to(W.resolve()) or (path.name.startswith("bootstrap") and path.suffix == ".toml"):
            raise RuntimeError("protected/outside manifest input refused")
        if hashlib.sha256(path.read_bytes()).hexdigest() != row["sha256"]:
            raise RuntimeError("actual frozen manifest row differs: " + row["path"])
    causal = C / ".cache/integration/run-logs/p6-default-portal-ca-01a20b61/DIAG-P6-PORTAL-FINAL-CBA-B.zip"
    if hashlib.sha256(causal.read_bytes()).hexdigest() != "d827b624fd6421d093c289e2f3e133e8638b1bb974a70b798eecc67891e83b24":
        raise RuntimeError("first actual OPEN3 causal archive held")
    with zipfile.ZipFile(causal) as saved:
        if saved.testzip() is not None or json.loads(saved.read("linux-gate/run-0001/summary.json"))["steps"]["pytest-B"]["report"]["outcomes"] != {"failed": 5, "passed": 20}:
            raise RuntimeError("actual first causal5RED20PASS receipt required")
    paths = sorted({*FIRST, *TAIL, CLEANUP_TEST})
    python = [path for path in paths if path.endswith(".py")]
    results = {}
    for name, argv in (
        ("ruff", [str(C / ".venv/Scripts/ruff.exe"), "check", *python]),
        ("format", [str(C / ".venv/Scripts/ruff.exe"), "format", "--check", *python]),
        ("mypy", [str(C / ".venv/Scripts/mypy.exe"), "--strict", *python]),
    ):
        done = subprocess.run(argv, cwd=W, capture_output=True, timeout=300)
        (O / (name + ".stdout.txt")).write_bytes(done.stdout)
        (O / (name + ".stderr.txt")).write_bytes(done.stderr)
        results[name] = done.returncode
        if done.returncode:
            print(done.stdout.decode(errors="replace"))
            raise RuntimeError("joined source static refused; no commit")
    source = {path: hashlib.sha256((W / path).read_bytes()).hexdigest() for path in paths}
    (O / "source-guard.json").write_text(json.dumps({"before_head": HEAD, "source": source,
        "held_uncommitted_wip": {}, "static14": results, "manifest_rows_exact": 342,
        "native_producer_segments_byte_held": held, "other_Kernel_IMAGE_builder_AST_held": True,
        "kernel_sha256": digest, "relay_ONErow_only": True, "Mode0555_held": True,
        "baseline_CBA_5RED20PASS_archive_sha256": "d827b624fd6421d093c289e2f3e133e8638b1bb974a70b798eecc67891e83b24",
        "cleanup4_review": "08bdd55d", "cleanup4_mutant_archive_sha256": "41a5365540871091d56396e88320b7fdc0d85a230b1f18586b24af0bff17a923",
        "operation_timeout_ns": None, "retirement_timeout_ns": None,
        "integrated_review": "PENDING_ACTUAL_JOIN", "runtime": "UNRUN", "native_default": "OPEN", "phase_acceptance": "OPEN"}, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({"status": "COHERENT_SOURCE17_STATIC14_GREEN_MF342", "Kernel": digest,
        "static": results, "source_paths": len(source), "native_default": "OPEN"}))


if __name__ == "__main__":
    main()
