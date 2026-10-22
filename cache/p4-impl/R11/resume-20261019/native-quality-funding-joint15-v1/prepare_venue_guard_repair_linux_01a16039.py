"""Prepare exact three-file cache repair; source/AST analysis only, no product imports."""
import ast
import difflib
import hashlib
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[5]
HERE = Path(__file__).resolve().parent / "venue-guard-repair-v1"
assert ROOT.name == "CRYPTO" and not HERE.exists()
HERE.mkdir()
sha = lambda raw: hashlib.sha256(raw).hexdigest()
write = lambda path, value: path.write_bytes((json.dumps(value, indent=2) + "\n").encode("utf-8"))
si = ROOT / ".cache/si-design/linux-vault-key-20261021"
owner = si / "held-transaction-owner-next-contract-worker-01a16039-v1.json"
assert sha(owner.read_bytes()) == "f1027fe926b800c6a0800515d1a1cd2cdcffb832c136199a5c27e4c0602a4ed9"
pause_sources = [si / "atomic-writer-v1/source/src/trader_safebox/vault" / name
    for name in ("filevault.py", "composition.py", "envelope.py", "index_codec.py", "fileformat.py")]
pause = {
    "status":"SOURCE_READING_PAUSED_FOR_ROOT_VEN1_PRIORITY_NO_IMPLEMENTATION_OR_RUNTIME",
    "owner_design_sha256":sha(owner.read_bytes()),
    "read_source_pins":{p.relative_to(ROOT).as_posix():sha(p.read_bytes()) for p in pause_sources},
    "findings_so_far":[
        "No full trusted owner exists. read_index closes all FDs; kernel only consumes prepared bytes under caller-held auth/flock premises.",
        "open_index_file returns authenticated header,index,selected actual candidate. seal_index_file snapshots native selected-key/index and validates/encodes before one12-byte nonce callback; it accepts supplied generation rather than binding old+1.",
        "A future owner must retain authenticated g/native selected-key fields before transform, give transform a different detached holder, recapture returned same-namespace index, refuse g==u64max before transform/nonce, seal exactly once and never reseal/retry after storage uncertainty.",
        "Possible next conditional prep-only cache slice could append private no-I/O preparation helper+NEWtest to filevault; this remains a proposal, not authority or owner implementation. Full owner's same-FD/flock5s/shared-reader extraction cannot be bypassed.",
        "Original random96-bit index nonce source and separate16lowerhex temporary naming source must not share an extra8-byte call or derive uniqueness/currentness from generation.",
    ],
    "unresolved":"No final next-scope/API chosen. Duration source remains blocked by CLK host reads only trader_domain.clock and AR-SB-01 forbidding that import. No workaround or clock-rule edit proposed.",
    "next_when_root_restores_priority":"Finish source-pinned transform/nonce preparation contract and realistic native-AEAD/active-control test plan; no owner candidate or test execution until grant.",
    "actual_files_or_duplicate_audit_changed":False,
}
pause_path = si / "held-transform-nonce-review-progress-linux-01a16039-v1.json"
assert not pause_path.exists()
write(pause_path,pause)
paths = ["src/trader_domain/funding_history.py", "tests/architecture/test_venue_static.py", "tests/unit/domain/test_funding_history.py"]
originals = {p:(ROOT/p).read_bytes() for p in paths}
assert sha(originals[paths[0]]) == "44fc38aa3cae333aa7662d15b52f1e88d01b277aa1dfc979c54e1d44bc1b045c"
offered = {p:raw.decode("utf-8") for p,raw in originals.items()}
domain = offered[paths[0]]
domain = domain.replace("from trader_domain.market_models import MAX_INT64\n", "from trader_domain.market_models import MAX_INT64\nfrom trader_domain.venues import require_binance_segment\n",1)
before = ('    if type(venue) is not ContractVenue or venue is not ContractVenue.COIN_M:\n'
          '        raise ValueError("funding history requires COIN-M")\n')
after = ('    if type(venue) is not ContractVenue:\n'
         '        raise ValueError("funding history requires COIN-M")\n'
         '    try:\n        require_binance_segment(venue)\n'
         '    except ValueError:\n        raise ValueError("funding history requires COIN-M") from None\n'
         '    if venue is not ContractVenue.COIN_M:\n'
         '        raise ValueError("funding history requires COIN-M")\n')
