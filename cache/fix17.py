from pathlib import Path


def edit(path: str, pairs: list[tuple[str, str]]) -> None:
    p = Path(path)
    s = p.read_text(encoding="utf-8")
    for old, new in pairs:
        assert s.count(old) == 1, (path, old, s.count(old))
        s = s.replace(old, new)
    p.write_text(s, encoding="utf-8", newline="\n")


edit(
    "tests/unit/ctl/test_market_commands.py",
    [
        (
            "def test_the_universe_reads_only_the_listings_the_books_and_the_time_and_leaves_the_hub_stopped() -> (\n    None\n):\n",
            "def test_the_universe_reads_five_things_and_leaves_the_hub_stopped() -> None:\n",
        ),
        (
            '    """The healthy facts with the Chinese-named symbols STALE (so they are listed) and watched."""\n    from dataclasses import replace\n\n    from tests.unit.marketcheck.support import input_verdict, scored_verdict\n    from trader_domain.market_quality import DataState, InputKind\n\n',
            '    """The healthy facts with the Chinese-named symbols STALE (so they are listed) and watched."""\n',
        ),
        ("    class Boom(Exception):\n        pass\n", "    class BoomError(Exception):\n        pass\n"),
        ("        raise Boom\n", "        raise BoomError\n"),
        ('    assert "unexpected Boom" in result.stderr\n', '    assert "unexpected BoomError" in result.stderr\n'),
        ("import re\nfrom decimal import Decimal\n", "import re\nfrom dataclasses import replace\nfrom decimal import Decimal\n"),
        (
            "from tests.unit.marketcheck.support import healthy_facts\n",
            "from tests.unit.marketcheck.support import healthy_facts, input_verdict, scored_verdict\n",
        ),
        (
            "from trader_domain.market_ports import MarketRestError, MarketRestFault\n",
            "from trader_domain.market_ports import MarketRestError, MarketRestFault\nfrom trader_domain.market_quality import DataState, InputKind\n",
        ),
    ],
)
edit(
    "tests/unit/ctl/test_market_plan.py",
    [('    with pytest.raises(ValueError, match="plan|connections"):\n', '    with pytest.raises(ValueError, match=r"plan|connections"):\n')],
)
edit(
    "tests/unit/ctl/test_market_render.py",
    [
        (
            '    facts = universe_facts()\n    from trader.admin.ctl.market import universe_report\n\n    lines = ',
            "    facts = universe_facts()\n    lines = ",
        ),
        (
            "    facts = universe_facts()\n    from trader.admin.ctl.market import universe_report\n\n    report = universe_report(facts)\n",
            "    facts = universe_facts()\n    report = universe_report(facts)\n",
        ),
        (
            "    usdm = listing_of(\"fapi\")\n    from tests.unit.marketcheck.support import top_of\n\n",
            "    usdm = listing_of(\"fapi\")\n",
        ),
        (
            "    scored_verdict,\n)\n",
            "    scored_verdict,\n    top_of,\n)\n",
        ),
        (
            "from trader.admin.ctl import market_render as render\n",
            "from trader.admin.ctl import market_render as render\nfrom trader.admin.ctl.market import universe_report\n",
        ),
        (
            '            "NOT VERIFIED: nothing failed, but 1 of 2 checks could not be verified "\n            "(1 PASS, 1 UNKNOWN). UNKNOWN is never a pass.",\n',
            '            (\n                "NOT VERIFIED: nothing failed, but 1 of 2 checks could not be verified "\n                "(1 PASS, 1 UNKNOWN). UNKNOWN is never a pass."\n            ),\n',
        ),
    ],
)
