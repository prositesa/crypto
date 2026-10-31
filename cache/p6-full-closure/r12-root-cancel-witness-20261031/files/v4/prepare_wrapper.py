# Pure cache preparation. No Docker/native/pytest/Git invocation.
from pathlib import Path
import ast
import hashlib
import json

HERE = Path(__file__).resolve().parent
OLD = Path("C:/Users/NSDAA/CRYPTO/.cache/p6-clock-r12-p/bound")
REPO = Path("C:/Users/NSDAA/CRYPTO/.claude/worktrees/wf_9d669769-6a3-9")
CONTROL = "tests/unit/deploy/test_brain_status_cancel_native.py"
FUNCTION = "_native_status_cancel_retention_control"
STEP = "native-root-status-cancel-retention"


def write(name, data):
    (HERE / name).write_bytes(data.encode("utf-8").replace(b"\r\n", b"\n"))


def function(text, name):
    n = next(n for n in ast.parse(text).body if isinstance(n, ast.FunctionDef) and n.name == name)
    return ast.get_source_segment(text, n)


def replace(text, name, replacement):
    n = next(n for n in ast.parse(text).body if isinstance(n, ast.FunctionDef) and n.name == name)
    lines = text.splitlines(keepends=True)
    return (
        "".join(lines[: n.lineno - 1])
        + replacement.rstrip()
        + "\n"
        + "".join(lines[n.end_lineno :])
    )


def constants(text, values):
    for n in reversed(ast.parse(text).body):
        if (
            isinstance(n, ast.Assign)
            and isinstance(n.targets[0], ast.Name)
            and n.targets[0].id in values
        ):
            lines = text.splitlines(keepends=True)
            text = (
                "".join(lines[: n.lineno - 1])
                + n.targets[0].id
                + " = "
                + repr(values[n.targets[0].id])
                + "\n"
                + "".join(lines[n.end_lineno :])
            )
    return text


def remove_judges(text):
    for n in reversed(ast.parse(text).body):
        if isinstance(n, ast.FunctionDef) and (
            n.name.startswith("_j_") or n.name == "judge_authored"
        ):
            lines = text.splitlines(keepends=True)
            text = "".join(lines[: n.lineno - 1] + lines[n.end_lineno :])
    return text


