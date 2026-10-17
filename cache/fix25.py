from pathlib import Path

p = Path("tests/unit/ctl/test_market_render.py")
s = p.read_text(encoding="utf-8")
marker = "# --- the wait notice"
new_tests = '''def hostile_report() -> PreflightReport:
    """A report whose text carries what a console must never receive: non-ASCII and control codes."""
    return PreflightReport(
        subject="test",
        created_utc_ns=healthy_facts().created_utc_ns,
        checks=(
            CheckResult(
                check_id="T.hostile",
                title="symbol \u5e01\u5b89 under test",
                status=CheckStatus.WARN,
                observed="\u5e01\u5b89\u4eba\u751fUSDT \x1b[31mred\x1b[0m",
                required="\u9f99\u867eUSDT",
                detail="\u725b\u6765 \x07",
            ),
        ),
    )


def test_the_last_step_makes_any_text_of_a_check_safe_for_the_console() -> None:
    lines = render.check_report_lines(healthy_facts(), hostile_report(), show_all=False)
    assert all(line.isascii() and line.isprintable() for line in lines)
    text = "\n".join(lines)
    assert "\\u5e01\\u5b89\\u4eba\\u751fUSDT" in text
    assert "\x1b" not in text
    assert "?[31mred?[0m" in text


def test_the_universe_report_makes_any_text_of_a_check_safe_too() -> None:
    lines = render.universe_report_lines(
        healthy_facts(), hostile_report(), families=frozenset(), failures=[("USD_M listing", "\u5e01")]
    )
    assert all(line.isascii() and line.isprintable() for line in lines)
    assert "\\u5e01" in "\n".join(lines)


'''
assert s.count(marker) == 1
s = s.replace(marker, new_tests + marker)
p.write_text(s, encoding="utf-8", newline="\n")

p = Path("tests/unit/ctl/test_market_real_wiring.py")
s = p.read_text(encoding="utf-8")
marker = "def test_the_rest_client_the_rate_sink_and_the_pool_probe_share_one_budget("
new_test = '''def test_a_hub_that_a_failing_block_left_running_is_stopped_by_the_wiring() -> None:
    async def main() -> None:
        with loopback_rig() as rig:
            serve_the_captured_bodies(rig)
            wiring = loopback_wiring(rig)
            with pytest.raises(RuntimeError, match="boom"):
                async with wiring.runtime(SystemClock()) as runtime:
                    await runtime.hub.start()
                    await asyncio.sleep(0.3)  # the jobs are under way, the first reads are made
                    assert runtime.hub.running
                    assert runtime.hub.live_tasks > 0
                    raise RuntimeError("boom")
            assert not runtime.hub.running
            assert runtime.hub.live_tasks == 0
            assert runtime.hub.leaked_tasks == 0

    asyncio.run(main())
    gc.collect()


'''
assert s.count(marker) == 1
s = s.replace(marker, new_test + marker)
p.write_text(s, encoding="utf-8", newline="\n")
