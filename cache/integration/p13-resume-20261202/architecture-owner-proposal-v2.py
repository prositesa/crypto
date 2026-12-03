"""Build an UNAPPLIED, static-only owner proposal; never write repository paths."""

import ast
import difflib
import hashlib
import json
import re
import subprocess
import sys
import tomllib
import types
from pathlib import Path

AUTHOR = Path('C:/Users/NSDAA/.codex/worktrees/e4de/CRYPTO/.cache/integration/p13-resume-20261202')
OUT = Path('C:/Users/NSDAA/CRYPTO/.cache/integration/p13-resume-20261202')
RUFF = 'C:/Users/NSDAA/CRYPTO/.venv/Scripts/ruff.exe'
before = {}
after = {}


def read(name):
    raw = (AUTHOR / name).read_bytes()
    before[name] = raw
    after[name] = raw.decode().replace('\r\n', '\n')
    return after[name]


def replace(name, old, new):
    assert after[name].count(old) == 1, (name, old[:100], after[name].count(old))
    after[name] = after[name].replace(old, new)


name = 'tests/architecture/rules/contracts.py'
read(name)
replace(name, '        "trader.obs",\n', '        "trader.obs", "trader.shadow",\n')
marker = '# control\'s package itself is absent in E0.'
constants = '''# P13: only the two native FULL publishers compose the original Store. The
# engine/market/port leaves retain the original transitive DB and Binance ban.
P13_PAPER_STORE_COMPOSITION = frozenset({
    "trader.adapters.paper.runtime", "trader.adapters.paper.first_live",
})
P13_PAPER_LEAVES = frozenset({
    "trader.adapters.paper.calibration", "trader.adapters.paper.evidence",
    "trader.adapters.paper.first_live", "trader.adapters.paper.gap_replay",
    "trader.adapters.paper.ladder", "trader.adapters.paper.market",
    "trader.adapters.paper.runtime", "trader.adapters.paper.settings",
    "trader.adapters.paper.state", "trader.adapters.paper.venue", "trader.adapters.paper.wire",
})
P5_VENUE_SOURCES = (P13_PAPER_LEAVES - P13_PAPER_STORE_COMPOSITION) | {
    "trader.adapters.paper", "trader.adapters.sim", "trader.adapters.sim.**",
}

'''
replace(name, marker, constants + marker)
replace(name, '"source_modules": frozenset({"trader.adapters.sim", "trader.adapters.paper"}),',
        '"source_modules": P5_VENUE_SOURCES,')
old = '''        fixture={"trader/adapters/sim/leak.py": "import trader.adapters.binance\\n"},
        scalars={"allow_indirect_imports": False},
    ),
    ContractSpec(
        contract_id="AR-P-05-INV03",'''
new = '''        fixture={"trader/adapters/sim/leak.py": "import trader.adapters.binance\\n"},
        scalars={"allow_indirect_imports": False, "as_packages": False},
    ),
    ContractSpec(
        contract_id="AR-P-13-PAPER-STORE",
        name="AR-P-13: PAPER including its Store publishers never reaches Binance",
        kind="forbidden",
        document="P13 original Core FULL publication; preserve P5 C-07 / C-28",
        options={
            "source_modules": frozenset({"trader.adapters.paper"}),
            "forbidden_modules": frozenset({"trader.adapters.binance"}),
        },
        fixture={"trader/adapters/paper/runtime.py": "import trader.adapters.binance\\n"},
        scalars={"allow_indirect_imports": False},
    ),
    ContractSpec(
        contract_id="AR-P-05-INV03",'''
replace(name, old, new)

replace(name,
    '{"trader.adapters.binance", "sqlite3", "sqlalchemy", "alembic"}',
    '{"trader.adapters.binance", "trader.adapters.binance.**", "sqlite3", "sqlite3.**", "sqlalchemy", "sqlalchemy.**", "alembic", "alembic.**"}')

