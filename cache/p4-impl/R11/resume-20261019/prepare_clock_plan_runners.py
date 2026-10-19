"""Finite scope-only derivation of already reviewed focused runners; no execution."""
import ast
import hashlib
from pathlib import Path

HERE = Path(__file__).resolve().parent
PRODUCTION = {
    "trader_domain.clock_plan": "src/trader_domain/clock_plan.py",
    "trader_domain.clock": "src/trader_domain/clock.py",
}
UNIT_TESTS = ("tests/unit/clock/test_clock_plan.py", "tests/unit/domain/test_clock.py")
MODULES = (*UNIT_TESTS, "tests/architecture/test_tripwires.py")
TESTS = (*UNIT_TESTS, *(MODULES[2] + "::" + name for name in (
    "test_no_host_clock_read_outside_the_clock_module",
    "test_the_clock_module_really_reads_the_host_clock",
    "test_step_1b_scope_law_holds_in_src",
    "test_no_import_time_side_effect_and_no_mutable_global_in_src")))


def replace_once(text, before, after):
    assert text.count(before) == 1, before
    return text.replace(before, after, 1)


def assignment(text, name, value):
    tree = ast.parse(text)
    nodes = [n for n in tree.body if isinstance(n, ast.Assign)
             and isinstance(n.targets[0], ast.Name) and n.targets[0].id == name]
    assert len(nodes) == 1
    lines = text.splitlines(keepends=True)
    node = nodes[0]
    lines[node.lineno - 1:node.end_lineno] = [name + " = " + value + "\n"]
    return "".join(lines)


def main():
    for platform, baseline in (
        ("windows", "72fc4fb917eb2aaae9cbd49a1b8ca8387268cb5256d27f19a838a2a6af491562"),
        ("linux", "1325a35301ef6c50279837fb23d4eddb01386a3a4d2315612fb02a14b7fc6062"),
    ):
        raw = (HERE / f"check_stage_a_{platform}.py").read_bytes()
        assert hashlib.sha256(raw).hexdigest() == baseline
        text = raw.decode("utf-8").replace("\r\n", "\n")
        tree = ast.parse(text)
        old_production = ast.literal_eval(next(n.value for n in tree.body
            if isinstance(n, ast.Assign) and isinstance(n.targets[0], ast.Name)
            and n.targets[0].id == "PRODUCTION"))
        text = assignment(text, "PRODUCTION", repr(PRODUCTION))
        text = text.replace("stage-a", "clock-plan")
        if platform == "windows":
            text = assignment(text, "TESTS", repr(UNIT_TESTS))
            text = replace_once(text, "One isolated Windows run of original Stage A association tests.",
                                "One isolated Windows run of clock plan and concrete clock-read tests.")
            text = replace_once(text,
                "New original Stage A association module only;9actual production origins+1test, no phase acceptance",
                "Clock scalar plan and paired-read prerequisite only;2actual production origins+2tests, no phase acceptance")
        else:
            text = assignment(text, "TEST_MODULES", repr(MODULES))
            text = assignment(text, "TESTS", repr(TESTS))
            text = assignment(text, "NEW_FILES", "frozenset(" + repr(set(UNIT_TESTS[:1]) | {PRODUCTION["trader_domain.clock_plan"]}) + ")")
            text = replace_once(text, "for name,path in " + repr(list(old_production.items())) + ":",
                                "for name,path in " + repr(list(PRODUCTION.items())) + ":")
            for before, after in (
                ("len(tracked - NEW_FILES) != 911", "len(tracked - NEW_FILES) != 913"),
                ("expected911 canonical tracked base paths", "expected913 canonical tracked base paths"),
                ("len(result) != 913", "len(result) != 915"),
                ("expected913canonical inputs", "expected915canonical inputs"),
                (";913inputs;", ";915inputs;"),
                ("final nine-source/three-test-module", "final two-source/three-test-module"),
                ("exactly9source+3test-module", "exactly2source+3test-module"),
                ("exact9source+3test-module", "exact2source+3test-module"),
            ):
                text = replace_once(text, before, after)
            text = text.replace("original Stage A derivation association", "clock scalar plan and concrete paired read")
            text = replace_once(text, "new original Stage A producer tests plus architecture controls",
                                "new clock plan plus original domain clock tests and architecture controls")
        out = HERE / f"check_clock_plan_{platform}.py"
        with out.open("x", encoding="utf-8", newline="\n") as stream:
            stream.write(text)
        print(platform, hashlib.sha256(out.read_bytes()).hexdigest())


if __name__ == "__main__":
    main()
