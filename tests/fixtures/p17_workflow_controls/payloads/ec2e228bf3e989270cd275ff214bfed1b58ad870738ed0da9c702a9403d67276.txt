# ruff: noqa: INP001, S603, S607, T201 -- Standalone workflow CLI; argv lists invoke Git and the official runner.
"""Frozen-source receipts for official linux_gate commands.

Legacy CLI: run_with_receipt.py WORKTREE LABEL [--delta-base=SHA] [--diagnostic] ARGS...
qualify.py reuses run_receipted and the completed official pre-gate in one process.
"""

from __future__ import annotations

import ast
import fnmatch
import hashlib
import importlib.util
import json
import os
import re
import shlex
import stat
import subprocess
import sys
import time
import tomllib
from datetime import datetime
from pathlib import Path
from typing import Any

CANON = Path("C:/Users/NSDAA/CRYPTO")
PREGATE = CANON / "_wf/claude-85437152/pregate.py"
ENV = {**os.environ, "GIT_OPTIONAL_LOCKS": "0"}
NATIVE_CASE_TARGET = "test2"  # Historical P7 default; dispatch is closed per case below.
NATIVE_CASE_TARGETS = {
    "brain-cli-approved-installed": "test2",
    "brain-b6-composed": "test2",
    "brain-b6-signin-ttl": "test2",
    "ollama-model-store": "test3",
    "grok-private-tree-1.0.52": "test3",
    "p6-native-capabilities": "test",
    "p6-native-engine-prerequisite": "test",
    "p6-native-image-build": "test",
    "p6-native-activation-calibration": "test",
}
NATIVE_CASE_QUALIFICATIONS = {
    "brain-cli-approved-installed": "NATIVE_APPROVED_BRAIN_CLI_COMPONENT_ONLY",
    "brain-b6-composed": "NATIVE_BRAIN_B6_COMPOSED_REGULAR_CALLS_SECURITY_ONLY",
    "brain-b6-signin-ttl": "NATIVE_BRAIN_B6_SIGNIN_TTL_SUBJECT_ONLY",
    "ollama-model-store": "NATIVE_OLLAMA_MODEL_STORE_COMPONENT_ONLY",
    "grok-private-tree-1.0.52": "DIAGNOSTIC_NOT_QUALIFYING",
    "p6-native-capabilities": "DIAGNOSTIC_NOT_QUALIFYING",
    "p6-native-engine-prerequisite": "DIAGNOSTIC_NOT_QUALIFYING",
    "p6-native-image-build": "DIAGNOSTIC_NOT_QUALIFYING",
    "p6-native-activation-calibration": "DIAGNOSTIC_NOT_QUALIFYING",
}



BROWSER_CASE = "portal-claude"
BROWSER_QUALIFICATION = "PORTAL_BROWSER_CALLBACKS_ONLY"
BROWSER_NODE = "tests/browser/portal_claude.py::test_real_chromium_claude_callbacks"
PORTAL_V2_BROWSER_CASE = "portal-v2"
PORTAL_V2_BROWSER_NODE = "tests/browser/portal_v2.py::test_real_chromium_portal_v2"
PORTAL_V2_BROWSER_QUALIFICATION = "PORTAL_V2_BROWSER_ONLY"
BROWSER_CASES = {
    BROWSER_CASE: (BROWSER_NODE, BROWSER_QUALIFICATION),
    PORTAL_V2_BROWSER_CASE: (PORTAL_V2_BROWSER_NODE, PORTAL_V2_BROWSER_QUALIFICATION),
}
BROWSER_PROFILE = "deps/profiles/portal-browser-amd64.json"
BROWSER_DOCKERFILE = "scripts/linux-browser-runner.Dockerfile"

class ReceiptRefusedError(RuntimeError):
    """A refusal before any linux_gate child has been launched."""


def present(path: Path) -> bool:
    """An access error is never interpreted as an absent receipt, lock or log."""
    try:
        path.stat(follow_symlinks=False)
    except FileNotFoundError:
        return False
    return True


def git(wt: Path, *args: str, check: bool = True) -> subprocess.CompletedProcess[str]:
    result = subprocess.run(
        ["git", "-C", str(wt), *args],
        capture_output=True,
        text=True,
        encoding="utf-8",
        check=False,
        env=ENV,
    )
    if check and result.returncode:
        raise RuntimeError(
            f"git {args!r} exited {result.returncode}:\n{result.stdout}\n{result.stderr}"
        )
    return result


def valid_label(label: str) -> str:
    if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._-]{0,63}", label):
        raise ReceiptRefusedError(
            "LABEL: use 1-64 ASCII letters, digits, dots, underscores or hyphens"
        )
    return label


def ident(wt: Path) -> dict[str, Any]:
    files = git(wt, "ls-files", "-s").stdout
    return {
        "utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "head": git(wt, "rev-parse", "HEAD").stdout.strip(),
        "tree": git(wt, "rev-parse", "HEAD^{tree}").stdout.strip(),
        "detached": git(wt, "symbolic-ref", "-q", "HEAD", check=False).returncode == 1,
        "status_porcelain": git(wt, "status", "--porcelain").stdout.splitlines(),
        "tracked_files": len(files.splitlines()),
        "tracked_index_sha256": hashlib.sha256(files.encode("utf-8")).hexdigest(),
    }


def unchanged(before: dict[str, Any], after: dict[str, Any]) -> bool:
    keys = ("head", "tree", "detached", "status_porcelain", "tracked_index_sha256")
    return all(k in after and before[k] == after[k] for k in keys)


def write_json(path: Path, value: object) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value, indent=1, ensure_ascii=False), encoding="utf-8", newline="\n")


# AGENTS7: these source/table mutations have no router-specific subject. All
# x86 requirements stay intact; native functional/architecture checks stay intact.
X86_ONLY_MUTATION_TESTS = frozenset({"tests/hardening/h3/test_tripwire_mutations.py"})


def selected_scope(output: str, leg: str, *, native: bool = False) -> list[str]:
    prefix = "PREGATE-LEG-A " if leg == "A" else "PREGATE-AFFECTED "
    rows = [line[len(prefix) :] for line in output.splitlines() if line.startswith(prefix)]
    if len(rows) != 1:
        raise ReceiptRefusedError(f"PREGATE: expected one {prefix.strip()} line")
    paths = json.loads(rows[0])
    if not isinstance(paths, list) or any(
        not isinstance(p, str)
        or not p.startswith("tests/")
        or "\\" in p
        or "::" in p
        or any(x in ("", ".", "..") for x in p.split("/"))
        for p in paths
    ):
        raise ReceiptRefusedError("PREGATE: invalid tool-selected paths")
    if native:
        # A broad parent cannot silently drop other required tests or accidentally
        # run x86-only mutations. It needs an explicit reviewed file expansion.
        if any(
            mutation.startswith(path + "/")
            for path in paths
            for mutation in X86_ONLY_MUTATION_TESTS
        ):
            raise ReceiptRefusedError(
                "NATIVE_SCOPE: broad parent includes x86-only mutations; "
                "reviewed expansion required"
            )
        return [path for path in paths if path not in X86_ONLY_MUTATION_TESTS]
    return paths