assert domain.count(before)==1
offered[paths[0]] = domain.replace(before,after,1)
venue = offered[paths[1]]
old_comment = "# VEN-1: the fourteen binary branches of plan check K1, as (file, function), each guarded first."
new_comment = "# VEN-1: original14 plan K1 sites plus funding-history's explicit COIN-M restriction, guarded first."
assert venue.count(old_comment)==1
venue=venue.replace(old_comment,new_comment,1)
guard_anchor='        ("src/trader_domain/market_models.py", "stream_host_for"),\n'
assert venue.count(guard_anchor)==1
venue=venue.replace(guard_anchor,guard_anchor+'        ("src/trader_domain/funding_history.py", "_instrument"),\n',1)
count_anchor='    assert len(GUARDED_BRANCHES) == 14  # plan check K1'
assert venue.count(count_anchor)==1
venue=venue.replace(count_anchor,'    assert len(GUARDED_BRANCHES) == 15  # original14 K1 sites + funding-history guard',1)
violation_anchor='VIOLATING: list[tuple[str, str, str, str]] = [\n'
extra_negative='''    (
        "funding-history listed site without its guard",
        "src/trader_domain/funding_history.py",
        "def _instrument(venue, symbol):\\n    return venue is not ContractVenue.COIN_M\\n",
        "VEN-1",
    ),
    (
        "funding-history guard on the wrong operand",
        "src/trader_domain/funding_history.py",
        (
            "def _instrument(venue, symbol):\\n    require_binance_segment(symbol)\\n"
            "    return venue is not ContractVenue.COIN_M\\n"
        ),
        "VEN-1",
    ),
'''
assert venue.count(violation_anchor)==1
venue=venue.replace(violation_anchor,violation_anchor+extra_negative,1)
clean_anchor='CLEAN: list[tuple[str, str, str]] = [\n'
extra_clean='''    (
        "funding-history exact operand is guarded before its branch",
        "src/trader_domain/funding_history.py",
        (
            "def _instrument(venue, symbol):\\n    require_binance_segment(venue)\\n"
            "    return venue is not ContractVenue.COIN_M\\n"
        ),
    ),
'''
assert venue.count(clean_anchor)==1
venue=venue.replace(clean_anchor,clean_anchor+extra_clean,1)
offered[paths[1]]=venue
tests=offered[paths[2]]
parameter='@pytest.mark.parametrize("value", [ContractVenue.USD_M, "coin_m", None, object()])'
expanded='''@pytest.mark.parametrize(
    "value",
    [ContractVenue.USD_M, ContractVenue.BYBIT_LINEAR, ContractVenue.OKX_SWAP, "coin_m", None, object()],
)'''
assert tests.count(parameter)==1
offered[paths[2]]=tests.replace(parameter,expanded,1)
for path in paths:
    for directory,raw in (("preimages",originals[path]),("candidate",offered[path].encode("utf-8"))):
        dest=HERE/directory/path
        dest.parent.mkdir(parents=True,exist_ok=True)
        dest.write_bytes(raw)
    ast.parse(offered[path],filename=path)
    diff="".join(difflib.unified_diff(originals[path].decode("utf-8").splitlines(keepends=True),offered[path].splitlines(keepends=True),fromfile="actual/"+path,tofile="candidate/"+path))
    dest=HERE/(Path(path).name+".diff")
    dest.write_bytes(diff.encode("utf-8"))
assert all((ROOT/path).read_bytes()==raw for path,raw in originals.items())
candidate_pins={p:sha((HERE/"candidate"/p).read_bytes()) for p in paths}
write(HERE/"candidate-pins.json",candidate_pins)
write(HERE/"preimage-pins.json",{p:sha(raw) for p,raw in originals.items()})
write(HERE/"preparation.json",{
    "status":"EXACT_CACHE3_SOURCE_PREPARATION_PENDING_STATICS_NO_PRODUCT_IMPORT_OR_FUNCTIONAL_RUN",
    "candidate_pins":candidate_pins,"preimage_pins":{p:sha(raw) for p,raw in originals.items()},
    "scope":"Only native-type/explicit-guard/restrictedCOIN_M mapping, one exact guarded site14+1, original scanner bodies unchanged, two negative+one positive snippet, domain BYBIT/OKX parameters retaining original assertions.",
    "HF_active_claim":"Read current HANDOFF topNow07:43 and sameboard root01a16039/win-naji; root sole actual writer. Helper authorized cache-only repair during completed whole audits.",
    "owner_design_pause":{"path":pause_path.relative_to(ROOT).as_posix(),"sha256":sha(pause_path.read_bytes())},
    "functional_tests_collection_or_product_imports":0,"actual_edits_HF_SAME2_git_sync":False,
})
print(json.dumps({"directory":str(HERE),"candidate_pins":candidate_pins,"owner_pause_sha256":sha(pause_path.read_bytes())}))
