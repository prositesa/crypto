"""Tests of the LA-FV3 tools: verify.py, build.py and capture.py.

No venue is asked: the fixture tests read .cache/fv-fixtures and the raw runs, and the redirect test talks to a
local HTTP server on 127.0.0.1. Run from this directory:
python -I -m pytest -q --basetemp=<dir> test_tools.py
"""

from __future__ import annotations

import hashlib
import http.server
import json
import os
import pathlib
import shutil
import sys
import threading
from collections.abc import Callable, Iterator
from typing import Any, ClassVar

import pytest

TOOLS = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(TOOLS))
import build
import capture
import verify

# The data the tests read; overridable so that mutation runs of a scratch copy of the tools read the same data.
FX = pathlib.Path(os.environ.get("LA_FV3_FIXTURES", TOOLS.parents[2] / "fv-fixtures"))
RAW = pathlib.Path(os.environ.get("LA_FV3_RAW", TOOLS.parent / "LA-FV3-raw"))
RUNS = [RAW / "run1", RAW / "run2"]


def sha(b: bytes) -> str:
    return hashlib.sha256(b).hexdigest()


def plain_cuts(capd: dict[str, Any]) -> list[dict[str, Any]]:
    """The cuts of a capture parsed by build.parse, with paths and counts back as int."""
    cuts: list[dict[str, Any]] = json.loads(build.compact(capd["cuts"]))
    return cuts


def set_cuts(capd: dict[str, Any], cuts: list[dict[str, Any]]) -> None:
    """Declare cuts and keep "kept" consistent with them, as a consistent (but wrong) build would."""
    capd["cuts"] = cuts
    capd["kept"] = build.cut_text(cuts)