def checked_scope(args: list[str], required: list[str], *, native: bool = False) -> None:
    given = args[args.index("--") + 1 :] if "--" in args else []
    flags = {"-q", "-v", "-x", "-ra", "--tb=short", "--tb=long", "--tb=line", "--tb=no"}
    if any((g.startswith("-") and g not in flags) or "::" in g for g in given):
        raise ReceiptRefusedError("SCOPE: qualifying selectors cannot filter/deselect tests")
    paths = [g.rstrip("/") for g in given if not g.startswith("-")]
    if native:
        # Check the actual argv as well as the pre-gate plan. Extra or broad
        # selectors must not reintroduce the excluded x86-only mutation file.
        if any(
            (path != "tests" and not path.startswith("tests/"))
            or "\\" in path
            or any(part in ("", ".", "..") for part in path.split("/"))
            for path in paths
        ):
            raise ReceiptRefusedError("NATIVE_SCOPE: selectors must be canonical tests/ paths")
        if any(
            path == mutation or mutation.startswith(path + "/")
            for path in paths
            for mutation in X86_ONLY_MUTATION_TESTS
        ):
            raise ReceiptRefusedError("NATIVE_SCOPE: actual selectors include x86-only mutations")
    missing = [r for r in required if not any(r == g or r.startswith(g + "/") for g in paths)]
    if missing:
        raise ReceiptRefusedError("SCOPE: missing tool-selected paths: " + " ".join(missing))
    if not required:
        raise ReceiptRefusedError("EMPTY_SCOPE: qualifier records empty leg A as NOT_REQUIRED")


def _native_discovery(wt: Path, head: str) -> tuple[list[str], dict[str, Any]]:
    """Read discovery DATA from the same frozen tree, without importing pytest/product."""
    alternatives = git(
        wt,
        "ls-tree",
        "--name-only",
        head,
        "--",
        "pytest.ini",
        ".pytest.ini",
        "pytest.toml",
        ".pytest.toml",
        "tox.ini",
        "setup.cfg",
    ).stdout.splitlines()
    if alternatives:
        raise ReceiptRefusedError(
            "NATIVE_SCOPE: competing frozen pytest configuration needs discovery review: "
            + " ".join(alternatives)
        )
    config = git(wt, "show", f"{head}:pyproject.toml").stdout
    settings = tomllib.loads(config).get("tool", {}).get("pytest", {}).get("ini_options", {})
    configured = settings.get("python_files", ["test_*.py", "*_test.py"])
    patterns = shlex.split(configured) if isinstance(configured, str) else configured
    if not isinstance(patterns, list) or any(
        not isinstance(pattern, str) or not pattern for pattern in patterns
    ):
        raise ReceiptRefusedError("NATIVE_SCOPE: invalid frozen python_files discovery patterns")
    return patterns, {
        "config": "pyproject.toml",
        "sha256": hashlib.sha256(config.encode("utf-8")).hexdigest(),
        "python_files": patterns,
    }


def _native_frontier(
    wt: Path, head: str, parent: str, patterns: list[str]
) -> tuple[list[str], list[str], list[dict[str, Any]]]:
    """Open only the committed branch containing an existing exact policy exclusion."""
    kept: list[str] = []
    excluded: list[str] = []
    opened: list[dict[str, Any]] = []

    def visit(path: str) -> None:
        entries = []
        rows = git(wt, "ls-tree", "-z", f"{head}:{path}").stdout
        for row in rows.split("\0"):
            if not row:
                continue
            metadata, name = row.split("\t", 1)
            mode, kind, oid = metadata.split(" ")
            child = path + "/" + name
            entries.append({"path": child, "mode": mode, "kind": kind, "oid": oid})
            if child in X86_ONLY_MUTATION_TESTS:
                if kind != "blob":
                    raise ReceiptRefusedError(
                        "NATIVE_SCOPE: exact x86-only file is not a frozen file: " + child
                    )
                excluded.append(child)
            elif any(mutation.startswith(child + "/") for mutation in X86_ONLY_MUTATION_TESTS):
                if kind != "tree":
                    raise ReceiptRefusedError(
                        "NATIVE_SCOPE: policy branch is not a frozen directory: " + child
                    )
                visit(child)
            elif kind in ("tree", "commit") or (
                name.endswith(".py") and any(fnmatch.fnmatchcase(name, p) for p in patterns)
            ):
                kept.append(child)
        opened.append({"parent": path, "entries": entries})

    visit(parent)
    expected = {m for m in X86_ONLY_MUTATION_TESTS if m.startswith(parent + "/")}
    if set(excluded) != expected:
        raise ReceiptRefusedError(
            "NATIVE_SCOPE: exact policy file absent from frozen parent: " + parent
        )
    return kept, excluded, opened


def scope_plan(
    wt: Path, output: str, leg: str, *, native: bool = False, extra_paths: list[str] | None = None, revision: str | None = None
) -> tuple[list[str], dict[str, Any]]:
    """One official selection plan for both qualifier argv and receipt validation."""
    raw = selected_scope(output, leg)
    if extra_paths is not None:
        # Explicit final-delta union only; the ordinary pre-gate scope is a minimum.
        raw = list(dict.fromkeys([*raw, *extra_paths]))
        raw = [p for p in raw if not any(p.startswith(other + "/") for other in raw if other != p)]
    head = git(wt, "rev-parse", "HEAD" if revision is None else revision + "^{commit}").stdout.strip()
    tree = git(wt, "rev-parse", f"{head}^{{tree}}").stdout.strip()
    required: list[str] = []
    excluded: list[str] = []
    expansions: list[dict[str, Any]] = []
    discovery: dict[str, Any] | None = None
    patterns: list[str] = []
    for path in raw:
        if native and path in X86_ONLY_MUTATION_TESTS:
            excluded.append(path)
            continue
        if native and any(m.startswith(path + "/") for m in X86_ONLY_MUTATION_TESTS):
            if discovery is None:
                patterns, discovery = _native_discovery(wt, head)
            frontier, removed, opened = _native_frontier(wt, head, path, patterns)
            required.extend(frontier)
            excluded.extend(removed)
            expansions.append({"parent": path, "frontier": frontier, "opened": opened})
        else:
            required.append(path)
    if native:
        # Keep an overlapping directory once; it still covers every selected descendant.
        required = list(dict.fromkeys(required))
        required = [
            path
            for path in required
            if not any(path.startswith(other + "/") for other in required if other != path)
        ]
    return required, {
        "raw_required": raw,
        "required": required,
        "pregate_stdout_sha256": hashlib.sha256(output.encode("utf-8")).hexdigest(),
        "source_head": head,
        "source_tree": tree,
        "expanded_parents": expansions,
        "excluded": sorted(set(excluded)),
        "discovery": discovery,
        "x86_only_mutation_policy": sorted(X86_ONLY_MUTATION_TESTS) if native else [],
    }


def command_leg(args: list[str]) -> str:
    command_options = args[: args.index("--")] if "--" in args else args
    leg = "B"
    for index, option in enumerate(command_options):
        if option == "--leg":
            if index + 1 >= len(command_options):
                raise ReceiptRefusedError("LEG: missing value")
            leg = command_options[index + 1]
        elif option.startswith("--leg="):
            leg = option.split("=", 1)[1]
    if leg not in ("A", "B") or any(o.startswith("--root-control") for o in command_options):
        raise ReceiptRefusedError("LEG: qualifying scope requires ordinary pytest leg A or B")
    return leg


def native_case_target(case: str) -> str:
    try:
        return NATIVE_CASE_TARGETS[case]
    except KeyError:
        raise ReceiptRefusedError("NATIVE_CASE: unknown closed native case") from None


def native_case_args(label: str, case: str) -> list[str]:
    return [
        "router-pytest", "--leg", "B", "--label", label,
        "--target", native_case_target(case), "--root-control", case,
    ]



NODE_CASE = "portal-v2-contracts"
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
    return {
        "source_inputs_sha256": {**profile["source_inputs_sha256"], **inputs},
        "portal_node_expected": {
            "parent_id": profile["parent"]["id"],
            "profile_sha256": hashlib.sha256(body).hexdigest(),
            "kind": "DEVELOPMENT_NODE_ONLY",
        },
    }