# Evaluate only static contract DATA with original literal root-package inputs.
# No product module, scanner, test, linter process or mutation runner is invoked.
imports_tree = ast.parse((AUTHOR / 'tests/architecture/rules/imports.py').read_text())
literal_inputs = {}
for node in imports_tree.body:
    if isinstance(node, ast.Assign) and isinstance(node.targets[0], ast.Name):
        if node.targets[0].id in {'PROJECT_PACKAGES', 'SATELLITES'}:
            literal_inputs[node.targets[0].id] = ast.literal_eval(node.value)
tree = ast.parse(after[name])
tree.body = [node for node in tree.body if not (
    isinstance(node, ast.ImportFrom) and node.module == 'tests.architecture.rules.imports'
)]
module = types.ModuleType('_p13_architecture_proposal_data')
module.PROJECT_PACKAGES = literal_inputs['PROJECT_PACKAGES']
module.SATELLITE_PROCESSES = literal_inputs['SATELLITES']
sys.modules[module.__name__] = module
exec(compile(tree, name, 'exec'), module.__dict__)
specs = {spec.contract_id: spec for spec in module.CONTRACTS}

name = 'pyproject.toml'
read(name)
config = tomllib.loads(after[name])['tool']['importlinter']
blocks = after[name].split('[[tool.importlinter.contracts]]')
existing = {contract['id']: contract for contract in config['contracts']}
for index, block in enumerate(blocks[1:], 1):
    contract_id = re.search(r'^id = "([^"]+)"', block, re.M).group(1)
    spec = specs[contract_id]
    old = existing[contract_id]
    for key, values in spec.options.items():
        if set(old[key]) == set(values):
            continue
        ordered = [item for item in old[key] if item in values] + sorted(set(values) - set(old[key]))
        expression = rf'(?m)^{key} = \[[\s\S]*?\]'
        assert len(re.findall(expression, block)) == 1
        block = re.sub(expression, key + ' = ' + json.dumps(ordered), block, count=1)
    for key, value in spec.scalars.items():
        if key not in old:
            block = block.replace('type = "forbidden"\n',
                'type = "forbidden"\n' + key + ' = ' + json.dumps(value) + '\n', 1)
        else:
            assert old[key] == value
    if contract_id == 'AR-P-05-VENUES':
        block = re.sub(r'(?m)^broken_contract_guidance = .*$',
            'broken_contract_guidance = "P5 C-07/C-28: SimExchange, PaperVenue and pure PAPER ports remain transitively DB/Binance-free. Only runtime and first_live compose the original Core Store; AR-P-13-PAPER-STORE preserves the whole PAPER Binance ban, and AR-R-01-SQL still forbids direct SQL outside Store."', block)
    blocks[index] = block
spec = specs['AR-P-13-PAPER-STORE']
new_block = '\n\nid = ' + json.dumps(spec.contract_id) + '\nname = ' + json.dumps(spec.name)
new_block += '\ntype = "forbidden"\nsource_modules = ["trader.adapters.paper"]'
new_block += '\nforbidden_modules = ["trader.adapters.binance"]\nallow_indirect_imports = false\n'
new_block += 'broken_contract_guidance = "Native PAPER publishers may compose only the original Store; no PAPER leaf reaches Binance, directly or indirectly."\n\n'
at = next(i for i,b in enumerate(blocks) if 'id = "AR-P-05-INV03"' in b)
blocks.insert(at, new_block)
after[name] = '[[tool.importlinter.contracts]]'.join(blocks)
parsed = tomllib.loads(after[name])['tool']['importlinter']['contracts']
assert {row['id'] for row in parsed} == set(specs)
for row in parsed:
    spec = specs[row['id']]
    for key, value in spec.options.items():
        assert set(row[key]) == set(value), (row['id'], key)
    for key, value in spec.scalars.items():
        assert row[key] == value, (row['id'], key)

name = 'tests/architecture/rules/scope.py'
read(name)
replace(name, 'PHASE_11_GRANTS: tuple[Grant, ...] = ()\n',
    'PHASE_11_GRANTS: tuple[Grant, ...] = ()\n# P13 opens only its actual shadow coordinator; no restricted capability grant.\nPHASE_13_PACKAGES = frozenset({"trader.shadow"})\n')
