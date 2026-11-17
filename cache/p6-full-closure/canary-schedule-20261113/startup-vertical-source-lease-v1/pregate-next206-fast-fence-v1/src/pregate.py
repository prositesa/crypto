"""Pre-gate check: the cheap checks that must pass BEFORE any 3 h full gate (user 2026-11-07:
«ليش ماتعرفون تسوون الشي من اول مره صح»). Every RED of 2026-11-07 that was not a load flake would have
been caught here in minutes (a safe-box MANIFEST row, a pinned file hash, an affected test package).

usage: python -I pregate.py <worktree> [--base origin/main] [--no-mypy]
Checks (no Docker): 1 clean tree; 2 ruff check + format --check on changed .py; 3 mypy --strict on
changed .py (unless --no-mypy); 4 the safe-box MANIFEST (TW1) against the committed bytes: every row's
sha256 and the exact file set; 5 every literal sha256 pin of a CHANGED file found anywhere in tests/
or scripts/ equals that file's committed sha256; 6 affected tests: the changed test files, every test
file that imports a changed module (import graph), tests/architecture when src/ changed, tests/hardening
when a changed product file is named in it, tests/safebox/frozen when a safe-box file changed; 7 async
fixture loops (AGENTS.md lesson 41, Root's _wf/codex-01a187fc/check_async_fixture_loops.py, owner copy
here): in every tracked tests/ file, no call inside an async def reaches asyncio.run / run_until_complete,
directly or through module-level helpers resolved across the task tree (local, from-imports, relative
imports, module aliases, re-exports; transitive), AST only, no imports or Docker.
Exit 0 only when 1-5 and 7 pass; it then prints the focused-leg command for the affected tests (run it with
_wf/claude-85437152/run_with_receipt.py) which must be GREEN before the full gate starts.
"""
import ast, hashlib, json, re, subprocess, sys, tomllib
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8", errors="replace")
VENV = Path("C:/Users/NSDAA/CRYPTO/.venv/Scripts")
SAFEBOX_TREES = ("src/trader_safebox/", "tests/safebox/", "tests/invariants/")
SAFEBOX_SINGLE = ("deps/locks/safebox.lock",)
MANIFEST = "src/trader_safebox/data/MANIFEST.toml"
NL, TAB = chr(10), chr(9)
PIN = re.compile(r"""["']([\w./-]+\.(?:py|toml|json|lock|txt|sh|cfg|ini|md|yaml|yml))["']\s*[:,]\s*\(?\s*["']([0-9a-f]{64})["']""")


def _raw_git(wt, *args, binary=False):
    r = subprocess.run(["git", "-C", wt, *args], capture_output=True, check=True)
    return r.stdout if binary else r.stdout.decode("utf-8", errors="replace")


# Private source policy: metadata is resolved before every possible content reader.
_ACTIVE_SOURCE = None
HISTORY_PROVIDER_SHA256 = "b5664392da547e0e56a8f59ac8c0655330dbb9bd75c6ea0e0885dbbf5ed490e4"
FAST_FENCE_SHA256 = "b76efc2653fe3545fecc17a1e4fa463409a4f56f4dff2c27de086a9b4b9fbc90"


def load_fast_fence():
    path = Path(__file__).with_name("fast_source_fence.py")
    raw = path.read_bytes()
    if hashlib.sha256(raw).hexdigest() != FAST_FENCE_SHA256:
        raise RuntimeError("HOLD fast source fence identity")
    namespace = {"__name__": "p6_fixed_fast_fence", "__file__": str(path), "__source_bytes__": raw}
    exec(compile(raw, str(path), "exec"), namespace)
    return namespace


def load_history_provider():
    path = Path(__file__).with_name("historical_blob_fact.py")
    raw = path.read_bytes()
    if hashlib.sha256(raw).hexdigest() != HISTORY_PROVIDER_SHA256:
        raise RuntimeError("HOLD historical provider code identity")
    namespace = {"__name__": "p6_fixed_history_fact", "__file__": str(path)}
    exec(compile(raw, str(path), "exec"), namespace)
    namespace["validate"]()
    return path, raw, namespace


