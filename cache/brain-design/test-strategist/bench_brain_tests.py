"""Scratch benchmark (no product code): cost of the brain test shapes on this host.

1. spawn: one fake provider CLI (python -I, prints a Claude-shaped JSON result) per call.
2. ensemble property: a toy weighted vote with Fraction weights, quorum and ABSTAIN, 100 examples.
3. scoring property: a toy no-look-ahead label over a 96-bar series, 100 examples.
Hypothesis storage stays in this folder. Run: .venv/Scripts/python.exe -I <this file>
"""

import json
import subprocess
import sys
import tempfile
import time
from fractions import Fraction
from pathlib import Path

from hypothesis import HealthCheck, given, settings
from hypothesis import strategies as st
from hypothesis.configuration import set_hypothesis_home_dir

HERE = Path(__file__).resolve().parent
set_hypothesis_home_dir(HERE / "hyp")

FAKE = r'''
import json, os, sys
data = sys.stdin.read()
out = {"type": "result", "subtype": "success", "is_error": False, "result": "",
       "structured_output": {"decision": "LONG", "confidence": "0.61"},
       "session_id": "00000000-0000-0000-0000-000000000000"}
sys.stdout.write(json.dumps(out))
sys.exit(0)
'''


def bench_spawn(n: int) -> float:
    with tempfile.TemporaryDirectory() as tmp:
        script = Path(tmp) / "claude_fake.py"
        script.write_text(FAKE, encoding="utf-8")
        start = time.perf_counter()
        for _ in range(n):
            done = subprocess.run([sys.executable, "-I", str(script)], input='{"pack":1}',
                                  capture_output=True, text=True, encoding="utf-8", check=True,
                                  timeout=30)
            json.loads(done.stdout)
        return (time.perf_counter() - start) / n


VOTES = ("LONG", "SHORT", "HOLD", "NO_TRADE", "ABSTAIN")
ROLES = ("BULL", "BEAR", "RISK", "PORTFOLIO", "FINAL")


def decide(answers: list[tuple[str, str, int]], quorum: int) -> tuple[str, dict[str, Fraction]]:
    voted = [(role, vote, w) for role, vote, w in answers if vote != "ABSTAIN"]
    roles = {role for role, _, _ in voted}
    if len(voted) < quorum or "FINAL" not in roles or "RISK" not in roles:
        return "NO_DECISION", {}
    total = sum(w for _, _, w in voted)
    shares: dict[str, Fraction] = {}
    for _, vote, w in voted:
        shares[vote] = shares.get(vote, Fraction(0)) + Fraction(w, total)
    best = sorted(shares.items(), key=lambda kv: (-kv[1], kv[0]))
    if len(best) > 1 and best[0][1] == best[1][1]:
        return "NO_DECISION", shares
    return best[0][0], shares


answer = st.tuples(st.sampled_from(ROLES), st.sampled_from(VOTES), st.integers(1, 1000))


def bench_ensemble(n: int) -> float:
    @settings(max_examples=n, database=None, deadline=None, derandomize=True,
              suppress_health_check=[HealthCheck.too_slow])
    @given(st.lists(answer, min_size=0, max_size=12), st.integers(1, 6), st.randoms())
    def prop(answers: list[tuple[str, str, int]], quorum: int, rnd: object) -> None:
        a = decide(answers, quorum)
        shuffled = list(answers)
        rnd.shuffle(shuffled)  # type: ignore[attr-defined]
        assert decide(shuffled, quorum) == a
        dropped = [x for x in answers if x[1] != "ABSTAIN"]
        assert decide(dropped, quorum) == a
        if a[0] != "NO_DECISION":
            assert sum(a[1].values()) == 1

    start = time.perf_counter()
    prop()
    return time.perf_counter() - start


def label(closes: list[int], as_of: int, horizon: int) -> str:
    ref = closes[as_of]
    window = closes[as_of + 1: as_of + 1 + horizon]
    if len(window) < horizon:
        return "PENDING"
    return "UP" if window[-1] > ref else "DOWN" if window[-1] < ref else "FLAT"


def bench_scoring(n: int) -> float:
    @settings(max_examples=n, database=None, deadline=None, derandomize=True,
              suppress_health_check=[HealthCheck.too_slow])
    @given(st.lists(st.integers(1, 10**9), min_size=96, max_size=96), st.integers(0, 90),
           st.integers(1, 4), st.lists(st.integers(1, 10**9), min_size=96, max_size=96))
    def prop(closes: list[int], as_of: int, horizon: int, noise: list[int]) -> None:
        y = label(closes, as_of, horizon)
        end = as_of + horizon
        altered = closes[: end + 1] + noise[end + 1:]
        assert label(altered, as_of, horizon) == y

    start = time.perf_counter()
    prop()
    return time.perf_counter() - start


if __name__ == "__main__":
    spawn = bench_spawn(30)
    ens = bench_ensemble(100)
    sco = bench_scoring(100)
    print(json.dumps({"python": sys.version.split()[0], "platform": sys.platform,
                      "spawn_s_per_call": round(spawn, 4),
                      "ensemble_100_examples_s": round(ens, 3),
                      "scoring_100_examples_s": round(sco, 3)}))