name = 'tests/architecture/test_tripwires.py'
read(name)
replace(name, '    PHASE_11_PACKAGES,\n', '    PHASE_11_PACKAGES,\n    PHASE_13_PACKAGES,\n')
replace(name, 'CODE_PACKAGES |= PHASE_19_PACKAGES\n', 'CODE_PACKAGES |= PHASE_13_PACKAGES | PHASE_19_PACKAGES\n')

name = 'tests/architecture/rules/linter.py'
read(name)
replace(name, 'from tests.architecture.rules.sources import SRC_ROOT\n',
    'from tests.architecture.rules.contracts import P13_PAPER_LEAVES\nfrom tests.architecture.rules.sources import SRC_ROOT\n')
replace(name, '    for relative, text in files.items():\n',
    '    # Native forbidden contracts require their declared concrete source leaves.\n'
    '    # Empty fixture DATA only; no real publisher or runtime is imported.\n'
    '    for module in sorted(P13_PAPER_LEAVES):\n'
    '        target = root / "src" / (module.replace(".", "/") + ".py")\n'
    '        target.parent.mkdir(parents=True, exist_ok=True)\n'
    '        target.write_text("", encoding="utf-8")\n'
    '    for relative, text in files.items():\n')

name = 'tests/architecture/test_import_contracts.py'
read(name)
replace(name, '        "AR-P-05-VENUES",\n        "AR-P-05-INV03",\n',
    '        "AR-P-05-VENUES",\n        "AR-P-13-PAPER-STORE",\n        "AR-P-05-INV03",\n')
replace(name, '        "P5 paper to Binance",\n', '        "P13 all PAPER including composition to Binance",\n')
replace(name, '        "trader/adapters/paper/leak.py",\n        "import trader.adapters.binance\\n",\n        "AR-P-05-VENUES",',
    '        "trader/adapters/paper/leak.py",\n        "import trader.adapters.binance\\n",\n        "AR-P-13-PAPER-STORE",')
old = '''    assert set(configured["AR-P-05-VENUES"]["source_modules"]) == {
        "trader.adapters.sim",
        "trader.adapters.paper",
    }
'''
new = '''    assert set(configured["AR-P-05-VENUES"]["source_modules"]) == {
        "trader.adapters.sim", "trader.adapters.sim.**", "trader.adapters.paper",
        "trader.adapters.paper.calibration", "trader.adapters.paper.evidence",
        "trader.adapters.paper.gap_replay", "trader.adapters.paper.ladder",
        "trader.adapters.paper.market", "trader.adapters.paper.settings",
        "trader.adapters.paper.state", "trader.adapters.paper.venue", "trader.adapters.paper.wire",
    }
    assert configured["AR-P-05-VENUES"]["as_packages"] is False
'''
replace(name, old, new)
replace(name,
    '        "AR-P-05-VENUES": {"trader.adapters.binance", "sqlite3", "sqlalchemy", "alembic"},',
    '        "AR-P-05-VENUES": {"trader.adapters.binance", "trader.adapters.binance.**", "sqlite3", "sqlite3.**", "sqlalchemy", "sqlalchemy.**", "alembic", "alembic.**"},')
