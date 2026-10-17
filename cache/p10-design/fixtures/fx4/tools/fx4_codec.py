"""FX-4 column codec (lane P0-5, scratch; stdlib only). Lossless for Binance kline rows.

Why: the crash days as plain JSON rows are about 2 MB gzipped, more than half of the 3.5 MB fixture budget of
Phases 10-11 (plan L11). Stored by column, with each decimal column as integer steps of one fixed scale and delta
encoded, the same values gzip to a fraction of that. The Phase 3 fixture weekend.json.gz already stores its mark
arrays by column, so the shape is not new to the suite.

Encoding of one series (a list of rows that share a field layout and have contiguous 60,000 ms open times):
    {"first_open_ms": int, "bars": int, "step_ms": 60000,
     "fields": [name, ...],                       # the field names after open_ms
     "cols": {name: {"kind": "dec", "scale": s, "first": int, "d": [delta, ...]}    # value = (first + cumsum) / 10**s
                  | {"kind": "int", "first": int, "d": [delta, ...]}
                  | {"kind": "str", "v": [str, ...]}}}                              # fallback, never used so far
A "dec" column is used only when every string of the column has exactly s digits after the point, so decoding
gives back the exact original string (format(Decimal, "f") of the integer scaled by s, with s digits kept).

Self-test: C:/Python314/python.exe -I fx4_codec.py
"""

from __future__ import annotations

import sys
from decimal import Decimal

STEP_MS = 60_000


def _scale(s: str) -> int:
    return len(s.split(".", 1)[1]) if "." in s else 0


def _to_int(s: str, scale: int) -> int:
    neg = s.startswith("-")
    body = s[1:] if neg else s
    whole, _, frac = body.partition(".")
    v = int(whole + frac.ljust(scale, "0")) if (whole + frac) else 0
    return -v if neg else v


def _from_int(v: int, scale: int) -> str:
    neg = v < 0
    a = -v if neg else v
    if scale == 0:
        out = str(a)
    else:
        digits = str(a).rjust(scale + 1, "0")
        out = digits[:-scale] + "." + digits[-scale:]
    return "-" + out if neg else out


def _deltas(vals: list[int]) -> tuple[int, list[int]]:
    first = vals[0]
    return first, [b - a for a, b in zip(vals, vals[1:])]


def _undelta(first: int, d: list[int]) -> list[int]:
    out = [first]
    for x in d:
        out.append(out[-1] + x)
    return out


def encode_series(rows: list[list], fields: list[str]) -> dict:
    """rows: [[open_ms, f1, f2, ...], ...]; fields: names of f1.. (len(row) - 1 names)."""
    if not rows:
        return {"first_open_ms": None, "bars": 0, "step_ms": STEP_MS, "fields": fields, "cols": {}}
    t = [r[0] for r in rows]
    for a, b in zip(t, t[1:]):
        if b - a != STEP_MS:
            raise ValueError(f"open times not contiguous at {a}")
    cols: dict = {}
    for i, name in enumerate(fields, start=1):
        col = [r[i] for r in rows]
        if all(isinstance(x, int) and not isinstance(x, bool) for x in col):
            first, d = _deltas(col)
            cols[name] = {"kind": "int", "first": first, "d": d}
            continue
        if all(isinstance(x, str) for x in col):
            scales = {_scale(x) for x in col}
            ok = len(scales) == 1 and all(x.replace(".", "", 1).lstrip("-").isdigit() for x in col)
            if ok:
                sc = scales.pop()
                ints = [_to_int(x, sc) for x in col]
                if all(_from_int(v, sc) == x for v, x in zip(ints, col)):
                    first, d = _deltas(ints)
                    cols[name] = {"kind": "dec", "scale": sc, "first": first, "d": d}
                    continue
        cols[name] = {"kind": "str", "v": col}
    return {"first_open_ms": t[0], "bars": len(rows), "step_ms": STEP_MS, "fields": fields, "cols": cols}


def decode_series(enc: dict) -> list[list]:
    n = enc["bars"]
    if n == 0:
        return []
    t = [enc["first_open_ms"] + i * enc["step_ms"] for i in range(n)]
    cols = []
    for name in enc["fields"]:
        c = enc["cols"][name]
        if c["kind"] == "int":
            cols.append(_undelta(c["first"], c["d"]))
        elif c["kind"] == "dec":
            cols.append([_from_int(v, c["scale"]) for v in _undelta(c["first"], c["d"])])
        else:
            cols.append(list(c["v"]))
    return [[t[i]] + [col[i] for col in cols] for i in range(n)]


def _self_test() -> int:
    fails = 0

    def check(name: str, cond: bool) -> None:
        nonlocal fails
        print(("PASS " if cond else "FAIL ") + name)
        if not cond:
            fails += 1

    rows = [
        [1584000000000, "7911.43", "7911.43", "7900.00", "7905.11", "12.345", 99, "0.00"],
        [1584000060000, "7905.11", "7950.00", "7801.10", "7949.99", "0.001", 100, "0.10"],
        [1584000120000, "7949.99", "7949.99", "7949.99", "7949.99", "0.000", 0, "-1.50"],
    ]
    enc = encode_series(rows, ["o", "h", "l", "c", "v", "n", "x"])
    check("round trip exact, strings and ints", decode_series(enc) == rows)
    check("decimal columns use the dec kind", all(enc["cols"][k]["kind"] == "dec" for k in ("o", "h", "l", "c", "v", "x")))
    check("integer column uses the int kind", enc["cols"]["n"]["kind"] == "int")
    mixed = [[0, "1.5"], [60000, "1.50"]]
    e2 = encode_series(mixed, ["p"])
    check("mixed scales fall back to str and stay exact", e2["cols"]["p"]["kind"] == "str" and decode_series(e2) == mixed)
    try:
        encode_series([[0, "1"], [120000, "1"]], ["p"])
        check("a gap in open times is refused", False)
    except ValueError:
        check("a gap in open times is refused", True)
    check("_from_int pads leading zeros", _from_int(5, 3) == "0.005" and _from_int(-5, 3) == "-0.005")
    check("value equality as Decimal", Decimal(_from_int(_to_int("0.0001016", 7), 7)) == Decimal("0.0001016"))
    check("empty series", decode_series(encode_series([], ["p"])) == [])
    print("fx4_codec self-test:", "ALL PASS" if fails == 0 else f"{fails} FAILED")
    return 1 if fails else 0


if __name__ == "__main__":
    sys.exit(_self_test())