class _PublicSourcePolicy:
    def __init__(self, wt, provider):
        self.wt, self.provider = wt, provider
        self.head = _raw_git(wt, "rev-parse", "HEAD").strip()
        self.default = _raw_git(wt, "rev-parse", "origin/main").strip()
        self.base = _raw_git(wt, "merge-base", self.default, self.head).strip()
        for value in (self.head, self.default, self.base):
            if not re.fullmatch(r"[0-9a-f]{40}", value):
                raise RuntimeError("HOLD immutable ref format")
        self.current = self._tree(self.head)
        self.baseline = self._tree(self.base)
        self.index = _raw_git(wt, "ls-files", "--stage", "-z", binary=True)
        self._check_index(self.index)
        self._fence()

    @staticmethod
    def _path(name):
        # Closed host-neutral filename grammar. In particular, no Win32 trim,
        # device/ADS/short-name spellings or Git-quoted line representation.
        if not isinstance(name, str) or not re.fullmatch(r"[A-Za-z0-9_./\[\]-]+", name):
            raise RuntimeError("HOLD unsafe source path")
        reserved = {"CON", "PRN", "AUX", "NUL", "CLOCK$", "CONIN$", "CONOUT$"}
        reserved.update("COM" + str(i) for i in range(1, 10))
        reserved.update("LPT" + str(i) for i in range(1, 10))
        for part in name.split("/"):
            if (part in ("", ".", "..") or part.endswith((".", " "))
                    or part.split(".", 1)[0].upper() in reserved):
                raise RuntimeError("HOLD ambiguous Windows source component")
        return name

    @staticmethod
    def _denied(name, oid):
        return name.rsplit("/", 1)[-1].casefold() == "bootstrap.toml" or oid == "007735c8c2f6a76bc7e5788597dbf8b32228b47f"

    def _tree(self, commit):
        raw = _raw_git(self.wt, "ls-tree", "-r", "-z", commit, binary=True)
        rows, folded = {}, set()
        if not raw or not raw.endswith(b"\0"):
            raise RuntimeError("HOLD incomplete source metadata")
        for item in raw[:-1].split(b"\0"):
            fields, name_raw = item.split(b"\t", 1)
            mode, kind, oid = fields.decode("ascii").split()
            name = self._path(name_raw.decode("utf-8"))
            if (mode not in ("100644", "100755") or kind != "blob"
                    or not re.fullmatch(r"[0-9a-f]{40}", oid)
                    or name in rows or name.casefold() in folded):
                raise RuntimeError("HOLD ambiguous source metadata")
            rows[name] = (mode, oid)
            folded.add(name.casefold())
        return rows

    def _check_index(self, raw):
        rows = {}
        if not raw or not raw.endswith(b"\0"):
            raise RuntimeError("HOLD incomplete index metadata")
        for item in raw[:-1].split(b"\0"):
            fields, name_raw = item.split(b"\t", 1)
            mode, oid, stage = fields.decode("ascii").split()
            name = self._path(name_raw.decode("utf-8"))
            if stage != "0" or name in rows or self._denied(name, oid):
                raise RuntimeError("HOLD protected or conflicted index")
            rows[name] = (mode, oid)
        if rows != self.current or any(self._denied(n, row[1]) for n, row in self.current.items()):
            raise RuntimeError("HOLD protected or changed current source")

    def _fence(self):
        if (_raw_git(self.wt, "rev-parse", "HEAD").strip() != self.head
                or _raw_git(self.wt, "rev-parse", "origin/main").strip() != self.default
                or _raw_git(self.wt, "ls-files", "--stage", "-z", binary=True) != self.index):
            raise RuntimeError("HOLD current source/ref drift")
        self.provider["validate"]()

    def _row(self, commit, name):
        name = self._path(name)
        if commit == self.head:
            return self.current.get(name)
        if commit == self.base:
            return self.baseline.get(name)
        raise RuntimeError("HOLD unbound source revision")

    def _body(self, name, oid):
        self._path(name)
        if self._denied(name, oid):
            raise RuntimeError("HOLD protected source body")
        self._fence()
        body = _raw_git(self.wt, "cat-file", "blob", oid, binary=True)
        if hashlib.sha1(b"blob " + str(len(body)).encode("ascii") + b"\0" + body).hexdigest() != oid:
            raise RuntimeError("HOLD source blob identity")
        self._fence()
        return body

    def current_bytes(self):
        # Only after the complete metadata fence may paths be formed/stat/read.
        # This also checks the exact bytes handed to original external tools.
        self._fence()
        for name, (_mode, oid) in self.current.items():
            self._path(name)
            if self._denied(name, oid):
                raise RuntimeError("HOLD protected physical input")
        root = Path(self.wt).resolve()
        for name, (_mode, oid) in self.current.items():
            self._path(name)
            if self._denied(name, oid):
                raise RuntimeError("HOLD protected physical input")
            path = root.joinpath(*name.split("/"))
            if path.is_symlink() or not path.resolve().is_relative_to(root) or not path.is_file():
                raise RuntimeError("HOLD physical source type")
            raw = path.read_bytes()
            if hashlib.sha1(b"blob " + str(len(raw)).encode("ascii") + b"\0" + raw).hexdigest() != oid:
                raise RuntimeError("HOLD physical source changed")
        self._fence()

    def body(self, commit, name):
        if name.rsplit("/", 1)[-1].casefold() == "bootstrap.toml":
            raise RuntimeError("HOLD protected source name")
        row = self._row(commit, name)
        return None if row is None else self._body(name, row[1])

    def digest(self, commit, name):
        row = self._row(commit, name)
        if row is None:
            return None
        self._fence()
        if row[1] == self.provider["OID"]:
            return self.provider["fact"](row[1])[0]
        return hashlib.sha256(self._body(name, row[1])).hexdigest()

    def historical_digests(self, ids, names_by_oid):
        values = {}
        ordinary = []
        self._fence()
        for oid in ids:
            if not re.fullmatch(r"[0-9a-f]{40}", oid) or oid not in names_by_oid:
                raise RuntimeError("HOLD uncovered historical object")
            for name in names_by_oid[oid]:
                self._path(name)
            if oid == self.provider["OID"]:
                values[oid] = self.provider["fact"](oid)[0]
            else:
                if any(self._denied(name, oid) for name in names_by_oid[oid]):
                    raise RuntimeError("HOLD uncovered protected history")
                ordinary.append(oid)
        # Preserve ordinary historical bytes and complete digest relation, with the
        # one fixed opaque fact removed from byte IO rather than from classification.
        if ordinary:
            raw = subprocess.run(["git", "-C", self.wt, "cat-file", "--batch"],
                                 input=(NL.join(ordinary) + NL).encode(), capture_output=True, check=True).stdout
            pos = 0
            for oid in ordinary:
                end = raw.index(b"\n", pos)
                header_oid, kind, size_text = raw[pos:end].split()
                size = int(size_text)
                body = raw[end + 1:end + 1 + size]
                if header_oid.decode() != oid or kind != b"blob" or len(body) != size or raw[end + 1 + size:end + 2 + size] != b"\n":
                    raise RuntimeError("HOLD historical batch identity")
                if hashlib.sha1(b"blob " + str(size).encode() + b"\0" + body).hexdigest() != oid:
                    raise RuntimeError("HOLD historical blob mismatch")
                values[oid] = hashlib.sha256(body).hexdigest()
                pos = end + size + 2
            if pos != len(raw):
                raise RuntimeError("HOLD historical batch trailing content")
        self._fence()
        return values

    def content_diff(self, name):
        before, after = self._row(self.base, name), self._row(self.head, name)
        for row in (before, after):
            if row is not None and self._denied(name, row[1]):
                raise RuntimeError("HOLD protected content diff")
        self._fence()
        value = _raw_git(self.wt, "--literal-pathspecs", "diff", "--no-ext-diff", "--no-textconv", "--no-renames", "-U0", self.base, self.head, "--", name)
        self._fence()
        return value

    def _raw_rows(self, raw):
        """Exact -z raw metadata. Unknown or incomplete records never disappear."""
        if not isinstance(raw, bytes) or (raw and not raw.endswith(b"\0")):
            raise RuntimeError("HOLD incomplete raw metadata")
        tokens = raw.split(b"\0")
        result = []
        pos = 0
        while pos < len(tokens) - 1:
            header = tokens[pos].lstrip(b"\n")
            pos += 1
            if not header.startswith(b":") or pos >= len(tokens) - 1:
                raise RuntimeError("HOLD unknown raw metadata record")
            parts = header[1:].decode("ascii").split(" ")
            if (len(parts) != 5 or any(mode not in ("000000", "100644", "100755") for mode in parts[:2])
                    or any(not re.fullmatch(r"[0-9a-f]{40}", oid) for oid in parts[2:4])
                    or parts[4] not in ("A", "M", "D")):
                raise RuntimeError("HOLD unsupported raw metadata record")
            name = self._path(tokens[pos].decode("utf-8"))
            pos += 1
            old_mode, new_mode, old_oid, new_oid, status = parts
            if ((old_mode == "000000") != (old_oid == "0" * 40)
                    or (new_mode == "000000") != (new_oid == "0" * 40)
                    or (status == "A") != (old_mode == "000000")
                    or (status == "D") != (new_mode == "000000")):
                raise RuntimeError("HOLD inconsistent raw metadata record")
            result.append((old_mode, new_mode, old_oid, new_oid, status, name))
        return result

    def _changed_paths(self):
        raw = _raw_git(self.wt, "diff", "--no-renames", "--raw", "-z", "--no-abbrev", self.base, self.head, binary=True)
        rows = self._raw_rows(raw)
        seen = set()
        changed = []
        for old_mode, new_mode, old_oid, new_oid, status, name in rows:
            if name in seen:
                raise RuntimeError("HOLD duplicate changed path")
            seen.add(name)
            if ((None if old_mode == "000000" else (old_mode, old_oid)) != self.baseline.get(name)
                    or (None if new_mode == "000000" else (new_mode, new_oid)) != self.current.get(name)):
                raise RuntimeError("HOLD changed metadata mismatch")
            if status in ("A", "M"):
                changed.append(name)
        expected = {name for name, row in self.current.items() if self.baseline.get(name) != row}
        removed = set(self.baseline) - set(self.current)
        if set(changed) != expected or seen != expected | removed:
            raise RuntimeError("HOLD omitted or extra changed metadata")
        return changed

    def git(self, args, binary=False):
        self._fence()
        if args == ("status", "--porcelain"):
            value = _raw_git(self.wt, *args, binary=binary)
            self._fence()
            return value
        if args == ("merge-base", "origin/main", "HEAD"):
            return self.base + "\n"
        if args == ("diff", "--name-only", "--diff-filter=AMR", self.base, "HEAD"):
            value = "\n".join(self._changed_paths()) + "\n"
            self._fence()
            return value.encode() if binary else value
        if args == ("ls-files",):
            return "\n".join(self.current) + "\n"
        if args == ("rev-parse", "--short=9", "HEAD"):
            return self.head[:9] + "\n"
        if args == ("log", "--raw", "--no-abbrev", "--format=", self.base + "..HEAD"):
            raw = _raw_git(self.wt, "log", "--no-renames", "--raw", "-z", "--no-abbrev", "--format=", self.base + ".." + self.head, binary=True)
            rows = self._raw_rows(raw)
            value = "".join(":" + " ".join(row[:5]) + "\t" + row[5] + "\n" for row in rows)
            self._fence()
            return value.encode() if binary else value
        if len(args) == 6 and args[:5] == ("diff", "-U0", self.base, "HEAD", "--"):
            return self.content_diff(args[5])
        raise RuntimeError("HOLD unapproved Git reader")