def node_case_terminal(wt: Path, label: str, run: dict[str, Any]) -> dict[str, Any]:
    unknown = {"verdict": "UNKNOWN", "proven": False, "qualification": "UNQUALIFIED"}
    try:
        if (
            run["state"] != "TERMINAL"
            or run["identity"] != "PROVEN_CLEAN_AND_UNCHANGED"
            or type(run["child_pid"]) is not int
            or run["child_pid"] <= 0
            or not unchanged(run["before"], run["after"])
            or len(run["result_lines"]) != 1
        ):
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
        if (
            not helper.terminal(summary, profile)
            or summary["label"] != label
            or summary["head"] != run["before"]["head"]
            or summary["verdict"] != verdict
            or held != run["scope"]["portal_node_expected"]
            or re.fullmatch(r"trader-linux-portal-node-test:[a-f0-9]{12}", image["tag"]) is None
            or re.fullmatch(r"sha256:[a-f0-9]{64}", image["id"]) is None
            or image["id"] == held["parent_id"]
            or run["result_lines"][0]
            != (
                f"{'GREEN' if verdict == 'GREEN' else 'RED'} {label}: "
                f"portal-node-contracts {verdict}"
            )
        ):
            return unknown
    except (OSError, KeyError, TypeError, ValueError, AttributeError, RuntimeError):
        return unknown
    return {
        "verdict": verdict,
        "proven": True,
        "qualification": NODE_QUALIFICATION if verdict == "GREEN" else "UNQUALIFIED",
        "summary_member": f"linux-gate/{path.parent.name}/summary.json",
        "summary_sha256": hashlib.sha256(raw).hexdigest(),
        "portal_node": image,
    }
def browser_case_spec(case: str) -> tuple[str, str]:
    try:
        return BROWSER_CASES[case]
    except (KeyError, TypeError):
        raise ReceiptRefusedError("BROWSER_CASE: unknown closed browser case") from None


def browser_selector(argument: str) -> bool:
    """Only the two named browser files, including aliases that must refuse."""
    path = os.path.normpath(argument.partition("::")[0].replace("\\", "/"))
    path = path.replace("\\", "/").casefold()
    files = (BROWSER_NODE.partition("::")[0], PORTAL_V2_BROWSER_NODE.partition("::")[0])
    return any(path == name or path.endswith("/" + name) for name in files)


def browser_case_args(label: str, case: str) -> list[str]:
    node, _qualification = browser_case_spec(case)
    return ["pytest", "--leg", "B", "--label", label, "--", node]


def _portal_v2_inputs(wt: Path) -> dict[str, str]:  # noqa: C901 -- One complete frozen bundle validation/refusal boundary.
    """Read only this frozen bundle, its declared inputs/payloads and original corpus."""
    prefix = "frontend/portal/"
    manifest_name = prefix + "dist/assets.manifest.json"
    catalog_name = "src/trader_dash/portal_bundle.py"
    fixed_sources = {
        ".gitattributes",
        ".npmrc",
        "build.mjs",
        "font-sources.json",
        "header-contract.json",
        "index.html",
        "package-lock.json",
        "package.json",
        "tsconfig.json",
    }
    fixed = {
        manifest_name,
        catalog_name,
        "tests/browser/cdp.py",
        "tests/support/journal_wait.py",
        "tests/security/injection/corpus.jsonl",
        "tests/security/injection/xss_corpus.jsonl",
    }

    def read(relative: str) -> bytes:
        path = wt / relative
        parts = [
            wt.joinpath(*Path(relative).parts[:index])
            for index in range(1, len(Path(relative).parts) + 1)
        ]
        if any(
            item.is_symlink() or item.is_junction() for item in parts
        ) or not path.resolve().is_relative_to(wt):
            raise ReceiptRefusedError("BROWSER_CASE: linked portal-v2 input refused")
        return path.read_bytes()

    try:
        body = read(manifest_name)
        manifest = json.loads(body)
        if (
            manifest["schema"] != 1
            or manifest["owner"] != "crypto-private-portal"
            or manifest["manifestSelfExcluded"] is not True
            or manifest["build"]["mode"] != "production"
            or not isinstance(manifest["sources"], dict)
            or not isinstance(manifest["files"], list)
        ):
            raise ValueError("portal-v2 manifest shape")  # noqa: TRY301 -- Normalize this closed source refusal below.
        declared = manifest["sources"]
        actual = set(
            git(wt, "ls-files", "--", prefix + "src", prefix + "public").stdout.splitlines()
        )
        expected = {prefix + name for name in fixed_sources}
        expected.update(actual)
        named = set()
        for name, digest in declared.items():
            if (
                type(name) is not str
                or (
                    name not in fixed_sources
                    and re.fullmatch(r"(?:src|public)/(?:[A-Za-z0-9_-]+/)*[A-Za-z0-9_.-]+", name)
                    is None
                )
                or any(part in {".", ".."} for part in name.split("/"))
                or type(digest) is not str
                or re.fullmatch(r"[a-f0-9]{64}", digest) is None
            ):
                raise ValueError("portal-v2 source name or digest")  # noqa: TRY301 -- Normalize this closed source refusal below.
            relative = prefix + name
            if hashlib.sha256(read(relative)).hexdigest() != digest:
                raise ValueError("portal-v2 source digest differs")  # noqa: TRY301 -- Normalize this closed source refusal below.
            named.add(relative)
        if named != expected:
            raise ValueError("portal-v2 manifest does not cover its exact tracked source/public tree")  # noqa: E501, TRY301  # fmt: skip
        inputs = fixed | named
        outputs = set()
        for row in manifest["files"]:
            name, size, digest = row["path"], row["bytes"], row["sha256"]
            if (
                type(name) is not str
                or re.fullmatch(
                    r"(?:assets/[A-Za-z0-9_.-]+\.(?:js|css)|"
                    r"fonts/[a-z][a-z0-9-]{0,63}-[a-f0-9]{64}\.(?:ttf|woff2)|"
                    r"licenses/[A-Za-z0-9_.-]+|index\.html|THIRD-PARTY-NOTICES\.txt)",
                    name,
                )
                is None
                or any(part in {".", ".."} for part in name.split("/"))
                or type(size) is not int
                or size <= 0
                or type(digest) is not str
                or re.fullmatch(r"[a-f0-9]{64}", digest) is None
            ):
                raise ValueError("portal-v2 payload identity")  # noqa: TRY301 -- Normalize this closed source refusal below.
            relative = prefix + "dist/" + name
            payload = read(relative)
            if (
                relative in outputs
                or len(payload) != size
                or hashlib.sha256(payload).hexdigest() != digest
            ):
                raise ValueError("portal-v2 payload differs or repeats")  # noqa: TRY301 -- Normalize this closed source refusal below.
            outputs.add(relative)
        if not outputs:
            raise ValueError("portal-v2 payloads absent")  # noqa: TRY301 -- Normalize this closed source refusal below.
        inputs.update(outputs)
        tracked = git(wt, "ls-files", "-s", "--", *sorted(inputs)).stdout.splitlines()
        if len(tracked) != len(inputs) or any(not line.startswith("100") for line in tracked):
            raise ValueError("portal-v2 inputs must be tracked regular files")  # noqa: TRY301 -- Normalize this closed source refusal below.
        assignments = {
            item.target.id: ast.literal_eval(item.value)
            for item in ast.parse(read(catalog_name)).body
            if isinstance(item, ast.AnnAssign)
            and isinstance(item.target, ast.Name)
            and item.target.id in {"BUNDLE_MANIFEST_SHA256", "BUNDLE_MANIFEST_BYTES"}
        }
        if assignments != {
            "BUNDLE_MANIFEST_SHA256": hashlib.sha256(body).hexdigest(),
            "BUNDLE_MANIFEST_BYTES": len(body),
        }:
            raise ValueError("portal-v2 catalog manifest association differs")  # noqa: TRY301 -- Normalize this closed source refusal below.
        return {name: hashlib.sha256(read(name)).hexdigest() for name in sorted(inputs)}
    except (OSError, KeyError, TypeError, ValueError, SyntaxError) as error:
        raise ReceiptRefusedError("BROWSER_CASE: frozen portal-v2 inputs unavailable") from error


