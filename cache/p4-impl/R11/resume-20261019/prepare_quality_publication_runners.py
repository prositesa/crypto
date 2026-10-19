"""Derive focused producer/state runners from reviewed clock runner mechanics; no tests run."""
import ast
import hashlib
from pathlib import Path

HERE = Path(__file__).resolve().parent
PRODUCTION = {
    "trader_domain.quality_publication": "src/trader_domain/quality_publication.py",
    "trader.marketdata.publisher": "src/trader/marketdata/publisher.py",
    "trader.marketdata.state": "src/trader/marketdata/state.py",
}
UNITS = tuple("tests/unit/marketdata/" + name + ".py" for name in (
    "test_quality_publication", "test_publisher", "test_view", "test_state_listing",
    "test_state_unproven", "test_state_tops", "test_state_marks", "test_state_books",
))
MODULES = (*UNITS, "tests/architecture/test_tripwires.py")
TESTS = (*UNITS, *(MODULES[-1] + "::" + name for name in (
    "test_no_host_clock_read_outside_the_clock_module",
    "test_step_1b_scope_law_holds_in_src",
    "test_no_import_time_side_effect_and_no_mutable_global_in_src",
)))


def replace_once(text, before, after):
    assert text.count(before) == 1, before
    return text.replace(before, after, 1)


def assignment(text, name, value):
    nodes = [node for node in ast.parse(text).body if isinstance(node, ast.Assign)
             and isinstance(node.targets[0], ast.Name) and node.targets[0].id == name]
    assert len(nodes) == 1
    node = nodes[0]
    lines = text.splitlines(keepends=True)
    lines[node.lineno - 1:node.end_lineno] = [name + " = " + value + "\n"]
    return "".join(lines)


for platform, digest in (
    ("windows", "0c65d61c4ddebbc70f276658a25452c33606dfd6644e6df56dccaa7f8a4464ee"),
    ("linux", "fd7f5e90ccf8ed727bc98cacb8637e46469dc0aa9a85e1c99ab24b47b471f5f0"),
):
    raw = (HERE / f"check_clock_plan_{platform}.py").read_bytes()
    assert hashlib.sha256(raw).hexdigest() == digest
    text = raw.decode("utf-8").replace("\r\n", "\n")
    old_production = ast.literal_eval(next(node.value for node in ast.parse(text).body
        if isinstance(node, ast.Assign) and isinstance(node.targets[0], ast.Name)
        and node.targets[0].id == "PRODUCTION"))
    text = assignment(text, "PRODUCTION", repr(PRODUCTION)).replace("clock-plan", "quality-publication")
    text = assignment(text, "TESTS", repr(UNITS if platform == "windows" else TESTS))
    if platform == "windows":
        text = replace_once(text, "One isolated Windows run of clock plan and concrete clock-read tests.",
            "One isolated Windows run of actual quality publication and affected producer/state tests.")
        text = replace_once(text,
            "Clock scalar plan and paired-read prerequisite only;2actual production origins+2tests, no phase acceptance",
            "Actual legacy quality producer publication;3actual production origins+8test modules, no phase acceptance")
    else:
        text = assignment(text, "TEST_MODULES", repr(MODULES))
        text = assignment(text, "NEW_FILES", "frozenset(" + repr({
            PRODUCTION["trader_domain.quality_publication"], UNITS[0]}) + ")")
        text = replace_once(text, "for name,path in " + repr(list(old_production.items())) + ":",
            "for name,path in " + repr(list(PRODUCTION.items())) + ":")
        for before, after in (
            ("len(tracked - NEW_FILES) != 913", "len(tracked - NEW_FILES) != 915"),
            ("expected913 canonical tracked base paths", "expected915 canonical tracked base paths"),
            ("len(result) != 915", "len(result) != 917"),
            ("expected915canonical inputs", "expected917canonical inputs"),
            (";915inputs;", ";917inputs;"),
            ("final two-source/three-test-module", "final three-source/nine-test-module"),
            ("exactly2source+3test-module", "exactly3source+9test-module"),
            ("exact2source+3test-module", "exact3source+9test-module"),
        ):
            text = replace_once(text, before, after)
        text = text.replace("clock scalar plan and concrete paired read", "actual legacy quality producer publication")
        text = replace_once(text,
            "new clock plan plus original domain clock tests and architecture controls",
            "new quality publication plus affected publisher/view/all five state test modules and architecture controls")
    target = HERE / f"check_quality_publication_{platform}.py"
    ast.parse(text)
    with target.open("x", encoding="utf-8", newline="\n") as stream:
        stream.write(text)
    print(platform, hashlib.sha256(target.read_bytes()).hexdigest())