marker = 'def test_the_exact_optional_contract_names_only_the_six_owned_future_leaves() -> None:\n'
controls = '''@pytest.mark.parametrize("child", ["client", "endpoints"])
def test_simulation_cannot_import_a_binance_child_module(tmp_path: Path, child: str) -> None:
    run = run_import_linter(build_fixture_project(tmp_path, {
        "trader/adapters/sim/leak.py": f"import trader.adapters.binance.{child}\\n",
        f"trader/adapters/binance/{child}.py": "",
    }))
    name = _configured_contracts()["AR-P-05-VENUES"]["name"]
    assert name in run.broken(), run.output


@pytest.mark.parametrize("engine", ["paper/venue", "sim/exchange"])
def test_synthetic_engines_cannot_import_a_database_child_module(
    tmp_path: Path, engine: str
) -> None:
    run = run_import_linter(build_fixture_project(tmp_path, {
        f"trader/adapters/{engine}.py": "import sqlite3.dbapi2\\n",
    }))
    name = _configured_contracts()["AR-P-05-VENUES"]["name"]
    assert name in run.broken(), run.output


def test_only_the_two_original_paper_store_publishers_are_outside_the_engine_db_boundary() -> None:
    configured = _configured_contracts()
    sources = set(configured["AR-P-05-VENUES"]["source_modules"])
    compositions = {"trader.adapters.paper.runtime", "trader.adapters.paper.first_live"}
    for path in python_files("src/trader/adapters/paper"):
        parts = list(path.relative_to(PROJECT_ROOT / "src").with_suffix("").parts)
        if parts[-1] == "__init__":
            parts.pop()
        assert ".".join(parts) in sources | compositions
    native = configured["AR-P-13-PAPER-STORE"]
    assert set(native["source_modules"]) == {"trader.adapters.paper"}
    assert set(native["forbidden_modules"]) == {"trader.adapters.binance"}
    assert native["allow_indirect_imports"] is False
    assert not native.get("ignore_imports")


@pytest.mark.parametrize("leaf", ["runtime", "first_live"])
def test_original_paper_publishers_may_reach_only_the_existing_store_db(
    tmp_path: Path, leaf: str
) -> None:
    run = run_import_linter(build_fixture_project(tmp_path, {
        f"trader/adapters/paper/{leaf}.py": "import trader.store.audit_db\\n",
        "trader/store/audit_db.py": "import sqlite3\\n",
    }))
    assert run.returncode == 0, run.output


@pytest.mark.parametrize("engine", ["paper/venue", "sim/exchange"])
def test_synthetic_engines_cannot_reach_sql_through_the_paper_publisher(
    tmp_path: Path, engine: str
) -> None:
    run = run_import_linter(build_fixture_project(tmp_path, {
        f"trader/adapters/{engine}.py": "import trader.adapters.paper.runtime\\n",
        "trader/adapters/paper/runtime.py": "import trader.store.audit_db\\n",
        "trader/store/audit_db.py": "import sqlite3\\n",
    }))
    name = _configured_contracts()["AR-P-05-VENUES"]["name"]
    assert name in run.broken(), run.output


'''
replace(name, marker, controls + marker)

name = 'tests/architecture/rules/exec_static.py'
read(name)
marker = 'def _exception_findings(\n'
helpers = '''def _raises_original(
    node: ast.Raise, caught: str | None, resolver: Resolver, aliases: dict[str, str]
) -> bool:
    if node.exc is None:
        return True
    group = node.exc
    return (
        caught is not None
        and isinstance(group, ast.Call)
        and _qualified(group.func, resolver, aliases)
        in {"BaseExceptionGroup", "builtins.BaseExceptionGroup"}
        and len(group.args) == 2
        and isinstance(group.args[1], ast.List | ast.Tuple)
        and any(isinstance(item, ast.Name) and item.id == caught for item in group.args[1].elts)
    )


def _all_paths_reraise(
    body: list[ast.stmt], caught: str | None, resolver: Resolver, aliases: dict[str, str]
) -> bool:
    for index, statement in enumerate(body):
        if isinstance(statement, ast.Raise):
            return _raises_original(statement, caught, resolver, aliases)
        if isinstance(statement, ast.If):
            tail = body[index + 1:]
            return _all_paths_reraise(statement.body + tail, caught, resolver, aliases) and (
                _all_paths_reraise(statement.orelse + tail, caught, resolver, aliases)
            )
        if not isinstance(statement, ast.Assign | ast.AnnAssign | ast.AugAssign | ast.Expr | ast.Pass):
            return False
    return False


def _finally_overrides(node: ast.ExceptHandler, parents: dict[ast.AST, ast.AST]) -> bool:
    current: ast.AST = node
    while current in parents:
        parent = parents[current]
        if isinstance(parent, ast.FunctionDef | ast.AsyncFunctionDef | ast.ClassDef | ast.Lambda):
            break
        if isinstance(parent, ast.Try | ast.TryStar) and current not in parent.finalbody:
            pending: list[ast.AST] = list(parent.finalbody)
            while pending:
                part = pending.pop()
                if isinstance(part, ast.FunctionDef | ast.AsyncFunctionDef | ast.ClassDef | ast.Lambda):
                    continue
                if isinstance(part, ast.Return | ast.Break | ast.Continue) or (
                    isinstance(part, ast.Raise) and part.exc is not None
                ):
                    return True
                pending.extend(ast.iter_child_nodes(part))
        current = parent
    return False


'''
replace(name, marker, helpers + marker)
replace(name,
    '    node: ast.ExceptHandler, label: str, resolver: Resolver, aliases: dict[str, str]\n',
    '    node: ast.ExceptHandler, label: str, resolver: Resolver, aliases: dict[str, str],\n'
    '    parents: dict[ast.AST, ast.AST],\n')
