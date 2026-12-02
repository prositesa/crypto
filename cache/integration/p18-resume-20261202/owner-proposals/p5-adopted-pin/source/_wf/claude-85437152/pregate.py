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
imports, module aliases, re-exports; transitive), AST only, no imports or Docker; 8 ADDED test lines: golden
rule 3 guards, lesson 81 and the self-oracle guard (self_oracle_guard.py, sha256-pinned; since
LEGENDARY-HOME-ROUTER-20261120 its 'unpinned subject constant' finding covers only financial values and hard
limits); 9 no new self-tamper fence (P0-NO-NEW-FENCE-GUARD, SIMPLIFY-SELF-TAMPER-FENCES-20261119): fence_guard.py
(sha256-pinned, git objects only) is RED on a net-new fence token; its SHIM-UNTIL-S17 count is printed.
8a known strict Python projection hazards in ADDED src/tests spans are checked by the pinned
strict_projection_guard.py over the same source/diff inventory. 8c host-clock reads and sleeps (leg B's CLK
tripwire scanner, loaded from the committed tests/architecture/rules with tests.conftest stubbed, AST only)
in ADDED lines of changed tests/ files, with no opt-out (leg B scans tests/ with no exemption). 8d text
encoding (leg B's ENC tripwire scanner, loaded the same way) in ADDED lines of every changed .py file under
src/, tests/, scripts/ and tools/, with no opt-out (leg B scans all of them with no exemption).
A bootstrap*.toml is never read, hashed or opened: the name is compared before any path is built, and the
clean-tree status excludes it by pathspec. Git runs with GIT_OPTIONAL_LOCKS=0 (lesson 79: no index refresh).
Exit 0 only when 1-5 and 7-9 pass; it then prints the focused legs (LEGENDARY-HOME-ROUTER-20261120): leg B on
the affected tests, and leg A only on the tests reached from changed .py files whose ADDED lines touch text or
file I/O (run each with _wf/claude-85437152/run_with_receipt.py); they must be GREEN before the full gate.
"""
import ast, hashlib, json, os, re, shutil, subprocess, sys, tempfile, tomllib, types
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8", errors="replace")
VENV = Path("C:/Users/NSDAA/CRYPTO/.venv/Scripts")
SAFEBOX_TREES = ("src/trader_safebox/", "tests/safebox/", "tests/invariants/")
SAFEBOX_SINGLE = ("deps/locks/safebox.lock",)
MANIFEST = "src/trader_safebox/data/MANIFEST.toml"
NL, TAB = chr(10), chr(9)
PIN = re.compile(r"""["']([\w./-]+\.(?:py|toml|json|lock|txt|sh|cfg|ini|md|yaml|yml))["']\s*[:,]\s*\(?\s*["']([0-9a-f]{64})["']""")
# Hard rule: a bootstrap*.toml is never read, hashed or opened; the NAME is compared before any path is built.
PROTECTED_NAME = re.compile(r"(?:^|/)bootstrap[^/]*\.toml$")
STATUS_PATHSPEC = (".", ":(exclude,glob)**/bootstrap*.toml")
# The reviewed incident disposer loads the ORIGINAL archived code, not current checkout code.
# This is a closed classification of two external-artifact inputs, never a general pin waiver.
# Source review20675b98/actual-join25823faa verified archivee4bf5954 and these81dd Git objects.
ARCHIVED_PIN_CONSUMER = "scripts/linux_cli_incident_retire.py"
ARCHIVED_PIN_CONSUMER_SHA = "314032b2d0664a188e83effa53edf184a1a943ef3909fa13629b7167ad4cf157"
ARCHIVED_PIN_HEAD = "81dd5fdb01092ad4d593bc51253680e5f6a1044a"
ARCHIVED_ORIGINAL_PINS = {
    "scripts/linux_gate.py": "80573aaa89a60cacfce724b81ab51e5bfd2367a131a0a85aaadfe106753aae8f",
    "scripts/linux_cli_install_control.py": "8bcc23e84254dc8ec82252cec7c1c57bc3116045b241ef791e6382f8aa07c94a",
}
# LEGENDARY-HOME-ROUTER-20261120 (1): leg A keeps only an encoding/file-I/O subset, so a focused leg A is
# printed only when an ADDED line of a changed .py file touches text or file I/O.
TEXT_IO = re.compile(
    r"\bopen\(|\.(?:read_text|write_text|read_bytes|write_bytes|decode|encode|reconfigure)\("
    r"|\b(?:encoding|errors|newline)\s*=|\btext\s*=\s*True|universal_newlines|\blocale\b|getpreferredencoding"
    r"|getfilesystemencoding|\bfs(?:en|de)code\b|TextIOWrapper|PYTHONUTF8|PYTHONIOENCODING|\bLC_ALL\b|\bLANG\b"
)


def git(wt, *args, binary=False):
    r = subprocess.run(["git", "-C", wt, *args], capture_output=True, check=True, env={**os.environ, "GIT_OPTIONAL_LOCKS": "0"})
    return r.stdout if binary else r.stdout.decode("utf-8", errors="replace")


def archived_original_pin(consumer, raw, target, literal):
    """Only exact reviewed bytes may name their two immutable archived input hashes."""
    return (
        consumer == ARCHIVED_PIN_CONSUMER
        and ARCHIVED_ORIGINAL_PINS.get(target) == literal
        and hashlib.sha256(raw).hexdigest() == ARCHIVED_PIN_CONSUMER_SHA
    )


def verified_archived_originals(read_original):
    """Verify both historical Git objects once per job; any missing/changed input is RED."""
    try:
        return all(
            hashlib.sha256(read_original(path)).hexdigest() == expected
            for path, expected in ARCHIVED_ORIGINAL_PINS.items()
        )
    except (OSError, subprocess.CalledProcessError):
        return False


# Line numbers identify exact JSON fields within this byte-identical, published P5 record.
# A missing leaf name means the recorded production path is the leaf key.
P5_PUBLICATION_HEAD = "62d262d470a7387896c45f2132e5ab33a9e0123b"
P5_LEDGER_SHA = "ce6595ab96d97576c86e869a402f28d11edf8b1433e72fd61eaf7d15a60e21b1"
P5_LEDGER_FIELDS = (
    (984, ("current_open_position_cash_recovery", "source_sha256"), "src/trader/sys/service/paper_recovery.py", None),
    (1007, ("current_open_position_cash_recovery",), "src/trader/sys/service/paper_recovery.py", "current_product_sha256"),
    (1170, ("current_closure_result", "h5_anchor_correction"), "src/trader/execution/protection.py", "target_source_unchanged"),
    (1604, ("current_time_calibration", "static", "source_sha256"), "src/trader/risk/engine.py", None),
    (1606, ("current_time_calibration", "static", "source_sha256"), "src/trader/sys/service/paper_execution.py", None),
    (1612, ("current_time_calibration", "static", "source_sha256"), "tests/unit/service/test_paper_runtime.py", None),
    (1642, ("current_time_calibration", "source_review", "product_and_test_hashes"), "src/trader/risk/engine.py", None),
    (1644, ("current_time_calibration", "source_review", "product_and_test_hashes"), "src/trader/sys/service/paper_execution.py", None),
    (1680, ("current_protection_default_upgrade", "source_sha256"), "src/trader/config/keys.py", None),
    (1681, ("current_protection_default_upgrade", "source_sha256"), "src/trader/sys/service/paper_protection_records.py", None),
    (1682, ("current_protection_default_upgrade", "source_sha256"), "src/trader/sys/service/paper_protection.py", None),
    (1684, ("current_protection_default_upgrade", "source_sha256"), "src/trader/sys/service/paper_financial_source.py", None),
    (2002, ("current_test_contract_repair", "source_sha256"), "tests/unit/service/test_default_paper_execution.py", None),
    (2101, ("current_native_posttrain_diagnostics", "debt_read_scope_repair"), "src/trader/store/repos/paper.py", "sha256"),
    (2174, ("current_final_acceptance",), "scripts/linux_gate.py", "runner_sha256"),
)
P5_PHASE_EXIT_SHA = "d5538a673bc6d766d8e7cca7d2a80d5de599b7b72c157d7c9fca19b5f751a2c9"
P5_HISTORICAL_CONSUMERS = {
    "docs/evidence/phase-5/exit-evidence.json": (P5_LEDGER_SHA, "product_head", P5_LEDGER_FIELDS),
    "docs/evidence/phase-5/phase-exit.json": (
        P5_PHASE_EXIT_SHA, "accepted_head",
        ((7, (), "scripts/linux_gate.py", "runner_sha256"),),
    ),
}


def verified_p5_ledger_pins(consumer, raw, read_object):
    """Verify only the two byte-identical published closure consumers and their exact fields."""
    selected = P5_HISTORICAL_CONSUMERS.get(consumer)
    if selected is None:
        return {}
    raw_sha, product_key, recorded_fields = selected
    if hashlib.sha256(raw).hexdigest() != raw_sha:
        return {}
    try:
        if read_object(P5_PUBLICATION_HEAD, consumer) != raw:
            return {}
        record = json.loads(raw)
        product = record[product_key]
        lines = raw.decode("utf-8").splitlines()
        original_hashes = {}
        pins = {}
        for line_number, fields, target, leaf in recorded_fields:
            node = record
            for field in fields:
                node = node[field]
            key = target if leaf is None else leaf
            value = node[key]
            if target not in original_hashes:
                original_hashes[target] = hashlib.sha256(read_object(product, target)).hexdigest()
            if value != original_hashes[target] or f'"{key}": "{value}"' not in lines[line_number - 1]:
                return {}
            pins[line_number, target] = value
        pins.update(verified_p5_historical_extras(consumer, raw, read_object))
        return pins
    except (OSError, subprocess.CalledProcessError, KeyError, IndexError, TypeError, ValueError):
        return {}


def verified_p5_adopted_sources(adoption, read_object):
    """Check the original adoption row's head/path/blob/digest tuples, never current pins."""
    pins = {}
    try:
        for row in adoption["exact_adopted_files"]:
            target = row["path"]
            if PROTECTED_NAME.search(target) or target in pins:
                return {}
            original = read_object(adoption["source_head"], target)
            header = f"blob {len(original)}\0".encode("ascii")
            blob = hashlib.sha1(header + original, usedforsecurity=False).hexdigest()
            value = row["source_sha256"]
            if blob != row["source_blob"] or hashlib.sha256(original).hexdigest() != value:
                return {}
            pins[target] = value
        return pins
    except (OSError, subprocess.CalledProcessError, KeyError, TypeError, ValueError):
        return {}


def verified_p5_historical_extras(consumer, raw, read_object):
    """Classify only structurally bound fields of the exact published P5 consumers."""
    try:
        if consumer not in P5_HISTORICAL_CONSUMERS:
            return {}
        own_sha = P5_HISTORICAL_CONSUMERS[consumer][0]
        if hashlib.sha256(raw).hexdigest() != own_sha or read_object(P5_PUBLICATION_HEAD, consumer) != raw:
            return {}
        ledger_path = "docs/evidence/phase-5/exit-evidence.json"
        exit_path = "docs/evidence/phase-5/phase-exit.json"
        records = {}
        for path in (ledger_path, exit_path):
            data = raw if path == consumer else read_object(P5_PUBLICATION_HEAD, path)
            if hashlib.sha256(data).hexdigest() != P5_HISTORICAL_CONSUMERS[path][0]:
                return {}
            records[path] = json.loads(data)
        ledger, phase = records[ledger_path], records[exit_path]
        acceptance = ledger["current_final_acceptance"]
        head, tree = acceptance["qualified_head"], acceptance["qualified_tree"]
        if (head != ledger["product_head"] or head != phase["accepted_head"]
                or tree != phase["accepted_tree"]):
            return {}
        text = raw.decode("utf-8")
        output = {}

        def unique_line(key, value):
            pattern = re.escape(json.dumps(key)) + r"[ \t]*:[ \t]*" + re.escape(json.dumps(value))
            matches = list(re.finditer(pattern, text))
            if len(matches) != 1:
                raise ValueError("historical scalar is not structurally unique")
            return text.count("\n", 0, matches[0].start()) + 1

        def add_unique(key, value, target):
            output[unique_line(key, value), target] = value

        if consumer == ledger_path:
            adoption = ledger["current_closure_result"]["approved_anyio188_adoption"]
            adopted = verified_p5_adopted_sources(adoption, read_object)
            if len(adopted) != len(adoption["exact_adopted_files"]):
                return {}
            for target, value in adopted.items():
                add_unique("source_sha256", value, target)
            repair = ledger["final_workflow"]["measured_passive_stop_repair"]
            repair_head = repair["affected_x86"]["head"]
            for target in ("src/trader/sys/service/execution_bootstrap.py",
                           "tests/unit/service/test_default_paper_bootstrap.py"):
                value = repair["current_source_sha256"][target]
                if hashlib.sha256(read_object(repair_head, target)).hexdigest() != value:
                    return {}
                add_unique(target, value, target)
            repair = ledger["current_test_contract_repair"]
            correction = repair["report_schema_correction"]
            target = "tests/unit/config/test_posture_and_phase_gate.py"
            value = repair["source_sha256"][target]
            if (value != correction["after_sha256"]
                    or hashlib.sha256(read_object(correction["runtime"]["head"], target)).hexdigest() != value):
                return {}
            add_unique(target, value, target)
            add_unique("after_sha256", value, target)

        # The same original head/tree/path/digest appears independently in both
        # closure consumers. Validate Git bytes and each selected JSON pointer;
        # the path+sha pair itself must occur exactly as often as the selected fields.
        references = acceptance["references"]
        phase_refs = phase["evidence"]
        for key, target in (("baseline_exit-evidence.json", ledger_path),
                            ("baseline_report.md", "docs/evidence/phase-5/report.md")):
            ref = references[key]
            if ref != phase_refs[key] or ref["head"] != head or ref["tree"] != tree:
                return {}
            original = read_object(head, target)
            value, path = ref["sha256"], ref["path"]
            if hashlib.sha256(original).hexdigest() != value:
                return {}
            selected = [ref]
            if consumer == ledger_path and target == ledger_path:
                original_ledger = json.loads(original)
                for row in acceptance["row_evidence"].values():
                    for item in row["retained_references"]:
                        if item.get("path") != path or item.get("sha256") != value:
                            continue
                        pointer = item["json_pointer"]
                        if not isinstance(pointer, str) or not pointer.startswith("/"):
                            return {}
                        node = original_ledger
                        for part in pointer[1:].split("/"):
                            if re.search(r"~(?![01])", part):
                                return {}
                            part = part.replace("~1", "/").replace("~0", "~")
                            node = node[int(part)] if isinstance(node, list) else node[part]
                        selected.append(item)
            pattern = (r"(?m)^[ \t]*" + re.escape(json.dumps("path")) + r"[ \t]*:[ \t]*"
                       + re.escape(json.dumps(path)) + r"[ \t]*,\r?\n[ \t]*"
                       + re.escape(json.dumps("sha256")) + r"[ \t]*:[ \t]*"
                       + re.escape(json.dumps(value)))
            matches = list(re.finditer(pattern, text))
            if len(matches) != len(selected):
                return {}
            for match in matches:
                line = text.count("\n", 0, match.end()) + 1
                output[line, target] = value

        if consumer == ledger_path:
            # This diagnostic used temporary fixture bytes. Verify the recorded
            # before blob separately from the repaired blob in the closed product.
            target = "tests/architecture/test_venue_static.py"
            try:
                venue = ledger["final_workflow"]["measured_venue_fixture_delta"]
                repair = venue["repair"]
                before_head = repair["head"]
                value = venue["current_source_sha256"]
                if (venue["path"] == target
                        and venue["before_source"] == f"{before_head}:{target}"
                        and value == repair["candidate_sha256"]
                        and hashlib.sha256(read_object(before_head, target)).hexdigest()
                        == "98d0f8f3b96de1f9173f54ad5d92e3ddfbc4e44599e64ea9170e2277d078656a"
                        and hashlib.sha256(read_object(head, target)).hexdigest() == value):
                    output.update({
                        (unique_line("current_source_sha256", value), target): value,
                        (unique_line("candidate_sha256", value), target): value,
                    })
            except (OSError, subprocess.CalledProcessError, KeyError, TypeError, ValueError):
                # Any venue-specific failure leaves prior verified fields intact.
                pass
        return output
    except (OSError, subprocess.CalledProcessError, KeyError, IndexError, TypeError, ValueError):
        return {}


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
ORACLE_HELPER_SHA256 = "cb734ec1169c731463cdf291c58d0fce4ca9cee0738e442a89beaabbe290f41b"
# Step 9 (P0-NO-NEW-FENCE-GUARD): the reviewed fence_guard.py; a changed tool needs a new pin here.
FENCE_GUARD_SHA256 = "ec664c098a99c70d4c96edbe9ac60fde8a901b16fd335ea94dd0482adfd0a538"


def load_oracle_guard():
    helper = Path(__file__).with_name("self_oracle_guard.py")
    data = helper.read_bytes()
    if hashlib.sha256(data).hexdigest() != ORACLE_HELPER_SHA256:
        raise RuntimeError("self-oracle helper identity mismatch before load")
    namespace = {"__name__": "p8_self_oracle_pinned", "__file__": str(helper)}
    exec(compile(data, str(helper), "exec"), namespace)
    return helper, data, namespace


def run_fence_guard(wt, base):
    """Step 9: fence_guard.py over the committed trees. Returns (verdict line, NET-NEW rows, error or None)."""
    tool = Path(__file__).with_name("fence_guard.py")
    if hashlib.sha256(tool.read_bytes()).hexdigest() != FENCE_GUARD_SHA256:
        return "", [], "fence_guard.py identity mismatch before run"
    r = subprocess.run([sys.executable, "-I", str(tool), wt, "--base", base], capture_output=True, text=True, encoding="utf-8", errors="replace")
    if hashlib.sha256(tool.read_bytes()).hexdigest() != FENCE_GUARD_SHA256:
        return "", [], "fence_guard.py identity changed during run"
    lines = r.stdout.strip().splitlines()
    verdict = lines[-1].strip() if lines else ""
    expected = {0: "FENCE-GUARD GREEN ", 1: "FENCE-GUARD RED "}.get(r.returncode)
    if expected is None or not verdict.startswith(expected):
        return verdict, [], f"exit {r.returncode}: " + " | ".join((r.stdout + r.stderr).strip().splitlines()[-5:])
    return verdict, [line.strip() for line in lines if line.startswith(" - NET-NEW")], None


PROJECTION_HELPER_SHA256 = "88a43925104dd7a1b6b1494a8f3afded66164623f836db9a13348ab82a6a6210"


def load_projection_guard():
    """Bind the reviewed workflow module once per job, without importing product code."""
    helper = Path(__file__).with_name("strict_projection_guard.py")
    raw = helper.read_bytes()
    if hashlib.sha256(raw).hexdigest() != PROJECTION_HELPER_SHA256:
        raise RuntimeError("strict projection helper differs from its reviewed bytes")
    module = types.ModuleType("_pregate_strict_projection_guard")
    module.__file__ = str(helper)
    sys.modules[module.__name__] = module
    exec(compile(raw, str(helper), "exec"), module.__dict__)
    return module


RULES_DIR = "tests/architecture/rules/"
# 8c/8d: the leg-B tripwire scanners the pre-gate runs itself: {rule module: scanner function}.
RULE_SCANNERS = {"clock": "scan_host_clock", "encoding": "scan_encodings"}
# The tripwire's ALL_CODE roots (tests/architecture/rules/sources.py CODE_ROOTS and _PRUNED_PARTS).
CODE_ROOTS = ("src/", "tests/", "scripts/", "tools/")
PRUNED_PARTS = frozenset({"__pycache__", ".venv", ".cache", "_wf"})


def load_rule_scanners(wt, tracked, text):
    """The leg-B tripwire scanners named in RULE_SCANNERS (CLK: test_no_host_clock_read_outside_the_
    clock_module; ENC: test_every_text_open_and_decode_names_utf8) from the committed tree, AST only:
    tests.conftest is replaced by a stub holding PROJECT_ROOT, so no test or product module is imported.
    A scanner whose rule file is absent (an old base) maps to None."""
    found = dict.fromkeys(RULE_SCANNERS)
    if RULES_DIR + "sources.py" not in tracked:
        return found
    rules = [rule for rule in RULE_SCANNERS if RULES_DIR + rule + ".py" in tracked]
    names = ("tests", "tests.conftest", "tests.architecture", "tests.architecture.rules",
             "tests.architecture.rules.sources", *("tests.architecture.rules." + rule for rule in rules))
    saved = {name: sys.modules.get(name) for name in names}
    try:
        for package in ("tests", "tests.architecture", "tests.architecture.rules"):
            stub = types.ModuleType(package)
            stub.__path__ = []
            sys.modules[package] = stub
        conftest = types.ModuleType("tests.conftest")
        conftest.PROJECT_ROOT = Path(wt)
        sys.modules["tests.conftest"] = conftest
        for path in (RULES_DIR + "sources.py", *(RULES_DIR + rule + ".py" for rule in rules)):
            name = path[:-3].replace("/", ".")
            module = types.ModuleType(name)
            module.__file__ = str(Path(wt) / path)
            sys.modules[name] = module
            exec(compile(text(path), path, "exec"), module.__dict__)
        for rule in rules:
            found[rule] = getattr(sys.modules["tests.architecture.rules." + rule], RULE_SCANNERS[rule])
        return found
    finally:
        for name, module in saved.items():
            if module is None:
                sys.modules.pop(name, None)
            else:
                sys.modules[name] = module


def changed_python_lines(diff):
    """Reuse one original diff for added-line spans and unchanged I/O classification."""
    added, io_files = {}, set()
    current, destination = None, None
    in_header = False
    for line in diff.splitlines():
        if line.startswith("diff --git "):
            current, destination = None, None
            in_header = True
        elif in_header and line.startswith("+++ "):
            current = line[6:] if line.startswith("+++ b/") else None
            path = line[4:]
            if path.startswith('"'):
                # Git C-quotes names containing whitespace/control/non-ASCII bytes.
                quoted = path
                path = ast.literal_eval(quoted)
                if not isinstance(path, str):
                    raise RuntimeError("invalid changed-path header")
                if quoted.isascii():
                    path = path.encode("latin-1").decode("utf-8", "surrogateescape")
            destination = path[2:] if path.startswith("b/") else None
            if destination is not None:
                added.setdefault(destination, set())
        elif line.startswith("@@") and destination is not None:
            in_header = False
            spec = line.split("+", 1)[1].split(" ", 1)[0]
            first, _, count = spec.partition(",")
            added[destination].update(range(int(first), int(first) + (int(count) if count else 1)))
        elif line.startswith("+") and current and TEXT_IO.search(line):
            io_files.add(current)
    return added, io_files


def strict_projection_findings(paths, added_lines, text, guard):
    """Apply the finite guard only to changed public source/test spans already fetched."""
    failures = []
    for path in sorted(paths):
        added = added_lines.get(path, set())
        if not added or not path.startswith(("src/", "tests/")):
            continue
        try:
            failures.extend(str(finding) for finding in guard.check_source(text(path), path, changed_lines=added))
        except SyntaxError as error:
            failures.append(f"guard: {path} does not parse: {error}")
    return failures


def main():
    helper, helper_bytes, oracle_guard = load_oracle_guard()
    projection_guard = load_projection_guard()
    print("STRICT-PROJECTION-HELPER-SHA256 " + PROJECTION_HELPER_SHA256)
    print("SELF-ORACLE-HELPER-SHA256 " + ORACLE_HELPER_SHA256)
    try:
        return _main_with_oracle(oracle_guard, projection_guard)
    finally:
        if helper.read_bytes() != helper_bytes:
            raise RuntimeError("self-oracle helper identity changed during pre-gate")


def runtime_storage_field_findings(read):
    """Static producer/consumer compatibility, never a runtime authenticity check."""
    producer = "src/trader/sys/service/paper_runtime.py"
    tree = ast.parse(read(producer))
    runtime = next(node for node in tree.body if isinstance(node, ast.ClassDef) and node.name == "NativePaperRuntime")
    declared = {node.attr for node in ast.walk(runtime)
                if isinstance(node, ast.Attribute) and isinstance(node.ctx, ast.Store)
                and isinstance(node.value, ast.Name) and node.value.id == "self"}
    findings = []
    for name in ("src/trader/risk/paper_prepared.py", "src/trader/risk/native_paper.py",
                 "src/trader/sys/service/paper_financial_source.py"):
        for node in ast.walk(ast.parse(read(name))):
            key = None
            if (isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute)
                    and node.func.attr == "get" and isinstance(node.func.value, ast.Name)
                    and node.func.value.id == "storage" and node.args):
                key = node.args[0]
            elif (isinstance(node, ast.Subscript) and isinstance(node.value, ast.Name)
                    and node.value.id == "storage"):
                key = node.slice
            if (isinstance(key, ast.Constant) and isinstance(key.value, str)
                    and key.value.startswith("_") and key.value not in declared):
                findings.append(f"runtime field contract: {name}:{node.lineno} reads {key.value}, which NativePaperRuntime never declares")
    return findings