def browser_case_source(wt: Path, case: str = BROWSER_CASE) -> dict[str, Any]:
    """The exact public, tracked inputs already held by the frozen-source receipt."""
    node, _qualification = browser_case_spec(case)
    inputs = (BROWSER_PROFILE, BROWSER_DOCKERFILE, node.partition("::")[0])
    tracked = git(wt, "ls-files", "-s", "--", *inputs).stdout.splitlines()
    if len(tracked) != len(inputs) or any(not line.startswith("100") for line in tracked):
        raise ReceiptRefusedError(
            "BROWSER_CASE: expected tracked regular profile, Dockerfile and test"
        )
    try:
        blobs = {}
        for relative in inputs:
            path = wt / relative
            if path.is_symlink() or path.is_junction() or not path.resolve().is_relative_to(wt):
                raise ReceiptRefusedError("BROWSER_CASE: linked source input refused")
            blobs[relative] = path.read_bytes()
        profile = json.loads(blobs[BROWSER_PROFILE])
        hashes = {relative: hashlib.sha256(body).hexdigest() for relative, body in blobs.items()}
        if (
            profile["schema"] != "trader.linux-gate.portal-browser-amd64.v1"
            or profile["platform"] != "linux/amd64"
            or profile["source"]["dockerfile"] != {
                "path": BROWSER_DOCKERFILE, "sha256": hashes[BROWSER_DOCKERFILE],
            }
        ):
            raise ReceiptRefusedError("BROWSER_CASE: profile source or platform differs")
        binary_paths = {
            "/usr/lib/chromium/chromium",
            "/usr/lib/chromium/chrome-sandbox",
            "/usr/bin/certutil",
        }
        packages = {row["name"]: row["version"] for row in profile["packages"]}
        if (
            re.fullmatch(r"sha256:[a-f0-9]{64}", profile["parent"]["id"]) is None
            or set(profile["binaries"]) != binary_paths
            or len(packages) != profile["package_count"]
        ):
            raise ReceiptRefusedError("BROWSER_CASE: invalid parent or package closure")
    except (OSError, KeyError, TypeError, ValueError) as error:
        raise ReceiptRefusedError("BROWSER_CASE: frozen source inputs unavailable") from error
    if case == PORTAL_V2_BROWSER_CASE:
        hashes.update(_portal_v2_inputs(wt))
    return {
        "source_inputs_sha256": hashes,
        "portal_browser_expected": {
            "parent_id": profile["parent"]["id"],
            "profile_sha256": hashes[BROWSER_PROFILE],
            "binaries": profile["binaries"],
            "packages": packages,
        },
    }


def _browser_summary(wt: Path, label: str) -> Path | None:
    directory = wt / ".cache/linux-gate" / label
    summaries = list(directory.glob("run-*/summary.json"))
    if len(summaries) != 1:
        return None
    summary = summaries[0]
    parts = (directory.parent.parent, directory.parent, directory, summary.parent, summary)
    if (
        any(path.is_symlink() or path.is_junction() for path in parts)
        or not summary.resolve().is_relative_to(wt)
        or not stat.S_ISREG(summary.lstat().st_mode)
        or summary.lstat().st_nlink != 1
    ):
        return None
    return summary


def _browser_report_matches(
    verdict: str, label: str, lines: list[str], step: dict[str, Any], *, node: str = BROWSER_NODE
) -> bool:
    report = step.get("report")
    if not isinstance(report, dict):
        return False
    exit_status = report.get("exit_status")
    outcomes = report.get("outcomes")
    failures = report.get("failures")
    if (
        type(exit_status) is not int or step.get("exit") != exit_status
        or not isinstance(outcomes, dict)
        or any(type(count) is not int for count in outcomes.values())
        or not isinstance(failures, list)
        or type(report.get("deselected")) is not int or report["deselected"] != 0
        or report.get("skips") != {} or report.get("skip_ids") != {}
    ):
        return False
    if verdict == "GREEN":
        return (
            lines[-1] == f"GREEN {label}: pytest-B"
            and exit_status == 0 and outcomes == {"passed": 1} and failures == []
        )
    if exit_status != 1 or not failures or any(
        not isinstance(failure, dict)
        or failure.get("id") != node
        or failure.get("kind") not in ("failed", "error")
        for failure in failures
    ):
        return False
    kinds = [failure["kind"] for failure in failures]
    exact_counts = outcomes == {kind: kinds.count(kind) for kind in set(kinds)}
    if verdict == "INFRA":
        return (
            exact_counts and lines[-1].startswith(f"RED {label}: infrastructure ")
            and any(
                isinstance(line, str) and "BrowserInfrastructureError: PORTAL_BROWSER_INFRA" in line
                for failure in failures
                for line in failure.get("lines", ())
            )
        )
    return (
        exact_counts and lines[-1].startswith(f"RED {label}: pytest-B:")
        and kinds.count("failed") == 1
    )


def browser_case_terminal(wt: Path, label: str, run: dict[str, Any]) -> dict[str, Any]:  # noqa: PLR0911 -- Each unproven boundary retains UNKNOWN.
    unproven = {"verdict": "UNKNOWN", "proven": False, "qualification": "UNQUALIFIED"}
    lines = run.get("result_lines", [])
    child_pid = run.get("child_pid")
    if (
        type(child_pid) is not int or child_pid <= 0
        or len(lines) != 1
        or run.get("state") != "TERMINAL"
        or run.get("identity") != "PROVEN_CLEAN_AND_UNCHANGED"
        or not unchanged(run["before"], run["after"])
    ):
        return unproven
    scope = run.get("scope")
    if not isinstance(scope, dict):
        return unproven
    try:
        node, qualification = browser_case_spec(scope.get("browser_case"))
    except ReceiptRefusedError:
        return unproven
    if scope.get("node") != node or scope.get("qualification") != qualification:
        return unproven
    try:
        path = _browser_summary(wt, label)
        if path is None:
            return unproven
        raw = path.read_bytes()
        summary = json.loads(raw)
        verdict = {0: "GREEN", 1: "RED", 3: "INFRA"}.get(run["exit"])
        browser = summary["portal_browser"]
        tag, image_id = browser["tag"], browser["id"]
        held = {key: value for key, value in browser.items() if key not in {"tag", "id"}}
        expected = run["scope"]["portal_browser_expected"]
        if (
            verdict is None
            or summary["label"] != label
            or summary["head"] != run["before"]["head"]
            or summary["verdict"] != verdict
            or summary.get("machine") != "x86_64"
            or re.fullmatch(r"trader-linux-browser-test:[a-f0-9]{12}", tag) is None
            or re.fullmatch(r"sha256:[a-f0-9]{64}", image_id) is None
            or image_id == expected["parent_id"]
            or held != expected
            or (scope["browser_case"] == PORTAL_V2_BROWSER_CASE and (
                summary.get("portal_browser_case") != PORTAL_V2_BROWSER_CASE
                or summary.get("portal_browser_node") != PORTAL_V2_BROWSER_NODE
            ))
            or not _browser_report_matches(
                verdict, label, lines, summary["steps"]["pytest-B"], node=node
            )
        ):
            return unproven
    except (OSError, KeyError, TypeError, ValueError, AttributeError):
        return unproven
    return {
        "verdict": verdict,
        "proven": True,
        "qualification": qualification if verdict == "GREEN" else "UNQUALIFIED",
        "summary_member": f"linux-gate/{path.parent.name}/summary.json",
        "summary_sha256": hashlib.sha256(raw).hexdigest(),
        "portal_browser": browser,
    }