old = '''    ):
        return [Violation(label, node.lineno, "EXC-1", "except BaseException swallows a crash")]
'''
new = '''    ):
        caught = node.name
        if caught is not None and any(
            isinstance(part, ast.Name) and part.id == caught
            and isinstance(part.ctx, ast.Store | ast.Del)
            for statement in node.body for part in ast.walk(statement)
        ):
            caught = None  # A rebound name cannot prove the original error is grouped.
        if not _finally_overrides(node, parents) and _all_paths_reraise(
            node.body, caught, resolver, aliases
        ):
            return []
        return [Violation(label, node.lineno, "EXC-1", "except BaseException swallows a crash")]
'''
replace(name, old, new)
replace(name, '    findings = set(scan_host_clock(tree, label))\n',
    '    findings = set(scan_host_clock(tree, label))\n'
    '    parents = {child: parent for parent in ast.walk(tree) for child in ast.iter_child_nodes(parent)}\n')
replace(name, '_exception_findings(node, label, resolver, aliases)',
    '_exception_findings(node, label, resolver, aliases, parents)')

name = 'tests/architecture/test_exec_static.py'
read(name)
marker = '@pytest.mark.parametrize(\n    "source",\n    [\n        "import time'
controls = '''@pytest.mark.parametrize("source", [
    "try: work()\\nexcept BaseException: cleanup(); raise\\n",
    "try: work()\\nexcept BaseException as error:\\n    owner.error = error\\n    raise\\n",
    (
        "try: work()\\nexcept BaseException as error:\\n"
        "    if cancelled is not None:\\n"
        "        raise BaseExceptionGroup('both', [cancelled, error]) from None\\n"
        "    raise\\n"
    ),
])
def test_cleanup_that_propagates_the_original_crash_is_valid_work(source: str) -> None:
    source = "def consume():\\n" + "".join("    " + line for line in source.splitlines(keepends=True))
    assert scan_text(scan_exec_controls, source, ENGINE) == []


@pytest.mark.parametrize("source", [
    "try: work()\\nexcept BaseException:\\n    if flag: raise\\n",
    "try: work()\\nexcept BaseException:\\n    if flag: return\\n    raise\\n",
    "try: work()\\nexcept BaseException:\\n    try: raise\\n    finally: return\\n",
    "try: work()\\nexcept BaseException: raise\\nfinally: return\\n",
    (
        "try: work()\\nexcept BaseException as error:\\n"
        "    raise BaseExceptionGroup('lost', [ValueError('other')])\\n"
    ),
    (
        "try: work()\\nexcept BaseException as error:\\n"
        "    error = ValueError('other')\\n"
        "    raise BaseExceptionGroup('lost', [error])\\n"
    ),
])
def test_conditional_or_replaced_crashes_are_still_refused(source: str) -> None:
    source = "def consume():\\n" + "".join("    " + line for line in source.splitlines(keepends=True))
    assert any(row.rule == "EXC-1" for row in scan_text(scan_exec_controls, source, ENGINE))


'''
replace(name, marker, controls + marker)

name = 'tests/hardening/h5/rows/exec.json'
read(name)
rows = json.loads(after[name])
row = next(row for row in rows if row['id'] == 'M5-74')
core = (AUTHOR / 'src/trader_domain/venue_core.py').read_text()
anchor = '''row = self._book_fills(row, plan, consume_budget=proposed_plan is None)
            if row.status is not OrderStatus.FILLED and (
                request.order_type is OrderKind.MARKET
                or request.tif in {TimeInForce.IOC, TimeInForce.FOK}
            ):'''
