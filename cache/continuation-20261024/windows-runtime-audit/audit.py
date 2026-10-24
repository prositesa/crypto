"""Read-only tracked src audit of immutable local Git refs; no product imports or credentials."""

from __future__ import annotations

import ast
import hashlib
import json
import re
import subprocess
from pathlib import Path

ROOT = Path("C:/Users/NSDAA/CRYPTO")
OUT = Path(__file__).resolve().parent
REFS = {
    "local_main_ref": "refs/heads/main",
    "latest_fetched_origin_main": "refs/remotes/origin/main",
    "canonical_current_branch": "refs/heads/claude/project-status-remaining-dd262f",
    "PR10_KR6": "refs/heads/codex/kr6-public-foundation",
    "PR15_E1": "refs/heads/codex/p5-e1-vocabulary",
    "PR13_P6": "refs/heads/kimi/p6-chatgpt-provider",
}
WINDOWS_IMPORTS = {"pywintypes", "win32cred", "win32crypt", "winreg", "msvcrt", "nt", "winsound", "pythoncom", "win32api", "win32con", "win32event", "win32file", "win32security", "win32service", "win32process"}
BROAD = re.compile(r"win32|winreg|DPAPI|Credential\s*Manager|WindowsVault|msvcrt|windll|WinDLL|OleDLL|WINFUNCTYPE|os\.name|sys\.platform|platform\.system|powershell|cmd\.exe|\.exe\b|\.cmd\b|\.bat\b|CreateProcess|CreateMutex|GetConsoleMode|CreateNamedPipe|named.?pipe|creationflags|CREATE_NO_WINDOW|STARTUPINFO|CTRL_BREAK_EVENT|ProactorEventLoop|WindowsSelectorEventLoopPolicy", re.I)
API = re.compile(r"\b(?:win32\w+|pywintypes|winreg|msvcrt)\.|ctypes\.(?:windll|WinDLL|OleDLL|WINFUNCTYPE)|\bos\.(?:startfile|add_dll_directory)\b|\b(?:CREATE_NO_WINDOW|STARTUPINFO|CTRL_BREAK_EVENT|ProactorEventLoop|WindowsSelectorEventLoopPolicy)\b")


def sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def git(*args: str) -> bytes:
    result = subprocess.run(["git", "-c", "core.fsmonitor=false", *args], cwd=ROOT, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    if result.returncode:
        raise RuntimeError((args, result.returncode, result.stderr.decode("utf-8", errors="replace")))
    return result.stdout


def tree(commit: str) -> dict[str, str]:
    result = {}
    for item in git("ls-tree", "-r", "-z", commit, "--", "src/").split(b"\0"):
        if not item:
            continue
        prefix, path = item.split(b"\t", 1)
        mode, kind, blob = prefix.split()
        assert kind == b"blob"
        result[path.decode("utf-8")] = blob.decode("ascii")
    return result


def blobs(oids: list[str]) -> dict[str, bytes]:
    raw = subprocess.run(["git", "cat-file", "--batch"], cwd=ROOT, input=("\n".join(oids) + "\n").encode("ascii"), stdout=subprocess.PIPE, stderr=subprocess.PIPE, check=True).stdout
    result = {}
    at = 0
    for expected in oids:
        end = raw.index(b"\n", at)
        oid, kind, size = raw[at:end].split()
        assert oid.decode("ascii") == expected and kind == b"blob"
        at = end + 1
        count = int(size)
        result[expected] = raw[at:at+count]
        at += count
        assert raw[at:at+1] == b"\n"
        at += 1
    assert at == len(raw)
    return result


def context(node: ast.AST, parents: dict[ast.AST, ast.AST]) -> dict[str, object]:
    functions, guards = [], []
    while node in parents:
        node = parents[node]
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            functions.append(node.name)
        elif isinstance(node, ast.If):
            guards.append(ast.unparse(node.test))
    return {"owners": list(reversed(functions)), "guards": list(reversed(guards))}


def inspect_source(data: bytes) -> dict[str, object]:
    text = data.decode("utf-8")
    lines = text.splitlines()
    broad = [{"line": i, "text": line.strip()} for i, line in enumerate(lines, 1) if BROAD.search(line)]
    parsed = ast.parse(text)
    parents = {child: parent for parent in ast.walk(parsed) for child in ast.iter_child_nodes(parent)}
    imports = []
    api_nodes = []
    windows_selections = []
    for node in ast.walk(parsed):
        if isinstance(node, (ast.Import, ast.ImportFrom)):
            names = [alias.name for alias in node.names] if isinstance(node, ast.Import) else [node.module or ""]
            for name in names:
                if name.split(".", 1)[0] in WINDOWS_IMPORTS or name == "trader.admin.vault.windows":
                    imports.append({"line": node.lineno, "import": name, "source": lines[node.lineno - 1].strip(), **context(node, parents)})
        if isinstance(node, ast.Call):
            callee = ast.unparse(node.func)
            if API.search(callee):
                api_nodes.append({"line": node.lineno, "callee": callee, **context(node, parents)})
            if callee in {"WindowsVault", "Win32CredentialBackend", "DpapiFileStore"}:
                windows_selections.append({"line": node.lineno, "callee": callee, **context(node, parents)})
    return {"sha256": sha(data), "broad_matches": broad, "windows_imports": imports, "windows_api_calls": api_nodes, "windows_factory_calls": windows_selections}


def main() -> None:
    commits = {name: git("rev-parse", ref).decode("ascii").strip() for name, ref in REFS.items()}
    trees = {name: tree(commit) for name, commit in commits.items()}
    selected = {name: {path: oid for path, oid in items.items() if path.endswith(".py")} for name, items in trees.items()}
    unique = sorted({oid for items in selected.values() for oid in items.values()})
    contents = blobs(unique)
    inspected = {oid: inspect_source(data) for oid, data in contents.items()}
    inventories = {}
    for name, items in selected.items():
        matching = {path: inspected[oid] for path, oid in items.items() if inspected[oid]["broad_matches"]}
        hard = {path: item for path, item in matching.items() if item["windows_imports"] or item["windows_api_calls"] or item["windows_factory_calls"]}
        inventories[name] = {"ref": REFS[name], "commit": commits[name], "tracked_src_python_files": len(items), "broad_matched_files": len(matching), "hard_or_conditional_native_sites": hard, "all_broad_matches": matching}
    main_items = trees["latest_fetched_origin_main"]
    deltas = {}
    for name, items in trees.items():
        if name == "latest_fetched_origin_main":
            continue
        changed = sorted(path for path in main_items.keys() | items.keys() if main_items.get(path) != items.get(path))
        relevant = [path for path in changed if path in inventories[name]["all_broad_matches"] or path in inventories["latest_fetched_origin_main"]["all_broad_matches"]]
        deltas[name] = {"changed_tracked_src_paths_vs_fetched_main": changed, "windows_matched_changed_paths": relevant}
    evidence = {"snapshots": inventories, "deltas": deltas, "unique_python_blobs_ast_parsed": len(unique)}
    raw_path = OUT / "tracked-source-scan.json"
    raw_path.write_text(json.dumps(evidence, indent=2, ensure_ascii=True) + "\n", encoding="utf-8")
    important = [
        "src/trader/admin/ctl/__main__.py", "src/trader/admin/ctl/entry.py",
        "src/trader/admin/vault/__main__.py", "src/trader/admin/vault/windows.py",
        "src/trader/admin/vault/console.py", "src/trader/admin/vault/__init__.py",
        "src/trader/store/writer_lock.py", "src/trader/store/volume.py",
    ]
    source_pins = {name: {path: sha(contents[items[path]]) for path in important if path in items} for name, items in selected.items()}
    extracts = OUT / "source-extracts"
    extracts.mkdir(exist_ok=True)
    for name in ["local_main_ref", "latest_fetched_origin_main", "canonical_current_branch", "PR10_KR6", "PR15_E1", "PR13_P6"]:
        for path in important[:6]:
            data = contents[selected[name][path]]
            dest = extracts / name / path
            dest.parent.mkdir(parents=True, exist_ok=True)
            dest.write_bytes(data)
    policy = ROOT / "docs/spec/RULES-PRECEDENCE.md"
    receipt = {
        "status": "READ_ONLY_AUDIT_CONFIRMS_ACTIVE_LEGACY_WINDOWS_CLI_BINDINGS_LINUX_RUNTIME_MIGRATION_DEBT",
        "snapshots": {name: {"ref": REFS[name], "commit": commits[name], "tracked_src_python_files": len(items)} for name, items in selected.items()},
        "ref_freshness": "origin/main is the latest locally fetched GitHub tracking ref; no fetch/network performed. local main is separately recorded and older; never substitute its older CLI routing for current origin/main.",
        "tracked_source_scan": {"path": str(raw_path), "sha256": sha(raw_path.read_bytes())},
        "important_source_pins": source_pins,
        "findings": [
            {"classification": "ACTIVE_LEGACY_WINDOWS_ONLY_IMPLEMENTATION", "path": "src/trader/admin/vault/windows.py", "lines": [54,55,56,133,140,153,167,200,225,282,285], "detail": "Unconditional pywintypes/win32cred/win32crypt imports; actual Credential Manager operations and DPAPI encrypt/decrypt. Default WindowsVault backend is Win32CredentialBackend, optional overflow is DpapiFileStore. This source is not platform-neutral and cannot import successfully in the existing Linux gate without Windows extensions. No credentials were opened by this audit."},
            {"classification": "ACTIVE_RUNTIME_SELECTION_CONFLICT", "path": "src/trader/admin/ctl/entry.py", "detail": "Unconditional module-level from trader.admin.vault.windows import WindowsVault precedes command routing. main explicitly constructs WindowsVault for non-market/non-risk legacy command groups. A group routed early within main still cannot avoid the top-level import. Current task branches and fetched main retain the binding; exact per-snapshot source/line inventory is pinned."},
            {"classification": "ACTIVE_RUNTIME_SELECTION_CONFLICT", "path": "src/trader/admin/vault/__main__.py", "lines": [16,24], "detail": "python -m trader.admin.vault imports WindowsVault and directly constructs it in main; no OS or Linux factory selection."},
            {"classification": "CURRENT_PARTIAL_BYPASS_NOT_A_COMPLETE_LINUX_PORT", "path": "src/trader/admin/ctl/__main__.py", "detail": "Newer current source routes only risk to risk.main without importing entry. Other argv groups route to entry and import the hard Windows backend. The older local main imports entry unconditionally for all groups. Each snapshot's exact module body is preserved."},
            {"classification": "PORTABLE_CONDITIONAL_COMPATIBILITY", "path": "src/trader/admin/vault/console.py", "lines": [40,41,76,77,79,80,106], "detail": "msvcrt import and GetConsoleMode call are guarded by sys.platform==win32; the Linux branch uses os.isatty. This is not an unconditional Win32 import dependency on Linux. User-facing PowerShell wording is stale platform guidance; root handles policy/docs wording separately."},
            {"classification": "LIBRARY_PACKAGE_NOT_A_WINDOWS_BACKEND_FACTORY", "path": "src/trader/admin/vault/__init__.py", "detail": "Package imports console/commands/keypairs but does not import windows.py or construct WindowsVault. Generic Vault interfaces, portable Secret/Masker and InMemoryVault are not proof of a Linux encrypted production backend. No LinuxVault/FileVault implementation or factory was found in scanned src."},
            {"classification": "PORTABLE_OR_HISTORICAL_TEXT_NOT_WINDOWS_BINDING", "detail": "Clock monotonic/wall-clock logic, WebSocket measurement comments, timing quantization comments and generic rolling-window variable names do not themselves call Windows APIs. They must not be counted as removed dependencies or runtime OS selection."},
            {"classification": "ACTUAL_LINUX_RUNTIME_COMPONENTS", "paths": ["src/trader/store/writer_lock.py", "src/trader/store/volume.py", "src/trader/config/bootstrap.py"], "detail": "Store uses fcntl.flock and Linux /proc/self/mountinfo/sysfs, bootstrap uses Linux path validation. These are Linux design/implementation facts; the Windows vault debt does not imply the whole product architecture is Windows."},
        ],
        "static_call_chains": [
            {"entry": "python -m trader.admin.ctl (non-risk group on newer refs)", "chain": ["ctl/__main__.py: from ctl.entry import main", "ctl/entry.py module top: from vault.windows import WindowsVault", "vault/windows.py module top: import pywintypes/win32cred/win32crypt"], "effect": "Linux import can fail before parser/route execution, including market and bare usage."},
            {"entry": "legacy key/secret/exchange CLI", "chain": ["ctl.entry.main", "WindowsVault()", "Win32CredentialBackend()", "CredRead/CredWrite/CredDelete/CredEnumerate on demand"], "effect": "Actual concrete Windows credential backend selection; no Linux OS factory branch."},
            {"entry": "python -m trader.admin.vault", "chain": ["vault/__main__.py module top imports windows", "main constructs WindowsVault", "run_command"], "effect": "Windows-only operator composition remains callable, not an unreachable sample."},
            {"entry": "python -m trader.admin.ctl risk on newer refs", "chain": ["ctl/__main__.py risk branch", "risk.main"], "effect": "Dedicated risk route avoids entry's Windows import. This bounded bypass does not fix remaining CLI groups or implement future safebox custody."},
        ],
        "required_conflict_resolution_scope_not_implemented": [
            "Replace remaining production composition-root selection with the intended Linux/safe-box custody interface, under a precise claim and approved secret-storage/lifecycle design. Do not silently select InMemoryVault or retain a Windows production dependency.",
            "Remove eager Windows backend import from Linux CLI reachable paths, including key/secret/exchange/market and no-argument parsing. Preserve human console safety and fail-closed behavior; do not hide missing custody behind a passing fake.",
            "Coordinate with AMEND5/LX L6: signing/secret custody belongs to trader_safebox, not a new core credential store. Separate planned router VPS/brain/sbox/workshop containers remain intact; Windows stays development/sync/browser only.",
            "After actual scoped implementation, targeted Linux import/CLI/credential-boundary checks and authoritative gate must prove migration. Existing known baseline errors are retained debt, not proof Windows is absent.",
        ],
        "saved_native_evidence_reused_without_rerun": {"path": str(ROOT / ".cache/continuation-20261024/kr6-foundation/final-gate-integrated/terminal-review.json"), "sha256": sha((ROOT / ".cache/continuation-20261024/kr6-foundation/final-gate-integrated/terminal-review.json").read_bytes()), "meaning": "Previously retained Linux full-gate import/collection failures for pywintypes support actual reachability; no new execution by this audit."},
        "policy_source": {"path": str(policy), "sha256": sha(policy.read_bytes()), "meaning": "RULES-PRECEDENCE line45 is authoritative Linux deployment intent; it is not substituted for source evidence."},
        "limits": ["No dynamic import or OS execution of product modules; call reach is source analysis plus retained native evidence, not new runtime trace.", "No source, tests, docs, Git mutation, fetch, network, native/Docker, credential file/credential-store access.", "Committed tracked src only across six pinned refs; current task source deltas included. Work-in-progress untracked new pure files already separately pinned by their owners; no hidden credential/config tree inspected.", "No claim that router deployment is complete or that current incomplete deployment makes Windows production-authoritative."],
        "exact_NEXT": "ROOT records this concrete legacy runtime conflict/current pins and assigns the minimal Linux/safe-box custody/CLI migration claim; preserve existing ongoing source freezes and successful proof reuse.",
    }
    target = OUT / "receipt.json"
    target.write_text(json.dumps(receipt, indent=2, ensure_ascii=True) + "\n", encoding="utf-8")
    print(json.dumps({"receipt": str(target), "sha256": sha(target.read_bytes()), "scan_sha256": sha(raw_path.read_bytes()), "snapshot_commits": commits, "native_site_paths": {name: list(item["hard_or_conditional_native_sites"]) for name, item in inventories.items()}}))


if __name__ == "__main__":
    main()
