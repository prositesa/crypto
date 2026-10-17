"""Which mutants does the ENGINEER's suite (before this review's added tests) let through? Builds work_eng/ with the
current test file minus the tests this review added, then runs the mutants of mutate.py that touch the engineer's
code (the mutants of this review's own fixes are skipped). Offline; touches only this folder."""

import ast
import shutil
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import mutate  # noqa: E402

ADDED = {"test_a_listing_after_a_reconnect_goes_to_the_new_connection_only",
         "test_backoff_restarts_only_after_a_connection_that_lasted_30_s",
         "test_binance_backoff_restarts_at_1_s_on_every_connect",
         "test_a_listing_that_arrives_during_the_sends_is_subscribed",
         "test_a_pause_stops_a_request_already_waiting_for_its_slot",
         "test_the_floor_coins_are_the_13_of_the_plan",
         "test_two_rollovers_in_a_row_gzip_one_file_at_a_time",
         "MainWiringTests"}
REVIEW_ONLY = ("M07", "M20", "M21", "M22", "M28", "M53", "M59")  # mutants of this review's own fixes

source = (HERE / "work" / "tests" / "test_tape_recorder.py").read_text(encoding="utf-8")
lines = source.splitlines(keepends=True)
drop = []
for node in ast.walk(ast.parse(source)):
    if isinstance(node, (ast.FunctionDef, ast.ClassDef)) and node.name in ADDED:
        start = min([node.lineno] + [d.lineno for d in getattr(node, "decorator_list", [])])
        drop.append((start - 1, node.end_lineno))
for start, end in sorted(drop, reverse=True):
    del lines[start:end]
text = "".join(lines)
for old, new in [
    ('                instrument("PF_XBTUSDT"), instrument("XPF_XBTUSD"),\n', ""),
    ('        refused_with_list = {"retCode": 10002, "retMsg": "x", "result": {"list": [{"symbol": "X"}]}, "time": 2}\n', ""),
    ('[self.BY, refused, refused_with_list, tr.http.client.IncompleteRead(b"")]', '[self.BY, refused, tr.http.client.IncompleteRead(b"")]'),
    ('["https://api.bybit.com/v5/market/tickers?category=linear"] * 4', '["https://api.bybit.com/v5/market/tickers?category=linear"] * 3'),
]:
    assert text.count(old) == 1, old
    text = text.replace(old, new)

eng = HERE / "work_eng"
shutil.rmtree(eng, ignore_errors=True)
shutil.copytree(HERE / "work", eng, ignore=shutil.ignore_patterns("__pycache__"))
(eng / "tests" / "test_tape_recorder.py").write_text(text, encoding="utf-8", newline="\n")
mutate.WORK = eng
passed, _, tail = mutate.run(mutate.ORIG)
print(f"engineer suite on the reviewed code: {'green' if passed else 'RED'} ({tail})")
survivors = []
for name, edits in mutate.MUTATIONS:
    if name.startswith(REVIEW_ONLY):
        continue
    mutated = mutate.ORIG
    for old, new in edits:
        mutated = mutated.replace(old, new)
    ok, _, _ = mutate.run(mutated)
    if ok:
        survivors.append(name)
print(f"{len(survivors)} survivors of the engineer's suite:")
for name in survivors:
    print("  ", name)
shutil.rmtree(eng, ignore_errors=True)