assert core.count(row['anchor']) == 2
assert core.count(anchor) == 1
replacement = anchor.replace('{TimeInForce.IOC, TimeInForce.FOK}', '{TimeInForce.FOK}')
replace(name, json.dumps(row['anchor']), json.dumps(anchor))
replace(name, json.dumps(row['replacement']), json.dumps(replacement))
note = row['note'] + ' P13 contextual repair: original _execute only; the new matched-booking guard remains unchanged. Same IOC-remains fault, RUN kind and killing node; execution is UNRUN.'
replace(name, json.dumps(row['note']), json.dumps(note))
proposed_rows = json.loads(after[name])
for old_row, new_row in zip(rows, proposed_rows, strict=True):
    if old_row['id'] != 'M5-74':
        assert old_row == new_row
    else:
        assert old_row['killing'] == new_row['killing']
        assert old_row['kind'] == new_row['kind'] == 'RUN'
mutated = core.replace(anchor, replacement)
old_core = ast.parse(core)
new_core = ast.parse(mutated)
old_methods = {n.name: n for n in next(n for n in old_core.body if isinstance(n, ast.ClassDef) and n.name == 'VenueCore').body if isinstance(n, ast.FunctionDef)}
new_methods = {n.name: n for n in next(n for n in new_core.body if isinstance(n, ast.ClassDef) and n.name == 'VenueCore').body if isinstance(n, ast.FunctionDef)}
changed = [name for name in old_methods if ast.dump(old_methods[name]) != ast.dump(new_methods[name])]
assert changed == ['_execute'], changed

# Formatting/checking proposed strings only. Held source files stay byte-identical.
for name, source in list(after.items()):
    if name.endswith('.py'):
        formatted = subprocess.check_output([RUFF, 'format', '--no-cache', '--stdin-filename', name, '-'], input=source.encode())
        fixed = subprocess.run([RUFF, 'check', '--no-cache', '--fix', '--stdin-filename', name, '-'], input=formatted, capture_output=True)
        if fixed.returncode:
            raise RuntimeError(fixed.stderr.decode())
        raw = subprocess.check_output([RUFF, 'format', '--no-cache', '--stdin-filename', name, '-'], input=fixed.stdout)
        ast.parse(raw)
        compile(raw, name, 'exec')
        after[name] = raw.decode()

paths = []
patch = ''
for name, source in after.items():
    proposed = source.encode()
    assert (AUTHOR / name).read_bytes() == before[name], name
    patch += ''.join(difflib.unified_diff(before[name].decode().replace('\r\n', '\n').splitlines(keepends=True), source.splitlines(keepends=True), fromfile='a/' + name, tofile='b/' + name))
    paths.append({
        'path': name,
        'base_sha256': hashlib.sha256(before[name]).hexdigest(),
        'base_git_blob': subprocess.check_output(['git', 'hash-object', '--stdin'], input=before[name], cwd=AUTHOR).decode().strip(),
        'proposed_sha256': hashlib.sha256(proposed).hexdigest(),
        'proposed_git_blob': subprocess.check_output(['git', 'hash-object', '--stdin'], input=proposed, cwd=AUTHOR).decode().strip(),
        'source_applied': False,
    })
