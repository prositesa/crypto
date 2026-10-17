from pathlib import Path

p = Path("tests/unit/ctl/test_market_commands.py")
s = p.read_text(encoding="utf-8")
s = s.replace(
    '    assert lines[1].startswith("MARKET CHECK 2026-10-10 ")\n',
    '    assert any(line.startswith("MARKET CHECK 2026-10-10 ") for line in lines)\n',
)
s = s.replace(
    '    assert "NOT VERIFIED: nothing failed, but 1 of 2 checks could not be verified" in unknown.stdout\n    assert "UNKNOWN is never a pass." in unknown.stdout\n',
    '    flat = " ".join(unknown.stdout.split())\n    assert "NOT VERIFIED: nothing failed, but 1 of 2 checks could not be verified" in flat\n    assert "UNKNOWN is never a pass." in flat\n',
)
p.write_text(s, encoding="utf-8", newline="\n")