def git(wt, *args, binary=False):
    if _ACTIVE_SOURCE is None or wt != _ACTIVE_SOURCE.wt:
        raise RuntimeError("HOLD source policy not installed")
    return _ACTIVE_SOURCE.git(args, binary)


def private_history_main(oracle_guard, provider):
    global _ACTIVE_SOURCE
    if len(sys.argv) != 2 or sys.argv[1].startswith("--"):
        raise RuntimeError("HOLD private default scope only")
    _ACTIVE_SOURCE = _PublicSourcePolicy(sys.argv[1], provider)
    fast = load_fast_fence()
    with fast["installed"](globals(), _ACTIVE_SOURCE, provider) as mode:
        print("FAST-SOURCE-FENCE " + mode["git_mode"])
        _ACTIVE_SOURCE.current_bytes()
        try:
            return _main_with_oracle(oracle_guard)
        finally:
            _ACTIVE_SOURCE.current_bytes()


def imports_any(path, body, modules):
    """True when the file imports a changed module in any form: ``import a.b``, ``from a.b import x``,
    ``from a import b`` (module b of package a; missed before 2026-11-08, test_prep_grok) and the
    relative ``from . import b`` / ``from .b import x``. An unparsable file falls back to a text match."""
    try:
        tree = ast.parse(body)
    except (SyntaxError, ValueError):
        return any(re.search(r"\b" + re.escape(m) + r"\b", body) for m in modules)
    package = path[:-3].replace("/", ".").rsplit(".", 1)[0]
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                if any(alias.name == m or alias.name.startswith(m + ".") for m in modules):
                    return True
        elif isinstance(node, ast.ImportFrom):
            if node.level:
                parts = package.split(".")
                base = parts[: len(parts) - (node.level - 1)]
                module = ".".join(base + ([node.module] if node.module else []))
            else:
                module = node.module or ""
            for candidate in [module] + [module + "." + alias.name for alias in node.names]:
                if candidate in modules or any(candidate.startswith(m + ".") for m in modules):
                    return True
    return False