patch_path = OUT / 'architecture-mutation-owner-v2.patch'
patch_path.write_bytes(patch.encode())
record = {
    'classification': 'CANDIDATE_ONLY_OWNER_RELEASE_REQUIRED_UNAPPLIED',
    'base_head_context': subprocess.check_output(['git', 'rev-parse', 'HEAD'], cwd=AUTHOR, text=True).strip(),
    'actual_evidence': {
        'label': 'QUAL-P13-RUNTIME-XB-20261202', 'frozen_head': '720feb88d3d5154cfa6dd3f7f3b7e20bda2018bc',
        'verdict': 'TERMINAL_RED', 'failed': 33, 'passed': 7641,
        'log_sha256': 'bff522804f14b64d2ce232fa45dcb36b01eb2dd4089aaf59850f24d217c3c0d3',
    },
    'bounded_changes': [
        'EXC-1 semantic all-path original rethrow/group acceptance, real swallowing still refused; no function allowlist.',
        'Current trader.shadow joins original Core import/cycle/signing/pure-engine frontiers; only P13 package opens, no restricted capability grant.',
        'Original SimExchange/PaperVenue and pure ports retain indirect DB/Binance bans. Only runtime/first_live compose Store. All PAPER including publishers retains full indirect Binance ban; original direct-SQL-outside-Store rule remains.',
        'M5-74 keeps RUN and same killing test; contextual anchor mutates original _execute only, matched IOC guard unchanged.',
    ],
    'paths': paths,
    'patch_sha256': hashlib.sha256(patch.encode()).hexdigest(),
    'static': {'ast_compile_proposed_python': 'PASS', 'ruff_format_proposed_python': 'PASS', 'toml_and_contract_options': 'PASS', 'mutation_context_occurs_once': 'PASS', 'mutation_changed_method_only': '_execute', 'held_source_bytes_preserved': True},
    'execution': 'UNRUN: no pytest, mutation runner, import-linter child, product module, native job, SSH or probe executed',
    'review': 'PENDING_OWNER_REVIEW',
    'owner_release': 'REQUIRED_BEFORE_APPLY',
}
old_patch = OUT / 'architecture-mutation-owner.patch'
old_json = OUT / 'architecture-mutation-owner.json'
assert hashlib.sha256(old_patch.read_bytes()).hexdigest() == '6a218d794587fbd8e525a7a55203f7ddd80b2ac8f345d299d6771f4381915fcf'
assert hashlib.sha256(old_json.read_bytes()).hexdigest() == '7939708132a032c7296c652a026440abca3c19eb404d9847f47faf8bbbb18d6b'
old_record = json.loads(old_json.read_text())
old_paths = {row['path']: row for row in old_record['paths']}
record['supersedes'] = {
    'patch_path': str(old_patch),
    'patch_sha256': '6a218d794587fbd8e525a7a55203f7ddd80b2ac8f345d299d6771f4381915fcf',
    'metadata_path': str(old_json),
    'metadata_sha256': '7939708132a032c7296c652a026440abca3c19eb404d9847f47faf8bbbb18d6b',
    'old_files_preserved_byte_identical': True,
    'reason': 'P2 native as_packages=False applies to targets too; explicit root and root.** targets preserve the original Binance and DB package-wide bans for synthetic engines and pure PAPER ports.',
}
record['successor_delta'] = []
for row in record['paths']:
    previous = old_paths[row['path']]
    assert row['base_sha256'] == previous['base_sha256'], row['path']
    if row['proposed_sha256'] != previous['proposed_sha256']:
        record['successor_delta'].append({
            'path': row['path'],
            'v1_proposed_sha256': previous['proposed_sha256'],
            'v2_proposed_sha256': row['proposed_sha256'],
        })
assert {row['path'] for row in record['successor_delta']} == {
    'pyproject.toml', 'tests/architecture/rules/contracts.py',
    'tests/architecture/test_import_contracts.py',
}
record['bounded_changes'].append('V2 restores original package-wide target semantics with root and root.** for the same original Binance/sqlite3/sqlalchemy/alembic roots, without adding any root. Controls import binance.client/endpoints from SIM and sqlite3.dbapi2 from pure PAPER/SIM. Store publication exceptions remain exactly runtime/first_live. EXC propagation and other six proposed paths remain byte-identical to V1; no builtin defining-origin/counterfeit fence is introduced.')
record['review'] = 'PENDING_SAME_REVIEWER_DELTA_ONLY'
json_path = OUT / 'architecture-mutation-owner-v2.json'
json_path.write_text(json.dumps(record, indent=2) + '\n')
print(json.dumps({'patch': str(patch_path), 'patch_sha256': record['patch_sha256'], 'metadata': str(json_path), 'metadata_sha256': hashlib.sha256(json_path.read_bytes()).hexdigest(), 'paths': len(paths), 'base_head_context': record['base_head_context']}))