def native_batch_plan(wt: Path, output: str, manifest: dict[str, Any], *, revision: str | None = None) -> dict[str, Any]:
    """Validate the approved final native batch as a union, never a partial qualification.

    The collection and mutation classification are explicit reviewed Linux DATA inputs.
    Frozen discovery independently proves the file partition; exact node/outcome totals
    are also joined to the same-head whole x86 gate before the batch can become GREEN.
    """
    def need(condition: bool, message: str) -> None:
        if not condition:
            raise ReceiptRefusedError("NATIVE_BATCH: " + message)

    before = ident(wt) if revision is None else {
        "head": git(wt, "rev-parse", revision + "^{commit}").stdout.strip(),
        "tree": git(wt, "rev-parse", revision + "^{tree}").stdout.strip(),
    }
    need(manifest.get("schema") == "p5-native-final-batch-v1", "unknown manifest schema")
    need(manifest.get("state") == "READY", "manifest is not READY")
    need(manifest.get("decision") == "SIMPLIFY-P5-CLOSURE-20261127", "decision required")
    need(manifest.get("target") == "test3", "Phase 5 requires dedicated test3")
    need(manifest.get("source_head") == before["head"], "manifest head differs")
    need(manifest.get("source_tree") == before["tree"], "manifest tree differs")
    need(manifest.get("quiet_router_required") is True, "quiet-router scheduling requirement must be explicit")
    for key in ("x86_receipt", "x86_summary"):
        need(isinstance(manifest.get(key), str) and bool(manifest[key]), f"{key} path required before launch")
        path = Path(manifest[key]).resolve()
        need(path.is_relative_to((CANON / ".cache").resolve()), f"{key} must stay in canonical .cache")
        need(path.name in ("summary.json", "runner-summary.json") if key == "x86_summary" else path.parent == (CANON / ".cache/integration/receipts").resolve() and re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._-]{0,63}\.json", path.name) is not None, f"{key} must name the expected evidence kind")
    collection = manifest.get("collection", {})
    need(collection.get("source_head") == before["head"], "collection head differs")
    need(collection.get("source_tree") == before["tree"], "collection tree differs")
    need(bool(collection.get("linux_evidence")), "exact-head Linux collection evidence required")
    patterns, discovery = _native_discovery(wt, before["head"])
    configuration = tomllib.loads(git(wt, "show", f"{before['head']}:pyproject.toml").stdout)
    need(configuration.get("tool", {}).get("pytest", {}).get("ini_options", {}).get("testpaths") == ["tests"], "frozen whole-B discovery must use tests/")
    names = git(wt, "ls-tree", "-r", "--name-only", before["head"], "--", "tests").stdout.splitlines()
    test_files = {
        name for name in names
        if name.endswith(".py") and any(fnmatch.fnmatchcase(name.rsplit("/", 1)[-1], p) for p in patterns)
    }
    need(bool(test_files), "no frozen test files")

    def node_list(value: object) -> list[str]:
        need(isinstance(value, list), "node IDs must be lists")
        assert isinstance(value, list)
        need(all(isinstance(n, str) and "::" in n and n.partition("::")[0] in test_files for n in value), "invalid collection node ID")
        need(len(value) == len(set(value)), "duplicate collection node IDs")
        return value

    selected = {leg: node_list(collection.get("selected", {}).get(leg)) for leg in ("A", "B")}
    default_deselected = {leg: node_list(collection.get("default_deselected", {}).get(leg)) for leg in ("A", "B")}
    for leg in ("A", "B"):
        need(not (set(selected[leg]) & set(default_deselected[leg])), "selected/default-deselected overlap")
    need(bool(selected["A"]) and bool(selected["B"]), "empty final leg collection")
    policy = manifest.get("mutation_policy", {})
    catalog = set(node_list(policy.get("catalog_nodeids")))
    generic = set(node_list(policy.get("generic_nodeids")))
    retained = set(node_list(policy.get("retained_native_nodeids")))
    need(bool(policy.get("classification_evidence")), "reviewed mutation classification required")
    need(catalog <= set(selected["B"]), "mutation catalog not in selected collection")
    policy_nodes = {n for n in selected["B"] if n.partition("::")[0] in X86_ONLY_MUTATION_TESTS}
    need(not generic & retained and generic | retained == catalog - policy_nodes, "every mutation needs exactly one disposition")
    need(all(n.startswith("tests/hardening/") for n in generic), "only generic hardening mutations may be deselected")
    need(not generic & policy_nodes, "file-policy and keyword exclusions overlap")
    # Parse the real runner's DATA, without importing it or a product module on Windows.
    program = ast.parse(git(wt, "show", f"{before['head']}:scripts/linux_gate.py").stdout)
    declarations = [n.value for n in program.body if isinstance(n, ast.AnnAssign) and isinstance(n.target, ast.Name) and n.target.id == "LEG_A_TESTS"]
    need(len(declarations) == 1, "one frozen LEG_A_TESTS declaration required")
    leg_a = list(ast.literal_eval(declarations[0]))
    need(all(isinstance(p, str) and p.partition("::")[0].startswith("tests/") for p in leg_a), "invalid frozen final A selectors")

    def covered(node: str, paths: list[str]) -> bool:
        file = node.partition("::")[0]
        return any(node == path or node.startswith(path + "::") or node.startswith(path + "[") or file == path or file.startswith(path + "/") for path in paths)

    need(all(covered(n, leg_a) for n in selected["A"] + default_deselected["A"]), "A collection exceeds frozen encoding subset")
    parts = [{"name": "A", "leg": "A", "paths": leg_a, "pytest_args": leg_a, "expected_selected": len(selected["A"]), "expected_deselected": len(default_deselected["A"]), "excluded_nodeids": []}]
    shards = manifest.get("shards")
    need(isinstance(shards, list) and len(shards) == 3, "exactly three B shards required")
    union: list[str] = []
    for index, shard in enumerate(shards):
        paths = shard.get("paths", [])
        need(isinstance(paths, list) and bool(paths), "each B shard needs paths")
        need(all(isinstance(p, str) and p.startswith("tests/") and "\\" not in p and "::" not in p and not any(s in ("", ".", "..") for s in p.split("/")) for p in paths), "B shards accept canonical paths only")
        expanded: list[str] = []
        for path in paths:
            if path in X86_ONLY_MUTATION_TESTS:
                continue
            if any(m.startswith(path + "/") for m in X86_ONLY_MUTATION_TESTS):
                frontier, _, _ = _native_frontier(wt, before["head"], path, patterns)
                expanded.extend(frontier)
            else:
                expanded.append(path)
        chosen = {n for n in selected["B"] if covered(n, expanded)}
        removed = generic & chosen
        clauses = shard.get("exclude_clauses", [])
        # No path/node separators: every term matched below is guaranteed to
        # occur inside a real pytest item/parent name, never across two names.
        need(isinstance(clauses, list) and all(isinstance(terms, list) and bool(terms) and all(isinstance(t, str) and t.lower() not in ("and", "or", "not") and re.fullmatch(r"[A-Za-z_][A-Za-z0-9_.-]*", t) for t in terms) for terms in clauses), "invalid exclusion keyword clauses")
        need(len(clauses) == len({tuple(terms) for terms in clauses}), "duplicate exclusion clauses")
        def matches(node: str) -> bool:
            return any(all(term.lower() in node.lower() for term in terms) for terms in clauses)
        matched = {n for n in chosen if matches(n)}
        need(matched == removed, "keyword names must match exactly the declared generic node IDs")
        need(not any(matches(n) for n in retained), "keyword removes a native-specific mutation")
        expression = "not (" + " or ".join("(" + " and ".join(terms) + ")" for terms in clauses) + ")"
        filters = ["-k", expression] if clauses else []
        need(bool(chosen - removed), "empty native B shard")
        parts.append({"name": f"B{index + 1}", "leg": "B", "paths": expanded, "pytest_args": expanded + filters, "expected_selected": len(chosen - removed), "expected_deselected": sum(covered(n, expanded) for n in default_deselected["B"]) + len(removed), "excluded_nodeids": sorted(removed)})
        union.extend(expanded)
    required, scope = scope_plan(wt, output, "B", native=True, revision=revision)
    native_files = test_files - X86_ONLY_MUTATION_TESTS
    # An affected path may contain only imported helpers. Prove that it exists
    # in the same frozen tracked tree; the full discovery and importer partition
    # below still requires every native test file and selected node exactly once.
    need(all(any(covered(name, [path]) for name in names) for path in required), "affected path absent from frozen tracked test tree")
    need(all(sum(covered(f, p["paths"]) for p in parts[1:]) == 1 for f in native_files), "B paths must partition every frozen test file exactly once")
    need(all(covered(file, union) for file in native_files if covered(file, required)), "B union misses an affected test file")
    need(all(sum(covered(n, p["paths"]) for p in parts[1:]) == 1 for n in selected["B"] if n not in policy_nodes), "B node partition differs")
    need(sum(any(p == "tests/safebox" or p.startswith("tests/safebox/") for p in part["paths"]) for part in parts[1:]) == 1, "safebox must occur in one serial shard")
    return {"schema": manifest["schema"], "head": before["head"], "tree": before["tree"], "target": "test3", "parts": parts, "scope_plan": scope, "discovery": discovery, "native_test_files": len(native_files), "x86_B_selected": len(selected["B"]), "excluded_policy_nodeids": sorted(policy_nodes), "excluded_generic_nodeids": sorted(generic), "x86_receipt": manifest.get("x86_receipt"), "x86_summary": manifest.get("x86_summary")}



