"""Narrow source-only contract addendum; no product imports or implementation."""
import ast
import hashlib
import json
from pathlib import Path

H = Path(__file__).resolve().parent
ROOT = Path("C:/Users/NSDAA/CRYPTO")
OUT = H / "defining-birth-seal-handoff-addendum-independent-r11-v1.json"
sha = lambda p: hashlib.sha256(p.read_bytes()).hexdigest()
read = lambda p: json.loads(p.read_bytes())
assert not OUT.exists()
basis = {
    "contract-worker-v2.json": "0a4546aa38af3c4ca3719af302b8160e5ae342f30d6b15923b148547c8195e1a",
    "contract-pregrant-root-review-v2.json": "abb3ac63b7d6007cb49967882317661345232cffaa52e9fda29fe66173bbea0a",
    "defining-birth-boundary-independent-peer-r11-v1.json": "7ecf232d7ded3b3a991117efdeda77d2b0848f3374e7971729e665f697b115a9",
    "clock-choice-compatibility-worker-v1.json": "d1b5ea18e63ba7d2a25f2991c7f0002359ba899caacb64a382ae6dcccd41724c",
}
assert all(sha(H / p) == digest for p, digest in basis.items())
compat = read(H / "clock-choice-compatibility-worker-v1.json")
pins = compat["source_pins_and_AST_anchors"]
assert len(pins) == 21 and sum(len(row["anchors"]) for row in pins.values()) == 50
assert all(sha(ROOT / p) == row["sha256"] for p, row in pins.items())
selected = {
    "src/trader_domain/funding_history.py": ["_instrument", "_time", "_number", "FundingHistoryRow", "FundingHistoryRow.__post_init__"],
    "src/trader/adapters/binance/parsing.py": ["ParseFailure", "ParseFailure.__init__", "required"],
    "src/trader_domain/venues.py": ["_segment", "venue_of", "require_binance_segment"],
    "src/trader/adapters/binance/parse_market_rest.py": ["_funding_history_row", "parse_coin_m_funding_history"],
}
anchors = {}
for p, names in selected.items():
    raw = (ROOT / p).read_bytes()
    tree = ast.parse(raw)
    anchors[p] = {"sha256": sha(ROOT / p), "anchors": {}}
    for name in names:
        nodes = tree.body
        for part in name.split("."):
            node = next(n for n in nodes if isinstance(n, (ast.FunctionDef, ast.ClassDef)) and n.name == part)
            nodes = node.body
        anchors[p]["anchors"][name] = {"line": node.lineno, "end_line": node.end_lineno,
            "AST_sha256": hashlib.sha256(ast.dump(node, include_attributes=False).encode()).hexdigest()}