def _scoped_calls(node):
    """Calls executed by this function body itself (nested defs, classes and lambdas excluded)."""
    for child in ast.iter_child_nodes(node):
        if isinstance(child, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef, ast.Lambda)):
            continue
        if isinstance(child, ast.Call):
            yield child
        yield from _scoped_calls(child)


def async_loop_findings(paths, tracked, text, depth_cap=8):
    """Lesson 41: async scope -> (helper ->)* asyncio.run / run_until_complete, by AST over the task tree."""
    parsed, scopes, memo = {}, {}, {}

    def tree_of(path):
        if path not in parsed:
            try:
                parsed[path] = ast.parse(text(path))
            except (SyntaxError, ValueError):
                parsed[path] = None
        return parsed[path]

    def module_path(module, level, here):
        if level:
            parts = list(Path(here).parent.parts)
            parts = parts[: len(parts) - (level - 1)] if level > 1 else parts
            parts += module.split(".") if module else []
        else:
            parts = module.split(".")
        rel = "/".join(parts)
        for cand in (rel + ".py", rel + "/__init__.py", "src/" + rel + ".py", "src/" + rel + "/__init__.py"):
            if cand in tracked:
                return cand
        return None

    def scope_of(path):
        if path in scopes:
            return scopes[path]
        funcs, mods, runs, imported = {}, {}, set(), {}
        tree = tree_of(path)
        for node in tree.body if tree is not None else ():
            if isinstance(node, ast.FunctionDef):
                funcs[node.name] = node
            elif isinstance(node, ast.ImportFrom):
                if node.module == "asyncio" and node.level == 0:
                    runs.update(a.asname or a.name for a in node.names if a.name == "run")
                    continue
                target = module_path(node.module or "", node.level, path)
                for a in node.names:
                    sub = module_path((node.module + "." if node.module else "") + a.name, node.level, path)
                    if sub:
                        mods[a.asname or a.name] = sub
                    elif target:
                        imported[a.asname or a.name] = (target, a.name)
            elif isinstance(node, ast.Import):
                for a in node.names:
                    target = module_path(a.name, 0, path)
                    if target and a.asname:
                        mods[a.asname] = target
        scopes[path] = (funcs, mods, runs, imported)
        return scopes[path]

    def resolve(path, name, hops=0):
        funcs, _, _, imported = scope_of(path)
        if name in funcs:
            return path, funcs[name]
        if name in imported and hops < depth_cap:
            target, original = imported[name]
            return resolve(target, original, hops + 1)
        return None

    def callee(path, call):
        f = call.func
        if isinstance(f, ast.Name):
            return resolve(path, f.id)
        if isinstance(f, ast.Attribute) and isinstance(f.value, ast.Name) and f.value.id in scope_of(path)[1]:
            return resolve(scope_of(path)[1][f.value.id], f.attr)
        return None

    def runs_loop(path, call):
        f = call.func
        if isinstance(f, ast.Attribute):
            if f.attr == "run_until_complete":
                return True
            return f.attr == "run" and isinstance(f.value, ast.Name) and f.value.id == "asyncio"
        return isinstance(f, ast.Name) and f.id in scope_of(path)[2]

    def chain(path, fn, depth):
        key = (path, fn.lineno, fn.name)
        if key in memo:
            return memo[key]
        memo[key] = None  # cuts recursion cycles
        found = None
        for call in _scoped_calls(fn):
            if runs_loop(path, call):
                found = [f"{path}:{call.lineno}"]
                break
            target = callee(path, call) if depth < depth_cap else None
            if target is not None:
                sub = chain(target[0], target[1], depth + 1)
                if sub:
                    found = [f"{target[1].name}()"] + sub
                    break
        memo[key] = found
        return found

    findings = []
    for path in paths:
        tree = tree_of(path)
        if tree is None:
            continue
        for scope in ast.walk(tree):
            if not isinstance(scope, ast.AsyncFunctionDef):
                continue
            for call in _scoped_calls(scope):
                if runs_loop(path, call):
                    findings.append(f"{path}:{call.lineno}: async {scope.name} runs a nested event loop directly")
                    continue
                target = callee(path, call)
                sub = chain(target[0], target[1], 1) if target is not None else None
                if sub:
                    findings.append(f"{path}:{call.lineno}: async {scope.name} -> {target[1].name}() -> " + " -> ".join(sub[:-1] + ["loop at " + sub[-1]]))
    return findings