DEPENDENCY_BUILD_QUALIFICATION = "BUILD_DATA_ONLY"
DEPENDENCY_BUILD_ARG_COUNT = 9
DEPENDENCY_BUILD_OUTPUT_LIMIT = 1048576


def dependency_build_args(label: str, target: str, image: str, cutoff: str) -> list[str]:
    if target not in {"x86", "test5"}:
        raise ReceiptRefusedError("DEPENDENCY_BUILD: assigned actual target required")
    prefix = "sha256:" if target == "x86" else "routeros-config-sha256:"
    if re.fullmatch(re.escape(prefix) + r"[0-9a-f]{64}", image) is None:
        raise ReceiptRefusedError("DEPENDENCY_BUILD: qualified explicit runtime identity required")
    if re.fullmatch(r"\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}Z", cutoff) is None:
        raise ReceiptRefusedError("DEPENDENCY_BUILD: explicit UTC upload cutoff required")
    try:
        datetime.strptime(cutoff, "%Y-%m-%dT%H:%M:%S%z")
    except ValueError as error:
        raise ReceiptRefusedError("DEPENDENCY_BUILD: UTC upload cutoff is invalid") from error
    return [
        "dependency-resolve",
        "--label",
        label,
        "--target",
        target,
        "--image",
        image,
        "--uploaded-prior-to",
        cutoff,
    ]


def dependency_build_terminal(
    wt: Path,
    label: str,
    args: list[str],
    run: dict[str, Any],
) -> dict[str, Any]:
    unknown: dict[str, Any] = {
        "status": "DEPENDENCY_BUILD_UNPROVEN",
        "proven": False,
        "qualification": DEPENDENCY_BUILD_QUALIFICATION,
    }
    try:
        directory, raw, summary = dependency_build_summary(wt, label)
        dependency_build_binding(summary, args, run)
        verdict = summary.get("verdict")
        if verdict not in {"GREEN", "RED"} or type(run.get("exit")) is not int:
            return unknown
        result = {
            "status": "DEPENDENCY_BUILD_" + str(verdict),
            "proven": True,
            "qualification": DEPENDENCY_BUILD_QUALIFICATION,
            "run": directory.name,
            "summary_sha256": hashlib.sha256(raw).hexdigest(),
            "resolution_sha256": None,
        }
        if verdict == "GREEN":
            resolution = directory / "resolution.json"
            if (
                run["exit"] != 0
                or resolution.is_symlink()
                or not resolution.is_file()
                or resolution.stat().st_size > DEPENDENCY_BUILD_OUTPUT_LIMIT
            ):
                return unknown
            digest = hashlib.sha256(resolution.read_bytes()).hexdigest()
            resolver = summary.get("resolver")
            if not isinstance(resolver, dict) or digest != resolver.get("stdout_sha256"):
                return unknown
            result["resolution_sha256"] = digest
    except (OSError, ValueError, TypeError, KeyError, ReceiptRefusedError) as error:
        return unknown | {"error": f"{type(error).__name__}: {error}"}
    return result


def dependency_build_summary(
    wt: Path,
    label: str,
) -> tuple[Path, bytes, dict[str, Any]]:
    parent = wt / ".cache/linux-gate" / label
    if parent.is_symlink() or not parent.is_dir():
        raise ReceiptRefusedError("DEPENDENCY_BUILD: actual log directory absent")
    candidates = [p for p in parent.iterdir() if p.is_dir() and re.fullmatch(r"run-\d{4}", p.name)]
    if len(candidates) != 1 or candidates[0].is_symlink():
        raise ReceiptRefusedError("DEPENDENCY_BUILD: one actual owned run required")
    directory = candidates[0]
    path = directory / "summary.json"
    if (
        path.is_symlink()
        or not path.is_file()
        or path.stat().st_size > 4 * DEPENDENCY_BUILD_OUTPUT_LIMIT
    ):
        raise ReceiptRefusedError("DEPENDENCY_BUILD: bounded regular summary required")
    raw = path.read_bytes()
    summary = json.loads(raw)
    if not isinstance(summary, dict):
        raise ReceiptRefusedError("DEPENDENCY_BUILD: summary must be an object")
    return directory, raw, summary


def dependency_build_binding(
    summary: dict[str, Any],
    args: list[str],
    run: dict[str, Any],
) -> None:
    target = args[4]
    plan = summary.get("plan")
    physical = summary.get("container" if target == "x86" else "router")
    if not isinstance(plan, dict) or not isinstance(physical, dict):
        raise ReceiptRefusedError("DEPENDENCY_BUILD: actual source and physical cleanup required")
    actual = (
        run.get("state"),
        run.get("identity"),
        summary.get("qualification"),
        summary.get("pytest_leg_accepted") is False,
        summary.get("phase_accepted") is False,
        summary.get("complete") is True,
        summary.get("source_unchanged") is True,
        plan.get("source_head"),
        plan.get("source_tree"),
        plan.get("target"),
        plan.get("image"),
        plan.get("cutoff"),
        physical.get("removed") is True,
    )
    expected = (
        "TERMINAL",
        "PROVEN_CLEAN_AND_UNCHANGED",
        DEPENDENCY_BUILD_QUALIFICATION,
        True,
        True,
        True,
        True,
        run["before"]["head"],
        run["before"]["tree"],
        target,
        args[6],
        args[8],
        True,
    )
    if actual != expected:
        raise ReceiptRefusedError(
            "DEPENDENCY_BUILD: actual source/runtime/cleanup association unproven"
        )


