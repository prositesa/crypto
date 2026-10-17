from pathlib import Path

p = Path("tests/unit/ctl/test_market_entry.py")
s = p.read_text(encoding="utf-8")
old_start = s.index("def test_python_dash_m_ctl_market_with_a_bad_word")
new = '''def test_python_dash_m_ctl_market_with_a_bad_word_prints_the_usage_and_builds_no_vault() -> None:
    env = {key: value for key, value in os.environ.items() if key != "PYTHONUTF8"}
    result = subprocess.run(
        [sys.executable, "-m", "trader.admin.ctl", "market", "bogus"],
        capture_output=True,
        text=True,
        encoding="utf-8",
        timeout=SUBPROCESS_TIMEOUT_S,
        env=env,
        check=False,
        stdin=subprocess.DEVNULL,
    )
    assert result.returncode == EXIT_USAGE
    assert result.stdout == ""
    assert "market universe" in result.stderr
    assert "market check" in result.stderr
'''
s = s[:old_start] + new
p.write_text(s, encoding="utf-8", newline="\n")