# Lesson 81 (Claude 2026-11-09, CENSUS-S1 controls): a control row is produced by running its subject on an
# input; a literal success word assigned into a results/checks map, or `assert True`, is a control that
# cannot fail. Flags ADDED lines of tracked tests here, and whole files with --check-controls FILE...
PASS_WORDS = {"ok", "pass", "passed", "green", "success"}


def literal_pass_findings(tree, lines, where_prefix, wanted=None):
    found = []
    in_try_body = set()  # a success word on the success path of an attempted operation is an outcome
    for outer in ast.walk(tree):
        if isinstance(outer, ast.Try):
            for stmt in outer.body:
                for inner in ast.walk(stmt):
                    in_try_body.add(id(inner))
    for node in ast.walk(tree):
        if id(node) in in_try_body:
            continue
        line = getattr(node, "lineno", 0)
        if wanted is not None and line not in wanted:
            continue
        if line and "guard-ok:" in lines[line - 1]:
            continue
        if isinstance(node, ast.Assign) and any(isinstance(t, ast.Subscript) for t in node.targets):
            v = node.value
            if isinstance(v, ast.Constant) and isinstance(v.value, str) and v.value.strip().lower() in PASS_WORDS:  # not True: flags are ordinary
                found.append(f"guard (lesson 81): {where_prefix}:{line} assigns a literal pass {v.value!r} to a control row; run the subject and compare its actual output")
        if isinstance(node, ast.Assert) and isinstance(node.test, ast.Constant) and node.test.value:
            found.append(f"guard (lesson 81): {where_prefix}:{line} assert of a constant true value cannot fail")
    return found



# The candidate binds and executes one immutable in-memory helper snapshot per invocation.
# Changing the helper requires a new reviewed candidate pin; the active pregate is untouched.
ORACLE_HELPER_SHA256 = "d01b18e0ecee4e6acccbe1c4fc9aa1d50455c3a6d84be1bb0b880a33160acc58"