dataclasses_path = Path("C:/Python314/Lib/dataclasses.py")
assert sha(dataclasses_path) == "a4eddfc34cbe8e34f636e5c726ec93760cb2368b66f963d5d24a90a79c04d275"
assert "{self_name}.{_POST_INIT_NAME}({params_str})" in dataclasses_path.read_text()
report = {
    "status": "SOURCE_ONLY_DEFINING_BIRTH_SEAL_HANDOFF_REMAINS_OPEN_NO_IMPLEMENTATION_GRANT",
    "basis_pins": basis,
    "existing_compatibility_inventory_reuse": {"current21_raw_sha256_exact": True, "existing50_AST_anchors_reused_not_rescanned_as_closure": True,
        "new_semantic_read_scope_only": list(selected), "narrow_source_anchors": anchors},
    "actual_source_facts": [
        "FundingHistoryRow is a frozen/slots/kw_only dataclass. Its source __post_init__ dynamically calls funding_history module globals _instrument/_time/_number; _instrument dynamically uses imported ContractVenue, require_binance_segment and representation bounds.",
        "The original CPython3.14 dataclass generator makes __init__ call self.__post_init__ dynamically. Holding the generated __init__ function does not hold the original post-init descriptor or its transitive helper operations.",
        "parse_market_rest imports FundingHistoryRow as an ordinary class alias and calls that alias during _funding_history_row. No current defining-birth witness or original owner-to-parser metadata handoff exists.",
        "parsing.required loads ParseFailure on its missing-field branch; ParseFailure.__init__ loads _SAFE_LOCATION and _FAILURE_TEXT_MAX_CHARS, then builds a sanitized fixed exception. venues.require_binance_segment loads _segment/BINANCE_SEGMENTS and its error path uses venue_of and _VENUE_OF_SEGMENT. These roots have their own defining owners.",
    ],
    "CPython_generator_basis": {"path": str(dataclasses_path), "sha256": sha(dataclasses_path), "line": 707,
        "fact": "Generated init uses self.__post_init__; no import/runtime observation of a generated function performed here."},
    "necessary_defining_capture_NOT_existing_or_a_capability": {
        "funding_history_owner": [
            "After the actual final original dataclass decorators have returned, a pure owner-local metadata capture must retain exact FundingHistoryRow class identity, generated __init__, original __post_init__, relevant original member descriptors/layout and constructor defaults/kwdefaults/closure operands. No model instantiation or host Clock read at capture.",
            "Retain original _instrument/_time/_number callable identities and their defining namespace identities plus the finite executed original global/default/closure/EXCEPT roots. Request/Page/Observation construction needs its corresponding original roots if later claimed as protected; Row alone does not close B13/B14.",
            "Mutable namespace/default containers require original container identity AND detached finite key/value entries. A mappingproxy/reference to a dict is not immutable backing storage. Native key shape must be checked without offered protocols before any lookup/traversal.",
            "This is immutable metadata/fixed private closure capture, not a registry, currentness flag, source token, qualified DTO, copied financial validator or public constructor authority.",
        ],
        "parsing_owner": "Pure defining capture must precede its first import return for original required, ParseFailure class/__init__, sanitizer object/limit and the actual executed error/super/exception roots. Capturing these later from parser globals misses pre-parser substitution.",
        "venues_owner": "Pure defining capture must precede its first import return for original require_binance_segment, _segment, venue_of, original exact finite BINANCE_SEGMENTS/_VENUE_OF_SEGMENT keys and values, and original enum/type/error roots. Copy no policy and import no upper layer.",
        "execution_edge_limit": "Metadata capture does not freeze a dataclass class. A later native construction must verify/hold its original operation before every claimed protected dispatch; generated init still performs a live post-init lookup. Do not claim a check-plus-live-dispatch is atomic against unrestricted class mutation, or silently change old DTO generic constructor semantics. Any new closed native construction operation needs its own exact source review; none is designed/implemented by this addendum.",
    },
    "handoff_countermodel_not_executed": [
        "Canonical DTO owner completes defining birth and hypothetically stores original seal S. A later ordinary application class mutation substitutes Row.__post_init__ before the parser/native consumer is imported.",
        "If downstream retains actual S from birth, comparison can reject that substitution before the donor executes. This repairs the original validator countermodel only conditionally on real seal custody.",
        "If downstream instead trusts the CURRENT owner module seal alias/getter, ordinary post-birth application namespace mutation may substitute that route too. A native tuple/current-graph-equality design can then capture the donated post-init as its baseline. This requires no custom loader, sys.modules rewrite, code/cell edit or alternate DTO class.",
        "Checking the alias/getter name, native tuple shape, module path, code/source SHA or current class equality does not supply the missing retained birth witness. This countermodel targets self-authentication from a current namespace, not every possible future private closure design.",
    ],
    "minimal_legitimate_owner_sequencing_CONDITIONAL_not_current": [
        {"step": 1, "requirement": "Root must explicitly choose a canonical bootstrap trust interval or another separately reviewed original witness. Current sources have no original retained witness covering an owner that was already loaded and then mutated before its consumer import. Do not relabel that historical gap as trusted capture."},
        {"step": 2, "requirement": "For a prospective canonical bootstrap choice, the trusted interval must include each named defining owner AND its application dependency birth, pure seal creation after final definitions, and immediate original downstream retention BEFORE the first untrusted callback/import-order donation window. This is an explicit change/clarification of the timeline premise requiring root decision, not a new existing guarantee."},
        {"step": 3, "requirement": "Keep imports downward: L0 owners expose only pure defining metadata; L1 original parser/native composition retains exact seals privately during the approved interval; L2 factory/wiring passes the same references directly to the actual original per-instance owner before custom callbacks. No L0 import of parser/admin, import-time binder mutation, ambient table, global registry or caller-supplied capability."},
        {"step": 4, "requirement": "The resulting native owner must carry the held exact seal references across later imports/callbacks. It must not reacquire current module aliases/getters on each request. If the original owner was preloaded without that trusted capture, leave native qualification unavailable and retain generic unqualified FACTS9 behavior; do not reload/copy modules, fabricate a new root or create a second business owner."},
        {"step": 5, "requirement": "Before a protected constructor/validator/error path, compare the finite held originals using already-held native raw class/function/dict/descriptor operations before offered attribute access. After any actual callback, recheck the next protected boundary and retain call-local monotone taint. Accepted original construction alone is never an acquisition capability."},
    ],
    "exact_remaining_barrier": "BIRTH-HANDOFF01: no approved retained ORIGINAL root currently carries the defining seals across the owner-loaded-before-consumer interval promised inside M2. Adding three owner-local seals is necessary for the known DTO/helper gap but does not authenticate a late consumer's first read of those seals. A root-approved bootstrap timeline/witness and executed transitive-root scope are prerequisites to any candidate grant.",
    "file_count_boundary": {"original_proposed_paths": 20, "minimum_previously_missing_defining_owners": ["src/trader_domain/funding_history.py", "src/trader/adapters/binance/parsing.py", "src/trader_domain/venues.py"],
        "lower_bound_only": 23, "twenty_three_sufficient": False, "new_owner_expansion_or_candidate_grant": False,
        "explicit_unclosed_imported_roots": ["ContractVenue defined in contract_family.py", "representation constants imported from exchange_models.py", "MAX_INT64 imported from market_models.py"],
        "limit": "These application roots cannot become trusted locked-library facts merely because an importer captured their current aliases. This review does not determine an exact final file count or re-inventory all110 functions."},
    "future_finite_oracles_NOT_executed": [
        "Genuine original nonempty COIN-M page path first; preserve duplicates, signed Decimal, opaque optional rateType and all original representation checks. No constructor/fixture TypeError is a successful source guard oracle.",
        "After original owner import and before parser import, substitute same original Row class __post_init__, then separately __init__ or _number. The protected original acquisition path must refuse before donor call with attack reached; type/class identity must remain genuine.",
        "Between parsing owner and consumer imports, substitute required or ParseFailure.__init__/sanitizer root. Test an otherwise genuine parsed source and the actual original missing-known-field refusal path; donor0 and no raw value/error leakage, no manufactured settlement success.",
        "Between venues owner and funding consumer imports, substitute require_binance_segment/_segment while supplying real COIN_M and a valid symbol. Guard refusal must precede donor callback, not rely on a malformed input.",
        "If a future design claims to solve first-seal custody, test replacing the current seal route AND current graph together before late consumer import. A shape-consistent native tuple is not itself the expected original witness. Keep this case OPEN until the actual approved seam exists.",
    ],
    "clock_status_budget_cleanup_truth_unchanged": [
        "No Clock source/capture/coordinate change, extra probe/read, time module alias, performance-counter workaround or late generic same-clock claim is introduced here. Clock-owner choice remains separately conditional.",
        "Application time-alias donation after send must still never invoke donor/renew lineage. A restored alias cannot undo call-local taint. This addendum supplies no alternate Clock or eligibility timestamp.",
        "For an already-sent response, original held418/429 status/header/body/ticket effects and charge/ban/throttle/cleanup/first-fault/cancellation truth must remain intact before withholding native qualification. Never relabel a late provenance failure NOT_SENT, refund it, retry GET, skip known penalties or claim fresh/current financial data.",
    ],
    "performed": {"existing21_source_hashes_rechecked": True, "existing50_AST_anchors_reused": True,
        "narrow4_application_sources_and_original_dataclass_generator_read_AST_only": True,
        "implementation_product_imports_fixture_test_collection_runtime_probes_network": 0,
        "actual_HF_SAME2_git_sync_or_package_changes": False, "partial_whole_logs_read": False},
    "native_KCF01_closed": False, "stop_design_here": True,
    "helper_sha256": sha(Path(__file__)),
}
OUT.write_bytes((json.dumps(report, indent=2) + "\n").encode())
print(json.dumps({"path": str(OUT), "sha256": sha(OUT), "status": report["status"], "barrier": "BIRTH-HANDOFF01"}))