def rehash(fx: pathlib.Path, venue: str, fname: str, doc: dict[str, Any]) -> None:
    """Write doc and rebuild every hash and record that names it: the file, its captures, both provenance files."""
    data = (build.pretty(doc, 0, 6) + "\n").encode("utf-8")
    (fx / venue / fname).write_bytes(data)
    prov_path = fx / venue / "provenance.json"
    prov = json.loads(prov_path.read_text(encoding="utf-8"))
    meta = prov["files"][fname]
    meta["bytes"], meta["sha256"] = len(data), sha(data)
    plain = json.loads(data)
    for name, capd in doc["captures"].items():
        meta["captures"][name]["trimmed_body_sha256"] = sha(build.compact(capd["body"]).encode("utf-8"))
        if "cuts" in plain["captures"][name]:
            meta["captures"][name]["cuts"] = plain["captures"][name]["cuts"]
    pdata = (json.dumps(prov, indent=1, ensure_ascii=False) + "\n").encode("utf-8")
    prov_path.write_bytes(pdata)
    top_path = fx / "provenance.json"
    top = json.loads(top_path.read_text(encoding="utf-8"))
    top["venues"][venue]["provenance.json"] = {"bytes": len(pdata), "sha256": sha(pdata)}
    top["venues"][venue]["files"][fname] = {"bytes": len(data), "sha256": sha(data)}
    top_path.write_text(json.dumps(top, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")


def mutated(tmp_path: pathlib.Path, venue: str, fname: str, name: str, mutate: Callable[[dict[str, Any]], None]) -> pathlib.Path:
    fx = tmp_path / "fx"
    shutil.copytree(FX, fx)
    doc = build.parse((fx / venue / fname).read_bytes())
    mutate(doc["captures"][name])
    rehash(fx, venue, fname, doc)
    return fx


# ---------------------------------------------------------------- verify.py


def test_fixtures_verify_clean() -> None:
    errs, counts, _ = verify.verify(FX, RUNS)
    assert errs == []
    assert counts == {"files": 22, "captures": 78, "requests": 77}


def _drop_rate_limits(c: dict[str, Any]) -> None:
    del c["body"]["rateLimits"]


def _drop_config_ccy(c: dict[str, Any]) -> None:
    del c["body"]["data"][0]["config"][0]["ccy"]


def _edit_untrimmed_leaf(c: dict[str, Any]) -> None:
    c["body"]["lastUpdateId"] = build.RawNum("1")


def _drop_undeclared_list_element(c: dict[str, Any]) -> None:
    c["body"]["rateLimits"].pop()


def _reorder_kept_elements(c: dict[str, Any]) -> None:
    s = c["body"]["symbols"]
    s[0], s[1] = s[1], s[0]


def _drop_key_inside_dict_cut_entry(c: dict[str, Any]) -> None:
    del c["body"]["result"]["AAPLxUSD"]["altname"]


def _reorder_dict_cut_entries(c: dict[str, Any]) -> None:
    c["body"]["result"] = dict(reversed(list(c["body"]["result"].items())))


def _add_key(c: dict[str, Any]) -> None:
    c["body"]["extra"] = 1


def _wrong_counts(c: dict[str, Any]) -> None:
    cuts = plain_cuts(c)
    cuts[0]["of"] = 1
    set_cuts(c, cuts)


def _hide_drop_behind_undeclared_dict_cut(c: dict[str, Any]) -> None:
    n = len(c["body"])
    del c["body"]["rateLimits"]
    set_cuts(c, [*plain_cuts(c), {"path": [], "kind": "dict", "kept": n - 1, "of": n}])


def _declare_missing_cut(c: dict[str, Any]) -> None:
    set_cuts(c, [*plain_cuts(c), {"path": ["nope"], "kind": "list", "kept": 0, "of": 0}])


def _edit_kept_element(c: dict[str, Any]) -> None:
    c["body"]["data"][0]["state"] = "x"


def _no_cuts(c: dict[str, Any]) -> None:
    set_cuts(c, [])


def _wrong_kept_text(c: dict[str, Any]) -> None:
    c["kept"] = "result: 3 of 3 keys"


def _edit_trimmed_leaf_outside_cut(c: dict[str, Any]) -> None:
    c["body"]["serverTime"] = build.RawNum("1")


def _type_change_untrimmed(c: dict[str, Any]) -> None:
    c["body"]["bids"] = {}


def _duplicate_cut(c: dict[str, Any]) -> None:
    cuts = plain_cuts(c)
    set_cuts(c, [*cuts, cuts[0]])


MUTATIONS = [
    # (id, venue, file, capture, mutation, expected error text)
    ("a_drop_key_reviewer", "binance", "spot.json", "exchangeInfo", _drop_rate_limits, "dict keys differ"),
    ("b_drop_key_same_length_list_reviewer", "okx", "margin.json", "interest_rate_loan_quota", _drop_config_ccy, "not whole elements"),
    ("c_edit_untrimmed_leaf", "binance", "spot.json", "depth_BTCUSDT", _edit_untrimmed_leaf, "untrimmed body differs"),
    ("d_drop_undeclared_list_element", "binance", "spot.json", "exchangeInfo", _drop_undeclared_list_element, "list length 3 differs"),
    ("e_reorder_kept_elements", "binance", "spot.json", "exchangeInfo", _reorder_kept_elements, "in response order"),
    ("f_drop_key_inside_dict_cut_entry", "kraken", "spot.json", "AssetPairs_tokenized_asset", _drop_key_inside_dict_cut_entry, "entry differs"),
    ("g_reorder_dict_cut_entries", "kraken", "spot.json", "AssetPairs_tokenized_asset", _reorder_dict_cut_entries, "kept keys are not keys"),
    ("h_add_key", "okx", "spot.json", "instruments", _add_key, "extra ['extra']"),
    ("i_wrong_counts", "binance", "options.json", "exchangeInfo", _wrong_counts, "declared counts"),
    ("j_undeclared_dict_cut", "binance", "spot.json", "exchangeInfo", _hide_drop_behind_undeclared_dict_cut, "dict cut not allowed"),
    ("k_missing_cut_path", "binance", "spot.json", "exchangeInfo", _declare_missing_cut, "declared cut path not found"),
    ("l_edit_kept_element", "okx", "spot.json", "instruments", _edit_kept_element, "not whole elements"),
    ("m_trimmed_without_cuts", "binance", "spot.json", "exchangeInfo", _no_cuts, "declares no cuts"),
    ("n_kept_text_not_cuts", "kraken", "spot.json", "AssetPairs_tokenized_asset", _wrong_kept_text, "is not the text of the cuts"),
    ("o_edit_trimmed_leaf_outside_cut", "binance", "spot.json", "exchangeInfo", _edit_trimmed_leaf_outside_cut, "serverTime value differs"),
    ("p_type_change_untrimmed", "binance", "spot.json", "depth_BTCUSDT", _type_change_untrimmed, "untrimmed body differs"),
    ("q_duplicate_cut", "okx", "margin.json", "interest_rate_loan_quota", _duplicate_cut, "two cuts declare the same path"),
]


@pytest.mark.parametrize(("venue", "fname", "name", "mutate", "expected"), [m[1:] for m in MUTATIONS], ids=[m[0] for m in MUTATIONS])
def test_verify_catches_consistently_rehashed_mutation(tmp_path: pathlib.Path, venue: str, fname: str, name: str, mutate: Callable[[dict[str, Any]], None], expected: str) -> None:
    errs, _, _ = verify.verify(mutated(tmp_path, venue, fname, name, mutate), RUNS)
    assert any(expected in e for e in errs), errs


def test_verify_catches_unhashed_edit(tmp_path: pathlib.Path) -> None:
    fx = tmp_path / "fx"
    shutil.copytree(FX, fx)
    path = fx / "okx" / "inverse.json"
    path.write_bytes(path.read_bytes().replace(b'"BTC-USD-SWAP"', b'"BTC-USD-SWAQ"', 1))
    errs, _, _ = verify.verify(fx, RUNS)
    assert "okx/inverse.json sha/bytes mismatch" in errs


def test_verify_catches_cross_host_final_url(tmp_path: pathlib.Path) -> None:
    run = tmp_path / "run2"
    shutil.copytree(RUNS[1], run)
    idx = json.loads((run / "index.json").read_text(encoding="utf-8"))
    idx["requests"][0]["final_url"] = "https://elsewhere.example/v5/market/delivery-price"
    (run / "index.json").write_text(json.dumps(idx), encoding="utf-8")
    errs, _, _ = verify.verify(FX, [RUNS[0], run])
    assert any("answered from another host" in e for e in errs), errs


# ---------------------------------------------------------------- build.py


def test_build_reproduces_the_fixtures(tmp_path: pathlib.Path) -> None:
    out = tmp_path / "out"
    assert build.main([str(out), *map(str, RUNS)]) == 0
    built = sorted(p.relative_to(out) for p in out.rglob("*.json"))
    assert built == sorted(p.relative_to(FX) for p in FX.rglob("*.json"))
    for rel in built:
        if rel != pathlib.Path("provenance.json"):
            assert (out / rel).read_bytes() == (FX / rel).read_bytes(), rel
    top_new = json.loads((out / "provenance.json").read_text(encoding="utf-8"))
    top_old = json.loads((FX / "provenance.json").read_text(encoding="utf-8"))
    top_new.pop("built_utc")
    top_old.pop("built_utc")
    assert top_new == top_old


def _top() -> dict[str, Any]:
    top: dict[str, Any] = json.loads((FX / "provenance.json").read_text(encoding="utf-8"))
    return top


def _fixture(venue: str, product: str) -> dict[str, Any]:
    doc: dict[str, Any] = json.loads((FX / venue / f"{product}.json").read_text(encoding="utf-8"))
    return doc


def test_trim_rule_names_the_dict_cut() -> None:
    rules = _top()["rules"]
    assert rules["dict_cuts"] == ["kraken/spot.json:AssetPairs_tokenized_asset at result"]
    assert "only list lengths cut" not in rules["trim"]
    assert "dict-map cuts" in rules["trim"]


def test_cap_is_per_venue_and_product_file() -> None:
    top = _top()
    assert "max_venue_bytes" not in top["rules"]
    sizes = {f"{v}/{f}": m["bytes"] for v, info in top["venues"].items() for f, m in info["files"].items()}
    assert max(sizes.values()) <= build.MAX_FILE_BYTES == 300_000
    assert top["venues"]["binance"]["files_bytes_total"] > 300_000  # allowed: the cap is per (venue, product) file


def test_option_chains_whole_except_okx() -> None:
    assert build.OPTION_WINDOW == {"binance": None, "bybit": None, "okx": 15, "kraken": None}
    c = build.Ctx(RUNS)
    exp = c.selection["run1.binance_options"]["expiry_ms"]
    raw_chain = {s["symbol"] for s in json.loads((RUNS[0] / "binance" / "B07_options_exchangeInfo.body").read_bytes())["optionSymbols"] if s["underlying"] == "BTCUSDT" and s["expiryDate"] == exp}
    for name in ("exchangeInfo", "mark", "ticker"):
        body = _fixture("binance", "options")["captures"][name]["body"]
        rows = body["optionSymbols"] if name == "exchangeInfo" else body
        assert {r["symbol"] for r in rows if r["symbol"].startswith("BTC-")} == raw_chain, name
    assert len(raw_chain) == 102
    by = _fixture("bybit", "options")["captures"]
    assert by["tickers_BTC_30OCT26"]["trimmed"] is False
    assert len(by["tickers_BTC_30OCT26"]["body"]["result"]["list"]) == 100
    assert sum(1 for r in by["instruments_BTC"]["body"]["result"]["list"] if "-30OCT26-" in r["symbol"]) == 100
    okx = _fixture("okx", "options")["captures"]
    assert okx["opt_summary_BTC-USD_UM"]["kept"] == "data: 30 of 96"
    kr = _fixture("kraken", "options")["captures"]["instruments_options"]
    assert "the whole chain of that expiry (13 strikes)" in kr["trim"]


def _synthetic_run(tmp_path: pathlib.Path, rec_extra: dict[str, Any], index_extra: dict[str, Any]) -> pathlib.Path:
    run = tmp_path / "synthetic"
    run.mkdir()
    rec = {
        "id": "X01",
        "venue": "okx",
        "method": "GET",
        "url": "https://www.okx.com/api/v5/public/time",
        "request_headers": {"Accept": "application/json", "Accept-encoding": "gzip", "User-agent": "t"},
        "http_status": 200,
        **rec_extra,
    }
    idx = {"finished_utc": "2026-10-23T00:00:00.000Z", "blocked_venues": {}, "selection": {}, "requests": [rec], **index_extra}
    (run / "index.json").write_text(json.dumps(idx), encoding="utf-8")
    return run


SCRIPTS = {"scripts_sha256": {"capture.py": "0" * 64}, "scripts_hashed_utc": "2026-10-23T00:00:00.000Z"}


def test_build_refuses_redirect_to_another_host(tmp_path: pathlib.Path) -> None:
    run = _synthetic_run(tmp_path, {"final_url": "https://my.okx.com/api/v5/public/time"}, SCRIPTS)
    with pytest.raises(SystemExit, match="not from the requested host"):
        build.Ctx([run])


def test_build_accepts_final_url_on_the_requested_host(tmp_path: pathlib.Path) -> None:
    run = _synthetic_run(tmp_path, {"final_url": "https://www.okx.com/api/v5/public/time?x=1"}, SCRIPTS)
    c = build.Ctx([run])
    assert c.indexes[0]["final_url_recorded"] is True
    assert c.indexes[0]["capture_scripts_sha256"] == {"capture.py": "0" * 64}
    assert c.indexes[0]["capture_scripts_source"].startswith("index.json scripts_sha256")


def test_build_refuses_a_run_without_a_record_of_its_scripts(tmp_path: pathlib.Path) -> None:
    run = _synthetic_run(tmp_path, {}, {})
    with pytest.raises(SystemExit, match="no record of the scripts"):
        build.Ctx([run])


def test_old_runs_take_their_scripts_from_the_as_run_copies() -> None:
    c = build.Ctx(RUNS)
    run1, run2 = c.indexes
    assert run1["final_url_recorded"] is False
    assert run1["capture_scripts_sha256"] == {"capture.py": "d7190ab78df26f1944e4e9479963d05c76b58287cfdfe028a5e1597c49f3a7b0"}
    assert run2["capture_scripts_sha256"]["followup.py"] == "5ab275587e6a321070dae05543522011e2cf4aab61ad52dfe2b689c2b1f844ce"
    assert "as-run/run2" in run2["capture_scripts_source"]


def test_build_refuses_an_as_run_copy_that_differs_from_its_evidence(tmp_path: pathlib.Path, monkeypatch: pytest.MonkeyPatch) -> None:
    as_run = tmp_path / "as-run"
    shutil.copytree(build.AS_RUN, as_run)
    (as_run / "run1" / "capture.py").write_bytes(b"# edited\n")
    monkeypatch.setattr(build, "AS_RUN", as_run)
    with pytest.raises(SystemExit, match="does not match"):
        build.Ctx(RUNS)


# ---------------------------------------------------------------- capture.py


def test_capturer_hashes_its_scripts_when_it_starts(tmp_path: pathlib.Path) -> None:
    script = tmp_path / "s.py"
    script.write_bytes(b"first\n")
    raw = tmp_path / "raw"
    raw.mkdir()
    c = capture.Capturer(raw, scripts=[script])
    script.write_bytes(b"edited after the start\n")
    c.save()
    idx = json.loads((raw / "index.json").read_text(encoding="utf-8"))
    assert idx["scripts_sha256"] == {"s.py": sha(b"first\n")}
    assert idx["scripts_hashed_utc"] <= idx["finished_utc"]


def test_capturer_default_scripts_include_the_capture_module(tmp_path: pathlib.Path) -> None:
    c = capture.Capturer(tmp_path)
    assert c.scripts_sha256["capture.py"] == sha((TOOLS / "capture.py").read_bytes())


class _Redirects(http.server.BaseHTTPRequestHandler):
    ROUTES: ClassVar[dict[str, tuple[int, str | None]]] = {"/start": (302, "/end"), "/end": (200, None), "/lost": (302, "/gone"), "/gone": (404, None)}

    def do_GET(self) -> None:
        code, location = self.ROUTES.get(self.path, (500, None))
        body = b'{"ok":1}'
        self.send_response(code)
        if location:
            self.send_header("Location", location)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, *args: Any) -> None:
        pass


@pytest.fixture
def local_server(monkeypatch: pytest.MonkeyPatch) -> Iterator[str]:
    monkeypatch.setenv("no_proxy", "*")
    server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), _Redirects)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        yield f"http://127.0.0.1:{server.server_address[1]}"
    finally:
        server.shutdown()
        server.server_close()
        thread.join()


def test_capturer_records_the_url_that_answered(tmp_path: pathlib.Path, local_server: str) -> None:
    c = capture.Capturer(tmp_path)
    assert c.get("local", "T01", local_server + "/start") == {"ok": 1}
    c.get("local", "T02", local_server + "/lost")
    ok, lost = c.records
    assert (ok["url"], ok["final_url"], ok["http_status"]) == (local_server + "/start", local_server + "/end", 200)
    assert (lost["url"], lost["final_url"], lost["http_status"]) == (local_server + "/lost", local_server + "/gone", 404)