def _main_with_oracle(oracle_guard, projection_guard):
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
    status = git(wt, "status", "--porcelain", "--", *STATUS_PATHSPEC)
    if status.strip():
        failures.append("tree not clean:\n  " + "\n  ".join(status.splitlines()[:10]))
    merge_base = git(wt, "merge-base", base, "HEAD").strip()
    changed = [p for p in git(wt, "diff", "--name-only", "--diff-filter=AMR", merge_base, "HEAD").splitlines() if p]
    tracked = set(git(wt, "ls-files").splitlines())
    py = [p for p in changed if p.endswith(".py") and p in tracked]
    print(f"base {base} merge-base {merge_base[:9]}, HEAD {git(wt, 'rev-parse', '--short=9', 'HEAD').strip()}, {len(changed)} changed files ({len(py)} .py)")

    clean = not status.strip()
    committed_blobs = {}

    def blob(path):
        """Committed bytes: read from the clean tree (identical to HEAD after step 1), else from git."""
        if PROTECTED_NAME.search(path):
            raise RuntimeError(f"protected name {path} is never read")
        if path not in committed_blobs:
            committed_blobs[path] = ((Path(wt) / path).read_bytes() if clean else
                                     git(wt, "show", f"HEAD:{path}", binary=True))
        return committed_blobs[path]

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

    # META: removed Runtime fields caused repeated real bootstrap/admission failures.
    runtime_contract_paths = {"src/trader/sys/service/paper_runtime.py", "src/trader/risk/paper_prepared.py",
                              "src/trader/risk/native_paper.py", "src/trader/sys/service/paper_financial_source.py"}
    if runtime_contract_paths.intersection(changed):
        failures.extend(runtime_storage_field_findings(text))
    # 2/3 ruff + mypy on changed .py
    if py and "--affected-only" not in sys.argv:
        for args in (["check", "--no-cache"], ["format", "--check", "--no-cache"]):
            r = subprocess.run([str(VENV / "ruff.exe"), *args, *py], cwd=wt, capture_output=True, text=True, encoding="utf-8", errors="replace")
            if r.returncode != 0:
                failures.append(f"ruff {' '.join(args)}:\n  " + "\n  ".join((r.stdout + r.stderr).strip().splitlines()[-15:]))
        if "--no-mypy" not in sys.argv:
            # Fresh isolated canonical cache: compiled tools cannot create .cache beneath
            # app-owned worktrees (measured WinError5, AUTOSTART20261123). Never reuse state.
            cache_root = Path("C:/Users/NSDAA/CRYPTO/.cache/integration/pregate-cache").resolve()
            cache_root.mkdir(parents=True, exist_ok=True)
            fresh = Path(tempfile.mkdtemp(prefix="mypy-pregate-", dir=cache_root)).resolve()
            # Validate the actual absolute cleanup target before recursive removal on Windows.
            if fresh.parent != cache_root or not fresh.name.startswith("mypy-pregate-"):
                failures.append(f"mypy --strict: unexpected temporary cache path {fresh}")
            else:
                try:
                    r = subprocess.run([str(VENV / "python.exe"), "-m", "mypy", "--strict", "--show-traceback", "--cache-dir", str(fresh), *py], cwd=wt, capture_output=True, text=True, encoding="utf-8", errors="replace")
                    reports = Path("C:/Users/NSDAA/CRYPTO/.cache/integration/pregate-reports")
                    reports.mkdir(parents=True, exist_ok=True)
                    report = Path(tempfile.mkdtemp(prefix="mypy-" + git(wt, "rev-parse", "--short=10", "HEAD").strip() + "-", dir=reports))
                    (report / "stdout.txt").write_text(r.stdout, encoding="utf-8")
                    (report / "stderr.txt").write_text(r.stderr, encoding="utf-8")
                    (report / "source.json").write_text(json.dumps({"head": git(wt, "rev-parse", "HEAD").strip(), "base": base, "merge_base": merge_base, "files": py, "exit": r.returncode, "grade": "STATIC_MYPY_REPORT"}, indent=2), encoding="utf-8")
                    print("MYPY-COMPLETE-REPORT " + str(report))
                    if r.returncode != 0:
                        failures.append("mypy --strict:\n  " + "\n  ".join((r.stdout + r.stderr).strip().splitlines()[-30:]))
                finally:
                    try:
                        shutil.rmtree(fresh)
                    except OSError as error:
                        failures.append(f"mypy --strict: owned cache cleanup failed {fresh}: {error}")
    # 4 safe-box MANIFEST (TW1) against committed bytes
    if MANIFEST in tracked:
        rows = {row["path"]: row for row in tomllib.loads(text(MANIFEST))["file"]}
        boxed = {p for p in tracked if (p.startswith(SAFEBOX_TREES) or p in SAFEBOX_SINGLE) and p != MANIFEST and "__pycache__" not in p}
        missing, extra = sorted(boxed - set(rows)), sorted(set(rows) - boxed)
        wrong = {p: sha(p) for p, row in rows.items() if p in tracked and sha(p) != row["sha256"]}
        if missing or extra or wrong:
            failures.append(f"safe-box MANIFEST (TW1): missing rows {missing[:5]}, rows without file {extra[:5]}, wrong sha256 {wrong}")
    def base_bytes(path):
        r = subprocess.run(["git", "-C", wt, "show", f"{merge_base}:{path}"], capture_output=True)
        return r.stdout if r.returncode == 0 else None

    def pin_kind(test_file, ref, path):
        base_test, base_file = base_bytes(test_file), base_bytes(path)
        if base_test is None or base_file is None:
            return "new pin, kind unknown"
        base_sha = hashlib.sha256(base_file).hexdigest()
        for m in PIN.finditer(base_test.decode("utf-8", errors="replace")):
            if m.group(1) == ref:
                return "file" if m.group(2) == base_sha else "other digest at the merge-base too"
        return "new pin, kind unknown"

    # 5 literal sha256 pins of changed files
    changed_sha = {p: sha(p) for p in changed if p in tracked and not PROTECTED_NAME.search(p)}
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
            mb = subprocess.run(["git", "-C", wt, "rev-parse", f"{merge_base}:{path}"], capture_output=True, text=True)
            if mb.returncode == 0:
                blobs_by_path.setdefault(path, set()).add(mb.stdout.strip())
    all_ids = sorted({b for ids in blobs_by_path.values() for b in ids})
    old_sha = {}
    if all_ids:
        cat = subprocess.run(["git", "-C", wt, "cat-file", "--batch"], input=(NL.join(all_ids) + NL).encode(), capture_output=True, check=True).stdout
        pos = 0
        for blob_id in all_ids:
            header_end = cat.index(NL.encode(), pos)
            size = int(cat[pos:header_end].split()[2])
            body = cat[header_end + 1: header_end + 1 + size]
            pos = header_end + 1 + size + 1
            old_sha[blob_id] = hashlib.sha256(body).hexdigest()
    stale_of = {}
    for path, ids in blobs_by_path.items():
        for blob_id in ids:
            digest = old_sha.get(blob_id)
            if digest and digest != changed_sha.get(path):
                stale_of[digest] = path
    current = set(changed_sha.values())
    hex64 = re.compile(r"(?<![0-9a-f])[0-9a-f]{64}(?![0-9a-f])")
    archived_valid = None
    for f in sorted(p for p in tracked if p.endswith((".py", ".toml", ".json")) and not p.startswith(".cache") and not PROTECTED_NAME.search(p)):
        if f == MANIFEST:
            continue
        raw = blob(f)
        p5_ledger_pins = None
        for n, line in enumerate(raw.decode("utf-8", errors="replace").splitlines(), 1):
            for m in hex64.finditer(line):
                value = m.group(0)
                if value in stale_of and value not in current:
                    if archived_original_pin(f, raw, stale_of[value], value):
                        if archived_valid is None:
                            archived_valid = verified_archived_originals(
                                lambda path: git(wt, "show", f"{ARCHIVED_PIN_HEAD}:{path}", binary=True)
                            )
                        if archived_valid:
                            notes.append(f"ARCHIVED_ORIGINAL_INPUT {f}:{n}: {stale_of[value]} at {ARCHIVED_PIN_HEAD} sha256={value}; exact reviewed consumer, not a current-file pin")
                            continue
                    if f in P5_HISTORICAL_CONSUMERS:
                        if p5_ledger_pins is None:
                            p5_ledger_pins = verified_p5_ledger_pins(
                                f, raw, lambda head, path: git(wt, "show", f"{head}:{path}", binary=True)
                            )
                        if p5_ledger_pins.get((n, stale_of[value])) == value:
                            notes.append(f"CLOSED_P5_EVIDENCE {f}:{n}: {stale_of[value]} sha256={value} verified against the published P5 record and referenced Git bytes")
                            continue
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
    # 6b focused leg A (LEGENDARY-HOME-ROUTER-20261120): only for changed .py files whose ADDED lines touch
    # text/file I/O, and only on the tests that reach them (the changed test itself or an importer).
    added_lines, io_files = {}, set()
    if py:
        added_lines, io_files = changed_python_lines(
            git(wt, "diff", "-U0", "--no-color", merge_base, "HEAD", "--", "*.py")
        )
    failures.extend(strict_projection_findings(py, added_lines, text, projection_guard))
    io_files = sorted(io_files & set(py))
    io_modules = {m: p for m, p in modules.items() if p in io_files}
    leg_a = {p for p in io_files if p.startswith("tests/") and Path(p).name.startswith("test_")}
    if modules:
        for f in sorted(p for p in tracked if p.startswith("tests/") and p.endswith(".py")):
            body = text(f)
            if imports_any(f, body, modules):
                target = f if Path(f).name.startswith("test_") else str(Path(f).parent).replace("\\", "/")
                affected.add(target)
                if io_modules and imports_any(f, body, io_modules):
                    leg_a.add(target)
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
    # The existing browser profile test reads these two non-Python inputs as files.
    browser_inputs = sorted({"scripts/linux-browser-runner.Dockerfile", "deps/profiles/portal-browser-amd64.json"}.intersection(changed))
    browser_test = "tests/unit/scaffold/test_linux_browser_profile.py"
    if browser_inputs and browser_test not in tracked:
        failures.append("changed browser support input requires the tracked profile test: " + browser_test)
    elif browser_inputs:
        affected.add(browser_test)
        leg_a.add(browser_test)
        io_files.extend(browser_inputs)
    affected = sorted(a for a in affected if not any(a.startswith(b + "/") for b in affected if b != a))
    leg_a = sorted(a for a in leg_a if not any(a.startswith(b + "/") for b in leg_a if b != a))
    # 7 async fixture loops (lesson 41) over every tracked test-tree file, committed bytes
    test_files = sorted(p for p in tracked if p.startswith("tests/") and p.endswith(".py"))
    for finding in async_loop_findings(test_files, tracked, text):
        failures.append("async fixture loop (lesson 41): " + finding)

    # 8 golden rule 3 (AUTO-GUARDS-20261109): production clocks, spins and reserved names in ADDED
    # test lines only (old lines stay theirs). A line may opt out with a '# guard-ok: <reason>' comment.
    # 8c host clock (CLK tripwire) in ADDED test lines: leg B scans every tests/ file with no exemption,
    # so no opt-out here (QUAL-BP-a66a3a-B 2026-11-29: a fake clock named 'time' counted as the module).
    scanners = load_rule_scanners(wt, tracked, text)
    clock_scan, encoding_scan = scanners["clock"], scanners["encoding"]
    if clock_scan is None:
        notes.append("host clock (8c): tests/architecture/rules clock scanner not in this tree; not checked")
    for f in sorted(p for p in changed if p.startswith("tests/") and p.endswith(".py") and p in tracked):
        added = added_lines.get(f, set())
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
        if clock_scan is not None:
            for found in clock_scan(tree, f):
                if found.line in added:
                    failures.append(f"guard (host clock, 8c): {f}:{found.line} {found.rule} {found.detail}; leg B's CLK tripwire refuses it (a local name like 'time' counts as the module): use an injected or virtual clock")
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
            pattern = words.get("match")
            if (name in {"pytest.raises", "raises"} and isinstance(pattern, ast.Constant)
                    and isinstance(pattern.value, str) and pattern.value.endswith("$")
                    and ("__notes__" in source or "add_note" in source)):
                failures.append(f"guard (exception notes): {where} pytest.raises(match={pattern.value!r}) also searches __notes__; an anchored pattern refuses a legitimate cleanup note: assert .code/.args instead")
            if name.endswith("parametrize") and node.args and isinstance(node.args[0], ast.Constant):
                names = [n.strip() for n in str(node.args[0].value).split(",")]
                if "request" in names:
                    failures.append(f"guard: {where} parametrize name 'request' is reserved by pytest")
    # 8d text encoding (ENC tripwire) in ADDED lines of every changed .py file under the tripwire's
    # roots: leg B scans all of them with no exemption (QUAL-SS-07f5a0-B 2026-11-29: encoding='ascii').
    if encoding_scan is None:
        notes.append("text encoding (8d): tests/architecture/rules encoding scanner not in this tree; not checked")
    else:
        for f in sorted(p for p in changed if p.endswith(".py") and p in tracked and p.startswith(CODE_ROOTS)
                        and PRUNED_PARTS.isdisjoint(p.split("/"))):
            added = added_lines.get(f, set())
            if not added:
                continue
            try:
                tree = ast.parse(text(f))
            except SyntaxError as exc:
                failures.append(f"guard: {f} does not parse: {exc}")
                continue
            for found in encoding_scan(tree, f):
                if found.line in added:
                    failures.append(f"guard (text encoding, 8d): {f}:{found.line} {found.rule} {found.detail}; leg B's ENC tripwire refuses it: name encoding='utf-8'")
    # 8b DECISIONS-ON-MAIN-20261127: a user decision section on this branch must already be on main
    decisions = "docs/spec/readme-answers.md"
    try:
        main_text = git(wt, "show", "origin/main:" + decisions)
        head_text = git(wt, "show", "HEAD:" + decisions)
    except subprocess.CalledProcessError:
        notes.append("decisions on main (DECISIONS-ON-MAIN-20261127): origin/main or HEAD readme-answers unreadable; not checked")
    else:
        main_heads = {line.strip() for line in main_text.splitlines() if line.startswith("## ")}
        for line in head_text.splitlines():
            if line.startswith("## ") and line.strip() not in main_heads:
                failures.append(f"decision only on this branch (DECISIONS-ON-MAIN-20261127): readme-answers section {line.strip()[:120]!r} is not on origin/main; commit the same decision text to main first")
    # 9 no new self-tamper fence (P0-NO-NEW-FENCE-GUARD): fence_guard.py over the committed trees
    fence_verdict, fence_rows, fence_error = run_fence_guard(wt, base)
    shim = re.search(r"\bshim=(\d+) \(base (\d+)\)", fence_verdict)
    print(f"FENCE-GUARD-SHIM {shim.group(1) if shim else '?'} (merge-base {shim.group(2) if shim else '?'})")
    print(fence_verdict or "FENCE-GUARD (no verdict line)")
    if fence_error:
        failures.append("fence_guard error: " + fence_error)
    elif not fence_verdict.startswith("FENCE-GUARD GREEN ") or fence_rows:
        failures.append("fence_guard (no new self-tamper fence): " + fence_verdict + "".join("\n  " + row for row in fence_rows[:20]))
    for n in notes:
        print("note:", n)
    if failures:
        print("PREGATE RED:")
        for f in failures:
            print(" -", f)
        sys.exit(1)
    print("PREGATE-AFFECTED " + json.dumps(affected))
    print("PREGATE-LEG-A " + json.dumps(leg_a))
    print("PREGATE GREEN (static). Focused legs (LEGENDARY-HOME-ROUTER-20261120), GREEN before any full gate:")
    print("  (from a DEDICATED DETACHED worktree: git worktree add --detach <path> <sha>; lesson 73)")
    print(f"  leg B on the {len(affected)} affected paths:")
    print("  C:/Python314/python.exe -I _wf/claude-85437152/run_with_receipt.py <detached-worktree> PRE-<label>-B pytest --leg B --label PRE-<label>-B -- " + " ".join(affected))
    if leg_a:
        print(f"  leg A as well, on {len(leg_a)} paths, only because these changed files touch text/file I/O: " + ", ".join(io_files))
        print("  C:/Python314/python.exe -I _wf/claude-85437152/run_with_receipt.py <detached-worktree> PRE-<label>-A pytest --leg A --label PRE-<label>-A -- " + " ".join(leg_a))
    else:
        print("  leg A: not needed (no ADDED text/file I/O line in a changed .py file that a test reaches)")


if __name__ == "__main__":
    main()
