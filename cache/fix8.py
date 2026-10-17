from pathlib import Path

p = Path("tests/unit/ctl/test_market_commands.py")
s = p.read_text(encoding="utf-8")


def sub(old: str, new: str) -> None:
    global s
    assert s.count(old) == 1, old
    s = s.replace(old, new)


sub(
    """    sentence = universe_plan().sentence()
    assert wiring.stdout_at_runtime == sentence + "\n"
    assert result.stdout.startswith(sentence + "\n")
""",
    """    printed = "\n".join(universe_plan().lines()) + "\n"
    assert wiring.stdout_at_runtime == printed
    assert result.stdout.startswith(printed)
""",
)
sub(
    """    sentence = check_plan(
        wiring.market_settings(), seconds=20, symbols=("BTCUSDT", "BTCUSD_PERP")
    ).sentence()
    assert wiring.stdout_at_runtime == sentence + "\n"
    assert result.stdout.startswith(sentence + "\n")
""",
    """    plan = check_plan(wiring.market_settings(), seconds=20, symbols=("BTCUSDT", "BTCUSD_PERP"))
    printed = "\n".join(plan.lines()) + "\n"
    assert wiring.stdout_at_runtime == printed
    assert result.stdout.startswith(printed)
    assert " ".join(plan.lines()) == plan.sentence()
""",
)
sub(
    """    assert result.stdout == universe_plan().sentence() + "\n"
""",
    """    assert result.stdout == "\n".join(universe_plan().lines()) + "\n"
""",
)
p.write_text(s, encoding="utf-8", newline="\n")