def load_oracle_guard():
    helper = Path(__file__).with_name("self_oracle_guard.py")
    data = helper.read_bytes()
    if hashlib.sha256(data).hexdigest() != ORACLE_HELPER_SHA256:
        raise RuntimeError("self-oracle helper identity mismatch before load")
    namespace = {"__name__": "p8_self_oracle_pinned", "__file__": str(helper)}
    exec(compile(data, str(helper), "exec"), namespace)
    return helper, data, namespace


def main():
    helper, helper_bytes, oracle_guard = load_oracle_guard()
    print("SELF-ORACLE-HELPER-SHA256 " + ORACLE_HELPER_SHA256)
    try:
        provider_path, provider_bytes, provider = load_history_provider()
        try:
            return private_history_main(oracle_guard, provider)
        finally:
            provider["validate"]()
            if provider_path.read_bytes() != provider_bytes:
                raise RuntimeError("HOLD historical provider changed")
    finally:
        if helper.read_bytes() != helper_bytes:
            raise RuntimeError("self-oracle helper identity changed during pre-gate")


def _main_with_oracle(oracle_guard):
    if len(sys.argv) > 1 and sys.argv[1] == "--check-controls":  # lesson 81 on untracked producers/controls
        bad = []
        for name in sys.argv[2:]:
            source = open(name, encoding="utf-8").read()
            bad += literal_pass_findings(ast.parse(source), source.splitlines(), name)
        for b in bad:
            print(" -", b)
        print("CONTROLS-CHECK", "RED" if bad else "GREEN", len(bad))
        sys.exit(1 if bad else 0)
    wt = sys.argv[1]
    base = sys.argv[sys.argv.index("--base") + 1] if "--base" in sys.argv else "origin/main"
    failures, notes = [], []
    # 1 clean tree
    status = git(wt, "status", "--porcelain")
    if status.strip():
        failures.append("tree not clean:\n  " + "\n  ".join(status.splitlines()[:10]))
    merge_base = git(wt, "merge-base", base, "HEAD").strip()
    changed = [p for p in git(wt, "diff", "--name-only", "--diff-filter=AMR", merge_base, "HEAD").splitlines() if p]
    tracked = set(git(wt, "ls-files").splitlines())
    py = [p for p in changed if p.endswith(".py") and p in tracked]
    print(f"base {base} merge-base {merge_base[:9]}, HEAD {git(wt, 'rev-parse', '--short=9', 'HEAD').strip()}, {len(changed)} changed files ({len(py)} .py)")

    clean = not status.strip()

    def blob(path):
        """Committed bytes: read from the clean tree (identical to HEAD after step 1), else from git."""
        # Immutable current OID, already screened against every protected alias.
        value = _ACTIVE_SOURCE.body(_ACTIVE_SOURCE.head, path)
        if value is None:
            raise RuntimeError("HOLD missing current source")
        return value

    def text(path):
        return blob(path).decode("utf-8", errors="replace")

    def sha(path):
        return hashlib.sha256(blob(path)).hexdigest()

    def read_guard_module(module):
        relative = module.replace(".", "/")
        for candidate in (relative + ".py", relative + "/__init__.py", "src/" + relative + ".py", "src/" + relative + "/__init__.py"):
            if candidate in tracked:
                return text(candidate)
        return None

    # 2/3 ruff + mypy on changed .py
    if py and "--affected-only" not in sys.argv:
        for args in (["check"], ["format", "--check"]):
            _ACTIVE_SOURCE.current_bytes()
            r = subprocess.run([str(VENV / "ruff.exe"), *args, *py], cwd=wt, capture_output=True, text=True, encoding="utf-8", errors="replace")
            _ACTIVE_SOURCE.current_bytes()
            if r.returncode != 0:
                failures.append(f"ruff {' '.join(args)}:\n  " + "\n  ".join((r.stdout + r.stderr).strip().splitlines()[-15:]))
        if "--no-mypy" not in sys.argv:
            _ACTIVE_SOURCE.current_bytes()
            r = subprocess.run([str(VENV / "python.exe"), "-m", "mypy", "--strict", *py], cwd=wt, capture_output=True, text=True, encoding="utf-8", errors="replace")
            _ACTIVE_SOURCE.current_bytes()
            if r.returncode != 0:
                failures.append("mypy --strict:\n  " + "\n  ".join(r.stdout.strip().splitlines()[-15:]))
    # 4 safe-box MANIFEST (TW1) against committed bytes
    if MANIFEST in tracked:
        rows = {row["path"]: row for row in tomllib.loads(text(MANIFEST))["file"]}
        boxed = {p for p in tracked if (p.startswith(SAFEBOX_TREES) or p in SAFEBOX_SINGLE) and p != MANIFEST and "__pycache__" not in p}
        missing, extra = sorted(boxed - set(rows)), sorted(set(rows) - boxed)
        wrong = {p: sha(p) for p, row in rows.items() if p in tracked and sha(p) != row["sha256"]}
        if missing or extra or wrong:
            failures.append(f"safe-box MANIFEST (TW1): missing rows {missing[:5]}, rows without file {extra[:5]}, wrong sha256 {wrong}")
    def base_bytes(path):
        return _ACTIVE_SOURCE.body(merge_base, path)

    def pin_kind(test_file, ref, path):
        base_test, base_sha = base_bytes(test_file), _ACTIVE_SOURCE.digest(merge_base, path)
        if base_test is None or base_sha is None:
            return "new pin, kind unknown"
        for m in PIN.finditer(base_test.decode("utf-8", errors="replace")):
            if m.group(1) == ref:
                return "file" if m.group(2) == base_sha else "other digest at the merge-base too"
        return "new pin, kind unknown"

    # 5 literal sha256 pins of changed files
    changed_sha = {p: sha(p) for p in changed if p in tracked}
    for f in sorted(p for p in tracked if p.startswith(("tests/", "scripts/")) and p.endswith(".py")):
        body = text(f)
        for m in PIN.finditer(body):
            ref, pinned = m.group(1), m.group(2)
            hits = [p for p in changed_sha if p == ref or p.endswith("/" + ref)]
            for p in hits:
                if changed_sha[p] == pinned:
                    continue
                # A pin is judged as a whole-file sha256 only when its merge-base form was one: the same test file
                # at the merge-base pins this path to exactly the file's merge-base sha256. Other 64-hex pins next to
                # a path (an AST digest such as exec_static LEGACY_SIGNING_AST, 2026-11-08 false positive) are left to
                # their own test; 5b still catches any literal equal to an earlier whole-file sha256.
                kind = pin_kind(f, ref, p)
                if kind == "file":
                    failures.append(f"stale pin in {f}: {ref} pinned {pinned[:12]}..., committed {changed_sha[p][:12]}...")
                else:
                    notes.append(f"pin of {ref} in {f} is not a whole-file sha256 ({kind}); judged by its own test")
    # 5b format-free stale pins: any 64-hex literal that equals the sha256 of an EARLIER version of a changed
    # file (a blob of that path inside merge-base..HEAD) but not its committed version is a stale pin,
    # whatever the syntax (dict, tuple, named constant, product-side _SHA constant).
    raw = git(wt, "log", "--raw", "--no-abbrev", "--format=", f"{merge_base}..HEAD")
    blobs_by_path = {}
    for line in raw.splitlines():
        if not line.startswith(":"):
            continue
        meta, _, path = line.partition(TAB)
        parts = meta.split()
        if len(parts) >= 4 and path in changed_sha:
            for blob_id in (parts[2], parts[3]):
                if set(blob_id) != {"0"}:
                    blobs_by_path.setdefault(path.split(TAB)[-1], set()).add(blob_id)
    for path in changed_sha:
        if path in tracked:
            base_row = _ACTIVE_SOURCE._row(merge_base, path)
            if base_row is not None:
                blobs_by_path.setdefault(path, set()).add(base_row[1])
    all_ids = sorted({b for ids in blobs_by_path.values() for b in ids})
    names_by_oid = {}
    for historical_path, ids in blobs_by_path.items():
        for historical_oid in ids:
            names_by_oid.setdefault(historical_oid, set()).add(historical_path)
    old_sha = _ACTIVE_SOURCE.historical_digests(all_ids, names_by_oid)
    stale_of = {}
    for path, ids in blobs_by_path.items():
        for blob_id in ids:
            digest = old_sha.get(blob_id)
            if digest and digest != changed_sha.get(path):
                stale_of[digest] = path
    current = set(changed_sha.values())
    hex64 = re.compile(r"(?<![0-9a-f])[0-9a-f]{64}(?![0-9a-f])")
    for f in sorted(p for p in tracked if p.endswith((".py", ".toml", ".json")) and not p.startswith(".cache")):
        if f == MANIFEST:
            continue
        for n, line in enumerate(text(f).splitlines(), 1):
            for m in hex64.finditer(line):
                value = m.group(0)
                if value in stale_of and value not in current:
                    failures.append(f"stale pin {f}:{n}: holds an earlier sha256 of {stale_of[value]} ({value[:12]}...), committed is {changed_sha[stale_of[value]][:12]}...")
    # 6 affected tests
    affected = {p for p in changed if p.startswith("tests/") and Path(p).name.startswith("test_")}
    modules = {}
    for p in py:
        if p.startswith("src/"):
            mod = p[4:-3].replace("/", ".").removesuffix(".__init__")
        elif p.startswith(("tests/", "scripts/", "deploy/")):
            mod = p[:-3].replace("/", ".").removesuffix(".__init__")
        else:
            continue
        modules[mod] = p
    if modules:
        for f in sorted(p for p in tracked if p.startswith("tests/") and p.endswith(".py")):
            if imports_any(f, text(f), modules):
                affected.add(f if Path(f).name.startswith("test_") else str(Path(f).parent).replace("\\", "/"))
    if any(p.startswith(("src/", "scripts/", "deploy/")) and p.endswith(".py") for p in changed):
        affected.add("tests/architecture")
    product = [p for p in changed if p.startswith("src/") and p.endswith(".py")]
    if product:
        hardening_text = "".join(text(f) for f in tracked if f.startswith("tests/hardening/") and f.endswith((".py", ".json")))
        if any(p in hardening_text or Path(p).name in hardening_text for p in product):
            affected.add("tests/hardening")
            notes.append("a changed product file is named in tests/hardening: run it (lesson 2)")
    if any(p.startswith(SAFEBOX_TREES) or p in SAFEBOX_SINGLE for p in changed):
        affected.add("tests/safebox/frozen")
    affected = sorted(a for a in affected if not any(a.startswith(b + "/") for b in affected if b != a))
    # 7 async fixture loops (lesson 41) over every tracked test-tree file, committed bytes
    test_files = sorted(p for p in tracked if p.startswith("tests/") and p.endswith(".py"))
    for finding in async_loop_findings(test_files, tracked, text):
        failures.append("async fixture loop (lesson 41): " + finding)

    # 8 golden rule 3 (AUTO-GUARDS-20261109): production clocks, spins and reserved names in ADDED
    # test lines only (old lines stay theirs). A line may opt out with a '# guard-ok: <reason>' comment.
    for f in sorted(p for p in changed if p.startswith("tests/") and p.endswith(".py") and p in tracked):
        added = set()
        for hunk in git(wt, "diff", "-U0", merge_base, "HEAD", "--", f).splitlines():
            if hunk.startswith("@@"):
                spec = hunk.split("+", 1)[1].split(" ", 1)[0]
                first, _, count = spec.partition(",")
                added.update(range(int(first), int(first) + (int(count) if count else 1)))
        if not added:
            continue
        source = text(f)
        lines = source.splitlines()
        try:
            tree = ast.parse(source)
        except SyntaxError as exc:
            failures.append(f"guard: {f} does not parse: {exc}")
            continue
        parents = {}
        for outer in ast.walk(tree):
            for child in ast.iter_child_nodes(outer):
                parents[child] = outer

        def in_loop(node):
            current = parents.get(node)
            while current is not None and not isinstance(current, (ast.FunctionDef, ast.AsyncFunctionDef)):
                if isinstance(current, (ast.While, ast.For, ast.AsyncFor)):
                    return True
                current = parents.get(current)
            return False

        failures.extend(literal_pass_findings(tree, lines, f, added))
        failures.extend(oracle_guard["findings"](source, f, added, read_guard_module))
        for node in ast.walk(tree):
            if not isinstance(node, ast.Call) or getattr(node, "lineno", 0) not in added:
                continue
            if "guard-ok:" in lines[node.lineno - 1]:
                continue
            name = ast.unparse(node.func)
            words = {k.arg: k.value for k in node.keywords if k.arg}
            where = f"{f}:{node.lineno}"
            captured = name == "subprocess.check_output" or any(
                k in words for k in ("capture_output", "stdout", "stderr")
            )
            if name in {"subprocess.run", "subprocess.check_output", "subprocess.call"} and "timeout" in words and captured:
                failures.append(f"guard (lesson 6): {where} {name}(timeout=...) with captured pipes waits forever when a grandchild holds them; use a bounded own-session runner")
            if (name == "asyncio.sleep" and node.args and isinstance(node.args[0], ast.Constant)
                    and node.args[0].value == 0 and in_loop(node)):
                failures.append(f"guard (lesson 5): {where} asyncio.sleep(0) inside a loop spins and starves the waited thread on arm64")
            for key in ("journal_timeout_ms", "busy_timeout_ms", "timeout_ms", "db_timeout_ms"):
                value = words.get(key)
                if isinstance(value, ast.Constant) and value.value == 500:
                    failures.append(f"guard (lesson 1): {where} {key}=500 is the product wait; use FUNCTIONAL_JOURNAL_WAIT_MS")
            if name.endswith("parametrize") and node.args and isinstance(node.args[0], ast.Constant):
                names = [n.strip() for n in str(node.args[0].value).split(",")]
                if "request" in names:
                    failures.append(f"guard: {where} parametrize name 'request' is reserved by pytest")
    for n in notes:
        print("note:", n)
    if failures:
        print("PREGATE RED:")
        for f in failures:
            print(" -", f)
        sys.exit(1)
    print("PREGATE-AFFECTED " + json.dumps(affected))
    print(f"PREGATE GREEN (static). Now run the focused leg on the {len(affected)} affected paths, GREEN before any full gate:")
    print("  (from a DEDICATED DETACHED worktree: git worktree add --detach <path> <sha>; lesson 73)")
    print("  C:/Python314/python.exe -I _wf/claude-85437152/run_with_receipt.py <detached-worktree> PRE-<label> pytest --leg A --label PRE-<label> -- " + " ".join(affected))


if __name__ == "__main__":
    main()