def run_receipted(  # noqa: C901, PLR0912, PLR0913, PLR0915 -- One guarded child/receipt/lock lifetime.
    wt: Path,
    label: str,
    args: list[str],
    *,
    delta: str | None = None,
    diagnostic: bool = False,
    pre: subprocess.CompletedProcess[str] | None = None,
    expected: dict[str, Any] | None = None,
    native_batch: dict[str, Any] | None = None,
    batch_part: int | None = None,
    final_delta: dict[str, Any] | None = None,
    native_case: str | None = None,
    browser_case: str | None = None,
    dependency_build: bool = False,
    node_case: str | None = None,
) -> tuple[int, dict[str, Any]]:
    """Run one child to terminal; interrupted/uncertain children retain their marker and lock."""
    valid_label(label)
    if (
        (node_case is not None and (browser_case is not None or native_case is not None))
        or (browser_case is not None and native_case is not None)
        or (dependency_build and node_case is not None)
    ):
        raise ReceiptRefusedError(
            "CASE_CONFLICT: Node, browser and native cases require separate closed invocations"
        )
    wt = wt.resolve()
    before = ident(wt)
    if not before["detached"]:
        raise ReceiptRefusedError("NOT_DETACHED: use a dedicated detached worktree")
    if before["status_porcelain"]:
        raise ReceiptRefusedError("DIRTY: tracked or untracked changes")
    if expected is not None and not unchanged(expected, before):
        raise ReceiptRefusedError("IDENTITY_UNPROVEN: source changed since pre-gate")
    receipts = CANON / ".cache/integration/receipts"
    receipts.mkdir(parents=True, exist_ok=True)
    receipt_path = receipts / f"{label}.json"
    if present(receipt_path) or any(p.name.startswith(label + ".") for p in receipts.iterdir()):
        raise ReceiptRefusedError("LABEL_USED: preserve previous receipts; use a fresh run label")
    if dependency_build:
        if (
            len(args) != DEPENDENCY_BUILD_ARG_COUNT
            or args != dependency_build_args(label, args[4], args[6], args[8])
            or diagnostic or native_case is not None or browser_case is not None
            or node_case is not None
            or native_batch is not None or batch_part is not None or final_delta is not None
            or pre is not None or expected is None
        ):
            raise ReceiptRefusedError(
                "DEPENDENCY_BUILD: closed build-only frozen invocation required"
            )
        logs = wt / ".cache/linux-gate" / label
        if present(logs):
            raise ReceiptRefusedError("LABEL_USED: preserve previous dependency build logs")
    elif args and args[0] == "dependency-resolve":
        raise ReceiptRefusedError("DEPENDENCY_BUILD: explicit build-only receipt scope required")
    if native_case is not None:
        p6_diagnostic = native_case in {"p6-native-capabilities", "p6-native-engine-prerequisite", "p6-native-image-build", "p6-native-activation-calibration"}
        if (
            p6_diagnostic != diagnostic
            or native_case not in NATIVE_CASE_QUALIFICATIONS
            or args != native_case_args(label, native_case)
            or (diagnostic and not p6_diagnostic)
            or native_batch is not None
            or batch_part is not None
            or final_delta is not None
            or (pre is None and not p6_diagnostic)
            or expected is None
        ):
            raise ReceiptRefusedError(
                "NATIVE_CASE: exact frozen pre-gate and closed B/assigned-target argv required"
            )
        if present(CANON / ".cache/linux-gate" / label):
            raise ReceiptRefusedError("LABEL_USED: preserve previous native case logs")
    node_source = None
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
    if browser_case is not None:
        if (
            args != browser_case_args(label, browser_case)
            or diagnostic or native_case is not None or native_batch is not None
            or batch_part is not None or final_delta is not None
            or expected is None or pre is None or delta is None
            or re.fullmatch(r"[0-9a-f]{40}", delta) is None
            or pre.args != [sys.executable, "-I", str(PREGATE), str(wt), "--base", delta]
        ):
            raise ReceiptRefusedError(
                "BROWSER_CASE: exact frozen full pre-gate and isolated B/x86 argv required"
            )
        if present(wt / ".cache/linux-gate" / label):
            raise ReceiptRefusedError("LABEL_USED: preserve previous browser case logs")
        browser_source = browser_case_source(wt, browser_case)
    elif any(browser_selector(argument) for argument in args):
        raise ReceiptRefusedError("BROWSER_CASE: an explicit browser case is required")
    scope = None
    if dependency_build:
        scope = {"qualification": DEPENDENCY_BUILD_QUALIFICATION, "target": args[4],
                 "pytest_leg_accepted": False, "phase_accepted": False}
    if (
        args and (args[0] in ("pytest", "router-pytest") or node_source is not None)
        and not diagnostic
    ):
        leg = "B" if native_case is not None or node_source is not None else command_leg(args)
        against = delta or git(wt, "merge-base", "origin/main", "HEAD").stdout.strip()
        if pre is None:
            pre = subprocess.run(
                [sys.executable, "-I", str(PREGATE), str(wt), "--base", against, "--affected-only"],
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="replace",
                env=ENV,
                check=False,
            )
        elif expected is None:
            raise ReceiptRefusedError("PREGATE: reuse requires the frozen before-source record")
        (receipts / f"{label}.pregate.stdout.txt").write_text(pre.stdout, encoding="utf-8")
        (receipts / f"{label}.pregate.stderr.txt").write_text(pre.stderr or "", encoding="utf-8")
        if pre.returncode or not any(
            line.startswith("PREGATE GREEN ") for line in pre.stdout.splitlines()
        ):
            raise ReceiptRefusedError(
                "PREGATE: official pre-gate was not GREEN; raw output preserved"
            )
        native = args[0] == "router-pytest"
        if native_case is not None:
            scope = {
                "base": against,
                "leg": leg,
                "target": native_case_target(native_case),
                "native_case": native_case,
                "qualification": "NATIVE_CASE_ONLY",
                "pytest_leg_accepted": False,
                "phase_accepted": False,
            }
        elif browser_source is not None:
            scope = {
                "base": against,
                "leg": "B",
                "target": "x86",
                "browser_case": browser_case,
                "node": browser_case_spec(browser_case)[0],
                "qualification": browser_case_spec(browser_case)[1],
                "pytest_leg_accepted": False,
                "phase_accepted": False,
                **browser_source,
            }
        elif node_source is not None:
            scope = {"base": against, "leg": "B", "target": "x86", "node_case": node_case,
                     "qualification": NODE_QUALIFICATION, "pytest_leg_accepted": False,
                     "phase_accepted": False, **node_source}
        elif final_delta is not None:
            if native_batch is not None or expected is None:
                raise ReceiptRefusedError("FINAL_DELTA: explicit original frozen/pre-gate context required")
            # Reuse this invocation's one shared-validator result. No registry or
            # repeated old-archive/import-graph validation inside the receipt.
            member = final_delta
            if member.get("schema") != "final-train-delta-member-v1" or member["new_source"]["head"] != before["head"] or member["new_source"]["tree"] != before["tree"] or member["target"] != ("test3" if native else "x86") or member["leg"] != leg or hashlib.sha256(Path(member["baseline"]["path"]).read_bytes()).hexdigest() != member["baseline"]["sha256"]:
                raise ReceiptRefusedError("FINAL_DELTA: validated current-source member facts differ")
            required, plan = member["paths"], member["scope_plan"]
            expected_args = ["router-pytest" if native else "pytest", "--leg", leg, "--label", label]
            expected_args += ["--target", "test3"] if native else []
            if args != [*expected_args, "--", *member["pytest_args"]]:
                raise ReceiptRefusedError("FINAL_DELTA: argv differs from actual validated scope/classification")
            # Keep the existing superset check on canonical paths; only the original
            # READY classification may append its independently proven native filter.
            checked_scope([*expected_args, "--", *required], required, native=native)
        elif native_batch is not None:
            if not native or expected is None or type(batch_part) is not int or batch_part not in range(4):
                raise ReceiptRefusedError("NATIVE_BATCH: frozen official native batch context required")
            batch = native_batch_plan(wt, pre.stdout, native_batch)
            part = batch["parts"][batch_part]
            expected_args = ["router-pytest", "--leg", part["leg"], "--label", label, "--target", "test3", "--", *part["pytest_args"]]
            if args != expected_args:
                raise ReceiptRefusedError("NATIVE_BATCH: argv differs from the validated batch member")
            required = part["paths"]
            plan = {"source_head": batch["head"], "source_tree": batch["tree"], "required": required, "batch_union_scope_plan": batch["scope_plan"], "selection_kind": "FINAL_ENCODING_SUBSET" if leg == "A" else "FINAL_B_PATH_PARTITION"}
        else:
            required, plan = scope_plan(wt, pre.stdout, leg, native=native)
            checked_scope(args, required, native=native)
        if native_case is None and browser_source is None and node_source is None:
            scope = {
                "base": against,
                "delta": delta is not None,
                "leg": leg,
                "required": required,
                "scope_plan": plan,
                "platform": "native" if native else "x86",
                "x86_only_mutation_policy": sorted(X86_ONLY_MUTATION_TESTS) if native else [],
            }
        if final_delta is not None:
            scope["qualification"] = "FINAL_DELTA_MEMBER_ONLY"
            scope["final_delta_baseline_sha256"] = member["baseline"]["sha256"]
            scope["final_delta_selected_nodeids"] = member["selected_nodeids"]
            scope["final_delta_excluded_nodeids"] = member["excluded_nodeids"]
        if native_batch is not None:
            scope["qualification"] = "BATCH_MEMBER_ONLY_NOT_INDIVIDUALLY_QUALIFYING"
            scope["batch_part"] = batch_part
            scope["expected_selected"] = part["expected_selected"]
            scope["expected_deselected"] = part["expected_deselected"]
            scope["excluded_nodeids"] = part["excluded_nodeids"]
            scope["batch_manifest_sha256"] = hashlib.sha256(json.dumps(native_batch, sort_keys=True, separators=(",", ":")).encode("utf-8")).hexdigest()
    if not unchanged(before, ident(wt)):
        raise ReceiptRefusedError("IDENTITY_UNPROVEN: source changed before child launch")
    gitdir = Path(git(wt, "rev-parse", "--absolute-git-dir").stdout.strip())
    marks = gitdir / "receipt-runs"
    marks.mkdir(exist_ok=True)
    if present(gitdir / "locked") or any(marks.iterdir()):
        raise ReceiptRefusedError("LOCKED: another lock/run marker exists; inspect and preserve it")
    mark = marks / f"{label}-{os.getpid()}"
    mark.write_text(str(os.getpid()), encoding="ascii")
    locked = git(
        CANON, "worktree", "lock", "--reason", f"receipt run {label}", str(wt), check=False
    )
    if locked.returncode:
        raise ReceiptRefusedError("LOCK: " + locked.stderr.strip())
    local = wt / ".cache/linux-gate" / label / "receipt.json"
    record: dict[str, Any] = {
        "worktree": str(wt),
        "label": label,
        "command": ["scripts/linux_gate.py", *args],
        "before": before,
        "after": None,
        "scope": "DIAGNOSTIC_NOT_QUALIFYING" if diagnostic else scope,
        "state": "RUNNING",
        "identity": "IDENTITY_UNPROVEN",
        "exit": None,
        "result_lines": [],
        "worktree_lock": "locked",
        "child_pid": None,
    }
    for path in (local, receipt_path):
        write_json(path, record)
    with (
        (receipts / f"{label}.stdout.txt").open("xb") as stdout,
        (receipts / f"{label}.stderr.txt").open("xb") as stderr,
    ):
        child = subprocess.Popen(
            [sys.executable, "-I", "scripts/linux_gate.py", *args],
            cwd=wt,
            stdout=stdout,
            stderr=stderr,
        )
        record["child_pid"] = child.pid
        mark.write_text(
            json.dumps({"owner_pid": os.getpid(), "child_pid": child.pid}), encoding="ascii"
        )
        for path in (local, receipt_path):
            write_json(path, record)
        code = child.wait()  # No finally unlock: interruption leaves the actual run protected.
    try:
        after = ident(wt)
    except (subprocess.CalledProcessError, OSError) as exc:
        after = {"error": str(exc)}
    output = (receipts / f"{label}.stdout.txt").read_text(encoding="utf-8", errors="replace")
    errors = (receipts / f"{label}.stderr.txt").read_text(encoding="utf-8", errors="replace")
    lines = [
        line
        for line in output.splitlines()
        if line.startswith((f"GREEN {label}:", f"RED {label}:"))
    ]
    proven = unchanged(before, after) and not after.get("status_porcelain")
    record.update(
        after=after,
        state="TERMINAL",
        exit=code,
        result_lines=lines,
        identity="PROVEN_CLEAN_AND_UNCHANGED" if proven else "IDENTITY_UNPROVEN",
    )
    if dependency_build:
        record["dependency_build_result"] = dependency_build_terminal(wt, label, args, record)
    if browser_source is not None:
        record["browser_case_result"] = browser_case_terminal(wt, label, record)
    if node_source is not None:
        record["node_case_result"] = node_case_terminal(wt, label, record)
    for path in (local, receipt_path):
        write_json(path, record)
    if node_source is not None and not record["node_case_result"]["proven"]:
        # Retain the original actual marker/lock on unproved container/session retirement.
        return 3, record
    mark.unlink()
    if not any(marks.iterdir()):
        reason = (gitdir / "locked").read_text(encoding="utf-8").strip()
        if reason != f"receipt run {label}":
            raise RuntimeError("worktree lock owner changed; preserve the new lock")
        git(CANON, "worktree", "unlock", str(wt))
    sys.stdout.write(output[-3000:])
    if code and errors:
        sys.stdout.write(errors[-1500:])
    print("RECEIPT", record["identity"], before["head"][:9], label)
    if dependency_build:
        return (code if record["dependency_build_result"]["proven"] else 3), record
    if node_source is not None:
        return (code if record["node_case_result"]["proven"] else 3), record
    if browser_source is not None:
        return (code if record["browser_case_result"]["proven"] else 3), record
    return (code or (0 if proven and lines and lines[-1].startswith("GREEN ") else 3)), record


def main(argv: list[str] | None = None) -> int:
    values = list(sys.argv[1:] if argv is None else argv)
    minimum_cli_values = 3
    if len(values) < minimum_cli_values:
        print(__doc__)
        return 2
    wt, label, args = Path(values[0]), values[1], values[2:]
    delta, diagnostic = None, False
    while args and (args[0].startswith("--delta-base=") or args[0] == "--diagnostic"):
        option, args = args[0], args[1:]
        if option.startswith("--delta-base="):
            delta = option.split("=", 1)[1]
        else:
            diagnostic = True
    try:
        return run_receipted(wt, label, args, delta=delta, diagnostic=diagnostic)[0]
    except ReceiptRefusedError as exc:
        print("RECEIPT_REFUSED", exc)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