driver = constants(
    remove_judges((OLD / "container_driver.py").read_text(encoding="utf-8")),
    {"BINDING": None, "CONTROLS": [(CONTROL, FUNCTION)]},
)
main = function(driver, "main")
main = main.replace(
    "BINDING['format'] == 'p6.clock.root-daemon-relay.bound.v1'",
    "type(BINDING) is dict and BINDING['format'] == 'p6.ir26.root-cancel.bound.v1'",
)
main = main.replace(
    "checks['children_after'] = children()",
    "checks['owned_context_volume_empty'] = list(Path('/scratch').iterdir()) == []\n            checks['context_mount_identity_held'] = context_mount_view() == context_mount\n            checks['children_after'] = children()",
)
main = main.replace(
    "assert fixture_absence()", "assert fixture_absence()\n    context_mount = context_mount_view()"
)
main = main.replace(
    "'fixture_paths_absent': True", "'fixture_paths_absent': True, 'context_mount': context_mount"
)
main = main.replace(
    "        assert len(CONTROLS) == 1",
    "        volume_preparation = prepare_owned_volume()\n"
    "        print(json.dumps(volume_preparation), flush=True)\n"
    "        assert len(CONTROLS) == 1",
)
driver = replace(driver, "main", main)
driver = replace(
    driver,
    "fixture_absence",
    """def fixture_absence():
    for path in (Path('/usr/local/lib/trader-vps'), Path('/run/brain'), Path('/home/ai'), Path('/data/brain')):
        try: path.lstat()
        except FileNotFoundError: continue
        return False
    return True
""",
)
extra = """
def context_mount_view():
    raw = Path('/proc/self/mountinfo').read_bytes()
    assert len(raw) <= 524288
    lines = [line.split() for line in raw.decode('utf-8').splitlines()]
    result = {}
    for path, readonly in (('/scratch', False), ('/run/trader-brain-context', True)):
        rows = [row for row in lines if len(row) >= 10 and row[4] == path]
        assert len(rows) == 1 and '-' in rows[0]
        row = rows[0]
        assert ('ro' in row[5].split(',')) is readonly
        info = Path(path).stat()
        result[path] = {'mount_id': int(row[0]), 'parent_id': int(row[1]), 'device': info.st_dev, 'inode': info.st_ino, 'readonly': readonly}
    a, b = result['/scratch'], result['/run/trader-brain-context']
    assert a['mount_id'] != b['mount_id'] and (a['device'], a['inode']) == (b['device'], b['inode'])
    return result
"""
i = driver.index("if __name__ == '__main__':")
driver = driver[:i] + extra + "\n" + driver[i:]
driver = driver.replace("import re\n", "").replace("from typing import cast\n", "")
insert = driver.index("if __name__ == '__main__':")
driver = (
    driver[:insert]
    + (HERE / "volume_prep.fragment.py").read_text(encoding="utf-8")
    + "\n"
    + driver[insert:]
)
write("container_driver.py", driver)
runner = constants(
    remove_judges((OLD / "runner.py").read_text(encoding="utf-8")),
    {"BINDING": None, "CONTAINER_DRIVER": driver},
)
runner = runner.replace("import re\n", "import re\nimport secrets\nimport errno\n", 1)
runner = replace(
    runner,
    "strict_mounts",
    """def strict_mounts(row, resource, volume):
    assert volume['created'] is True and volume['removed'] is True and volume['cleanup_completed'] is True
    assert volume['foreign_touches'] == 0 and volume['remove_exit'] == volume['create_exit'] == 0
    assert volume['inspect_before'] == volume['inspect_after']
    info = volume['inspect_before']
    assert info['name'] == volume['name'] and info['labels'] == volume['labels']
    return resource.context_mounts(row, volume['name'], info['mountpoint'])
""",
)
main = function(runner, "main").replace(
    "BINDING['format'] == 'p6.clock.root-daemon-relay.bound.v1'",
    "BINDING['format'] == 'p6.ir26.root-cancel.bound.v1'",
)
main = main.replace("P6-CLOCK-ROOT-[A-Za-z0-9_.-]{1,48}", "P6-IR26-ROOT-[A-Za-z0-9_.-]{1,48}")
main = main.replace(
    "bootstrap = envelope()",
    "owned_volume = 'trader-p6-ir26-' + secrets.token_hex(12)\n    bootstrap = envelope()",
)
main = main.replace(
    "gate.Mount(target=gate.SCRATCH),",
    "gate.Mount(target=gate.SCRATCH, source=owned_volume), gate.Mount(target='/run/trader-brain-context', source=owned_volume, readonly=True),",
)
main = main.replace("expected_step=STEP)", "expected_step=STEP, owned_volume=owned_volume)")
main = main.replace(
    "owned = output / 'owned-container.json'",
    "volume_path = output/'owned-volume.json'\n        if volume_path.exists():\n            receipt['owned_volume'] = json.loads(volume_path.read_text(encoding='utf-8'))\n        owned = output / 'owned-container.json'",
)
main = main.replace(
    "strict_mounts(ownership['immediate_inspect'])",
    "strict_mounts(ownership['immediate_inspect'], resource, receipt['owned_volume'])",
)
main = main.replace(
    "resources = bool(not completed.timed_out",
    "volume = receipt.get('owned_volume', {})\n    resources = bool(volume.get('created') is True and volume.get('removed') is True and volume.get('cleanup_completed') is True and volume.get('foreign_touches') == 0 and volume.get('remove_exit') == volume.get('create_exit') == 0 and volume.get('inspect_before') == volume.get('inspect_after') and not completed.timed_out",
)
main = main.replace(
    "final[0]['checks']['fixed_parent_mount_identity_held']",
    "final[0]['checks']['fixed_parent_mount_identity_held'] and final[0]['checks']['context_mount_identity_held'] and final[0]['checks']['owned_context_volume_empty']",
)
main = main.replace(
    "judge_authored(objects, requirements['control_kind'], requirements['stage_hashes'])",
    "judge_authored(objects, requirements['stage_hashes'])",
)
main = main.replace(
    "BOUNDED_CLOCK_ENGINE_OR_SAFETY_CONTROL_PASS_ONLY", "BOUNDED_IR26_ROOT_CANCEL_WITNESS_PASS_ONLY"
).replace("NATIVE_ROOT_CLOCK_RED_OR_UNQUALIFIED", "NATIVE_ROOT_IR26_RED_OR_UNQUALIFIED")
main = main.replace(
    "resources = bool(",
    "resources = bool(ownership and ownership.get('qualification_inspect_held') is True and ",
)
main = main.replace(
    "    authored = judge_authored(",
    "    receipt['code_diagnosis'] = judge_cases_diagnosis(objects, requirements['expected_critical_pins']["
    + repr(CONTROL)
    + "], requirements['diagnostic_sites'])\n    authored = judge_authored(",
)
main = main.replace(
    "    driver = bool(",
    "    receipt['owned_volume_preparation'] = judge_volume_prep(objects)\n"
    "    driver = bool(receipt['owned_volume_preparation']['held'] and ",
)
runner = replace(runner, "main", main)
outer = function(runner, "outer_authored_proof").replace(
    "judge_authored(objects, requirements['control_kind'], requirements['stage_hashes'])",
    "judge_authored(objects, requirements['stage_hashes'])",
)
runner = replace(runner, "outer_authored_proof", outer)
inventory = function(runner, "instrumentation_inventory").replace(
    "'PREPARED.json'", "'PREPARED.json', 'owned_context_resource.py', 'judge_ir26.py'"
)
runner = replace(runner, "instrumentation_inventory", inventory)
runner = runner.replace("STEP = 'native-root-clock-daemon-relay'", "STEP = " + repr(STEP))
judge = (HERE / "judge_ir26.py").read_text(encoding="utf-8")
judge = (
    "\n\n".join(
        ast.get_source_segment(judge, node)
        for node in ast.parse(judge).body
        if isinstance(node, ast.FunctionDef)
    )
    + "\n"
)
i = runner.index("if __name__ == '__main__':")
runner = runner[:i] + judge + "\n" + runner[i:]
write("runner.py", runner)
requirements = json.loads((OLD / "requirements.json").read_text(encoding="utf-8"))
requirements.update(
    format="p6.ir26.root-cancel.requirements.v1",
    expected_step=STEP,
    native_functions={CONTROL: FUNCTION},
    cases=[FUNCTION],
    expected_head=None,
    expected_file_count=None,
    expected_archive_sha256=None,
    control_kind="paired-ir26",
    inspector_path=str(HERE / "owned_context_resource.py"),
    inspector_sha256=hashlib.sha256((HERE / "owned_context_resource.py").read_bytes()).hexdigest(),
)
paths = set(requirements["critical_paths"]) | {
    CONTROL,
    "scripts/linux-runner.Dockerfile",
    "tests/unit/deploy/test_brain_spawn_helper.py",
    "src/trader_safebox/attestd/status_execution.py",
    "src/trader/agent/brain/runtime.py",
    "src/trader_safebox/attestd/transport_policy.py",
}
pins = {
    path: hashlib.sha256(
        (
            (HERE / "test_brain_status_cancel_native.py") if path == CONTROL else REPO / path
        ).read_bytes()
    ).hexdigest()
    for path in sorted(paths)
}
requirements.update(critical_paths=sorted(paths), expected_critical_pins=pins)
source_tree = ast.parse((HERE / "test_brain_status_cancel_native.py").read_text(encoding="utf-8"))
nodes = list(ast.walk(source_tree))
requirements["diagnostic_sites"] = {
    "functions": [
        [n.name, n.lineno, n.end_lineno]
        for n in nodes
        if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef))
    ],
    "reasons": [
        [n.lineno, n.end_lineno, n.args[1].value]
        for n in nodes
        if isinstance(n, ast.Call)
        and isinstance(n.func, ast.Name)
        and n.func.id == "_need"
        and len(n.args) == 2
        and isinstance(n.args[1], ast.Constant)
        and isinstance(n.args[1].value, str)
        and n.args[1].value.isascii()
        and n.args[1].value.replace("_", "").isalnum()
        and n.args[1].value.isupper()
        and len(n.args[1].value) <= 96
    ],
}
write("requirements.json", json.dumps(requirements, indent=2) + "\n")
inputs = (OLD / "frozen_inputs.py").read_text(encoding="utf-8")
inputs = inputs.replace(
    "assert frozen in {Path('C:/Users/NSDAA/CRYPTO/.cache/p6-clock-r12-p').resolve(), Path('C:/Users/NSDAA/CRYPTO/.cache/p6-clock-r12-n').resolve()} and (not frozen.is_symlink()) and (not frozen.is_junction())",
    "assert frozen.is_relative_to(CACHE.resolve()) and (not frozen.is_symlink()) and (not frozen.is_junction())",
)
inputs = inputs.replace(
    "request['head'] == '3873960267e958e96ec079e6d54cd3b0cd137ede'",
    "request['head'] == requirements['expected_head']",
)
inputs = inputs.replace(
    "request['file_count'] == 2173", "request['file_count'] == requirements['expected_file_count']"
)
a = inputs.index("    text = ast.unparse(")
b = inputs.index("    return (manifest", a)
inputs = inputs[:a] + inputs[b:]
write("frozen_inputs.py", inputs)
print("UNBOUND_CACHE_PREPARATION_ONLY")
