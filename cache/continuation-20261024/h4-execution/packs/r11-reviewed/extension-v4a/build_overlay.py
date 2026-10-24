"""Read-only CEF source/oracle inventory; writes only this cache delta directory."""

import ast
from collections import Counter
import copy
import hashlib
import json
from pathlib import Path

ROOT = Path(r"C:/Users/NSDAA/CRYPTO")
CACHE = ROOT / ".cache/continuation-20261024"
HERE = Path(__file__).resolve().parent
PACK = HERE.parent
ARCHIVE = CACHE / "linux-archives/P4-H4-041-BOUNDARY"
SOURCE = ARCHIVE / "source"
V2 = PACK / "extension-v2/catalogue.json"
V3 = PACK / "extension-v3/catalogue.json"
ORIGINAL = ROOT / ".cache/p4-impl/R11/mutations.json"


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def h(text):
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def read(path):
    return json.loads(path.read_text(encoding="utf-8"))


def write(name, value):
    path = HERE / name
    path.write_text(json.dumps(value, indent=2) + "\n", encoding="utf-8")
    return sha(path)


# Each note was selected after reading the actual producer and named test bodies.
# READY means eligibility for later native proof, never a predicted/accepted kill.
NOTES = {
    "C4-M27": "PAPER passes the copied canary and PAUSE together to StaticVirtualGuard. Native selection must retain the same origin scope, producer scopes list and approved evidence-venue decision; forcing None changes direct scope/record assertions.",
    "C4-M28": "Offered returns native well-typed facts with a rescoped or invented canary policy. Removing the source-equality clause accepts that valid-shaped foreign provenance and changes the expected (None,None)/unavailable selection assertions.",
    "C4-M29": "The genuine OFFLINE virtual selection retains the identical leverage port and exact bound before evaluating the native approved case; dropping it fails the direct leverage identity/bound assertion.",
    "C4-M30": "The test deliberately returns bound.model_dump() as a dict. Removing _read_bound's exact-type gate reaches judge_leverage.bound.key before the expected None comparison: semantic optional-source API exception, not an import fault.",
    "C4-M31": "read_guard must reject a literal string canary policy as TypeError. LIVE with absent sources otherwise returns unknown, so removing the exact enum type fence loses the explicit pytest.raises(TypeError) refusal.",
    "H5A-M1": "Direct truth-table and literal-book-set assertions require only BACKTEST/SIMULATION. PAPER lab arming is independently closed by evaluate_gates; adding PAPER changes actual boolean/code assertions.",
    "H5A-M2": "The tests call real evaluate_gates first and require closed NO_BRAIN_AUTHORITY on PAPER/LIVE, including ADD/REPLACE_ENTRY. Removing authority() changes those direct gate assertions before any later verifier catch.",
    "H5A-M3": "authority_admissible's direct book/kind truth table and the parsed-intent test require PAPER/LIVE lab refusal. The helper can return True without constructor mutation; boolean/native gate assertions are meaningful witnesses.",
    "H5A-M4": "Behavioral resealed native arming approvals must refuse the lab kind on PAPER/LIVE. The second original structural test also calls statements.index on the removed unconditional _require, causing raw ValueError; preserve both originals and hold mixed semantic/AST-oracle policy.",
    "H5A-M5": "Whole-file exact anchor occurs twice and is not uniquely scoped by the inherited application. Also changing the required book-set statement would make the original AST .index lookup raise ValueError. No narrower replacement was invented.",
    "H5A-M6": "The unchanged gate test creates a MANUAL version of the valid lab-shaped intent and requires it open. Applying AI book checks to MANUAL changes this exemption assertion; no donated approval is used.",
    "H5A-M7": "TradeIntent shape validators do not invoke authority_ref_valid. The genuine parsed arm_-prefixed lab intent remains constructible, then direct authority_ref_valid assertions require True; changing the prefix gives actual boolean assertion failure, not a parser exception.",
    "H5A-M8": "Wrapping the verifier recheck under fast bypasses it for the ordinary resealed approval, but the retained second primary looks up the unconditional AST statement with list.index and raises ValueError. No selector removal or broad exception credit.",
    "H5A-TSV1": "Dead-code wrapping removes the unconditional verifier book guard from the AST statement list. The raw list.index ValueError in the original structural primary keeps this mixed behavioral/structural row held.",
    "H5A-TSE1": "The unchanged action/book cross product compares ADD and REPLACE_ENTRY lab gate codes to valid ARMING controls. Exempting ADD on PAPER/LIVE loses exactly NO_BRAIN_AUTHORITY in that direct set assertion.",
    "H5A-M9": "Native BACKTEST/SIMULATION lab cases have a registered ARMING. Comparing to LAB_ASSUMED_ARMED refuses the valid control, caught by direct APPROVED/provenance/verification assertions.",
    "H5A-M10": "The intent-schema test first pins REGISTERED_KIND[LAB] to ARMING as a literal mapping. Genuine lab approvals and wrong-registry controls also consume the same mapping; changing to PLAN has direct meaningful assertions.",
    "H5A-M11": "Wrong registered PLAN/TWO_LEG/DRILL rows cover no lab assumption. Relaxing the evaluator comparison loses the exact NO_BRAIN_AUTHORITY refusal, possibly safely caught by the verifier as CALC_FAILURE; contract kill only.",
    "H5A-M12": "An ordinary approved lab control must independently verify against registered ARMING. Requiring LAB_ASSUMED_ARMED instead invalidates that genuine control before forged-registry comparisons; actual approval/verification assertions are retained.",
    "H5A-M13": "A genuine lab approval is resealed over either ARMING or PLAN registry facts; verifier result must equal registry-is-ARMING. Self-comparing authority.kind admits the PLAN reseal and changes that exact boolean assertion.",
    "F1-M1": "A later zero-fee read lowers rederived cost to500 while retained original500.25 remains binding; exact1000.25 total must still refuse with held2001/4. Charging only the lower amount changes native commit/result assertions.",
    "F1-M2": "At later BTC99 the hold grows from500.25 to505.25: exact1005.5 boundary and one quantum below use independent Fraction literals. Missing/stale held last-price sources must also remain SOURCE_CHANGED.",
    "F1-M3": "Missing/stale held sources and another retained release must fail closed without publication. Keeping the old amount instead of incompatible SOURCE_CHANGED changes direct result/reason/root-preservation assertions.",
    "F1-M4": "A fresh later financial epoch is explicitly allowed: same cash amounts with changed fee/account timestamp or availability bind once. Reintroducing one-epoch refusal changes the direct Committed assertion.",
    "F1-M5": "The genuine later epoch must charge its retained500.25 once, not original plus rederived. Exact available1000.5 positive and prior-hold/sum assertions expose double charging.",
    "F1-M6": "After a mark move the charged prior view must publish505.25 although stored original stays500.25. Direct prior_holds replacement/whole-cost literals distinguish publication from unchanged ledger storage.",
    "F1-M7": "A COIN-M hold is not charged in the new USD-M pool but still must rederive on another financial read. Its missing last price requires SOURCE_CHANGED, not a successful commit; source/read ownership is real.",
    "F1-M8": "Both direct checked-requirement pytest.raises(another release) and native retained-release SOURCE_CHANGED contracts reject cross-release rederivation. Removing the guard can reach a direct DID NOT RAISE or native result assertion.",
    "F1-M9": "The existing adversarial checked epoch changes only paying_pool.book after construction. rederived_native_amount must raise ValueError(its own book); removing this gate loses that exact direct refusal.",
    "F1-M10": "A BTC5@100 held approval is rederived at the later ETH read's mark/fee data, with independent Fraction505.25/502.75/500 literals. Reading original.inputs produces a value assertion mismatch.",
    "F1-M11": "The original same-epoch cross product includes long/short base, inverse and MARKET cases. It demands exact original native amount; forcing LONG changes short-side assumed-price cash in the genuine checked data.",
    "F1-M12": "The later epoch can be MARKET while the held entry remains LIMIT, and vice versa. The original independent _oracles result keeps HELD order kind; using the new entry kind changes a direct exact amount assertion.",
    "F1-M13": "Held COIN-M pool identity must survive a later USD-M entry. The direct missing-pool refusal and native other-pool publication assert exact original paying-pool ownership; no shared pool invention.",
    "F1-M14": "After removing the exact OpeningCashRequirement type gate, the original dict argument reaches epoch.expected_release_sha256 and raises AttributeError rather than the explicitly expected TypeError. Preserve semantic type-boundary policy hold.",
    "F1-M15": "The selected seventh tuple really has held BTC5@100 and later ETH6@50. The named default parameter ID remains99-fee6-LIMIT-LIMIT-later_entry6-505.25. Substituting quantity6 changes the independent held505.25 amount assertion.",
    "F1-M16": "The same existing seventh tuple pins held entry100 versus later entry50 before exact505.25 rederivation. Substituting the later entry price changes the genuine held-price oracle; no unused fixture dimension.",
    "F1-M17": "The existing seventh tuple's later entry is ETH while the hold is BTC. Current inputs list both; replacing held.key prices the wrong instrument instead of the independently derived BTC505.25.",
    "F1-M18": "Looser later20s terms deliberately accept a15s BTC last price that old10s terms reject. Using held terms raises unhandled ValueError in that valid-positive branch; tighter4s branch separately loses expected refusal. Keep mixed semantic policy held.",
    "F1-M19": "Two independently owned retained holds500.25/505.25 must sum to2011/2 exactly, and later three holds must sum to3*2001/4. Replacing += with assignment changes genuine cash sums and commit boundary.",
    "F1-M20": "Only the second held ETH source moves or disappears. The first rederives cleanly; skipping later holds loses exact505.25 charge or SOURCE_CHANGED refusal in the unchanged two-hold rig.",
    "F1-M21": "CashHoldView is a plain detached dataclass, so a Fraction charged amount reaches the original _exact helper. Its exact Decimal-type assertion rejects the published representation; not a constructor/import error or new risk-critical own mutation.",
    "F1-M22": "The unchanged native insufficient-margin result pins the accurate rederived-holds detail string. Restoring obsolete full-original wording changes a direct detail assertion only; report-contract scope, no unsafe numerical claim.",
    "C5-M02": "The original contiguous direct read_guard assignment no longer exists: CEF has the explicit preview_guard conditional before the pin. Exact anchor count0; preserve both moment-order primaries and do not transplant an old producer.",
    "C5-M05": "_held_case supplies stored undispatched reservations plus held positions/working entries. Native collector quotes every candidate/ETH/SOL/XRP key and returns exactly the stored reservation views; dropping them changes direct inputs/key assertions.",
    "C5-M19": "An exact InstrumentRiskSpec for another key is injected at its real instrument port. The unchanged primary expects CollectorUnavailable(another instrument); removing key identity loses that direct refusal.",
    "C5-M20": "A native AccountState of another venue is returned by the own account reader. The direct CollectorUnavailable(another venue) context and native fail-closed preview reason are the original oracle.",
    "C5-M21": "The original test presents a real current snapshot with revision+1 stamp. Collect must raise CollectorUnavailable(moved); accepting a moved stamp loses this genuine admission-state refusal.",
    "C5-M22": "With FixedClock(None) and StageA unavailable the valid unknown-clock API must raise CollectorUnavailable(moment). Removing _pin's guard reaches GuardRead.select->_moment with None and raw ValueError before that expected class matches.",
    "C5-M32": "The PAPER CLOSE rig forbids every other venue and ledger/guard read using a deliberate AssertionError spy. Expanding account reads into the second venue triggers this actual no-forbidden-read assertion, preserving INV20.",
    "C5-M33": "The native log requires depth,guard,bound,stage-a,pin and a StampingLeverage clock read before the pin. Moving the bound read later changes direct event order/clock-count/selected-bound assertions.",
    "C5-M34": "StampingLeverage plus the owned FixedClock makes a second post-pin bound read visible. The unchanged case requires exactly2clock reads and the originally sampled bound, so replacing judge_leverage with a fresh read violates direct native timing assertions.",
    "R-M01": "A reduction's real collector must not repository.read again. The existing forbidden read function raises an intentional AssertionError on that exact forbidden operation; it is an actual call contract, not setup infrastructure.",
    "R-M02": "A valid reduction with unusable owned clock must return unread moment0 and still APPROVE. Replacing _reduction_moment by entry-only _pin raises CollectorUnavailable(no owned exchange-corrected moment) before positive assertions; semantic valid-call hold.",
    "R-M03": "PAPER CANCEL_ENTRY must not read stored book or reservation_views. Existing named spy functions raise AssertionError on precisely these forbidden reads; unchanged original selector is a meaningful reduction-read oracle.",
    "RV-M01": "MOVE_PROTECTION classification needs its own account. Removing it sends the native reduction down the entry path, whose stored book/guard reads are intentionally asserted forbidden by this exact original spy rig.",
    "RV-M02": "The injected OutcomeReader returns two actual PAPER BTC losses around an unrelated SIMULATION outcome. Native inputs must preserve its book-filtered order and reject loss chasing; dropping outcomes changes the first exact tuple assertion.",
    "RV-M03": "Each exact operating/activation/authorization object deliberately names a foreign venue. Existing parametrized CollectorUnavailable(another venue) and fail-closed preview assertions require this source identity check.",
    "RV-M04": "A real BracketTable for another instrument is supplied by its reader. The original named refusal context requires identity, not merely dataclass type; dropping key equality loses that source-bound refusal.",
    "RV-M05": "The original fixture's FeeRates has another key but valid shape. The real port refusal must be CollectorUnavailable(another instrument); replacing identity with optional-type acceptance loses that exact context.",
    "RV-M06": "The original foreign-key FundingSample remains well-typed. The native collector must refuse it as another instrument before publishing policy funding; direct expected exception is retained.",
    "RV-M08": "Inherited primary_nodes is empty although the exact collect_book patch exists. No module-wide or invented named witness is substituted: original selector debt stays BLOCKED.",
    "F-M01": "Configured/observed fee cases first assert the exact bound selection/time; the third case explicitly expects the observation-age/model conflict. Dropping both policy fields changes a direct assertion or DID NOT RAISE without test edits.",
    "F-M02": "The valid LIVE fixture inherits test_gate_policy's non-None fee observation age. Reading its synthetic paper owner now binds a model and EvaluationPolicy rejects the mix with raw ValueError before the expected no-model assertions.",
    "F-M03": "UNAVAILABLE/CLOSED captures deliberately retain a last activation. Removing only availability binds that model into the valid observation-age collector terms, producing raw ValueError before the positive no-model tuple assertion.",
    "F-M04": "The configured case uses _model_terms with no fee observation age. Its genuine activation time is at; adding1 changes the direct policy.paper_fee_effective_at_utc_ns==at assertion without invalid fixture construction.",
    "F-M05": "The original observation-age case wraps collect in pytest.raises(ValueError,match='observation-age'). Silently dropping the configured model avoids the required conflict and yields a genuine DID NOT RAISE.",
    "F-M06": "A well-shaped SIMULATION capture is offered to PAPER. Removing its book guard binds a local model into existing observation-age terms, raising the same native ValueError before the expected no-model assertion; keep semantic policy held.",
    "M97": "Real P9 evaluate cases require no CALC_FAILURE and every approval inside an independent Fraction fence; explicit edge examples require an actual approval and exact binding/next-step fence. Skipping final fences is eligible for those current semantic assertions, not a guaranteed kill.",
    "M99": "Independent P9 G7 oracle includes (B+1)*distance and tests leverage+1 at its bound. Dropping1 changes genuine full approval or independent unified leverage assertions.",
    "M100-risk": "P9's Fraction G6/G6F oracle retains fence_margin and explicit funding/reserved edge examples. Ignoring margin changes approved boundary or yields safely caught CALC_FAILURE; both original semantic checks remain.",
    "M100-headroom": "P9 headroom literals and independent next-step G9/G10 terms require the actual fence margin, not zero. Original property and exact edge bindings are current named oracles.",
    "M100-gap": "The G9g P9 oracle multiplies gap headroom by1-fence_margin and probes one quantity step above. Removing it changes actual gap-bound approval or independent-verifier contract assertions.",
    "M103": "P9's unified G7 Fraction expression includes numerator1-(B+1)d, with highest-leverage and leverage+1 controls. Replacing numerator by1 is a meaningful current numerical fault candidate.",
    "M104": "P9 explicit g6-funding cases independently include next funding in W+F. Omitting F from fence_risk eligibility changes current approval/binding/independent fence assertions.",
    "ADD-held-leg-R9": "The original single-site ADD mutation retains independent verifier checking. P9 includes explicit add-held-leg and add-live-increment cases and forbids CALC_FAILURE even on rejections; meaningful native contract candidate without an unsafe-approval claim.",
    "D-ADD-held-leg": "Original prose mandates producer PLUS verifier changes, but inherited executable application encodes only the producer and is byte-identical to the separate single-site ADD row. Composite authority/protocol review required; do not count this as a distinct double-site trial.",
    "D-ADD-credit-twice": "Original description explicitly includes a second verifier old_loss change, absent from the single-file application. Preserve intended two-consumer fault as BLOCKED; do not silently reapply only the producer.",
    "D-G9-coin-pool": "The declared double-site fault also removes verifier _coin_reserve, absent from the executable row. No second replacement is invented; composite payload/protocol debt remains explicit.",
    "D-G16-pause": "The original named double fault removes both evaluator and verifier PAUSE checks, but the current row changes only evaluator text. Keep original payload and mark composite authority debt rather than mislabel a one-site kill.",
    "G4-ceiling-slippage": "Exact original old assignment no longer occurs in current _execution due later native refactoring. Anchor0 is retained; no current producer replacement or fabricated semantically similar patch is substituted.",
    "D-M98": "Original prose changes both approval ceiling hash and verifier equality; only one target application is encoded. Composite source/protocol debt is held even though current P9 hash assertions are real.",
    "RV-D-G8-reserved-pairs": "Original description additionally changes independent verifier own-new count. The one-file fence_headroom application cannot represent the declared composite; keep BLOCKED, no protocol or source edits.",
    "RV-D-G16-count": "Original description also removes the independent verifier canary count inequality. The encoded one-file mutation alone is not the declared two-site payload; preserve as composite review debt.",
    "RV-D-G9-reserved-risk": "The description demands a matching verifier _guard_headrooms reserved-risk change in addition to the encoded kernel edit. No exact second executable mapping is established, so keep this composite BLOCKED.",
    "AMD3-M1": "Real flawed AI entry/action/book controls require exact NO_BRAIN_AUTHORITY while valid registered and MANUAL controls approve. Skipping registry authority block loses exact current refusal contracts, even if verifier safely catches it.",
    "AMD3-M2": "Explicit original deadline cases at/before/after valid_until-margin and fresh aged guard facts require equality refusal. Removing evaluation-time comparison is targeted by the native deadline golden and independent generated authority oracle.",
    "AMD3-RV3a": "Current SCOPE_PARTS includes registered versus declared symbol scopes and valid cluster/family controls. Superset acceptance loses the exact golden authority refusal; no new scope fixture or producer transplant.",
    "AMD3-RV4a": "The same original source-scope cross product requires exact family-set equality, with approved matching controls. Superset family comparison changes a native authority refusal assertion.",
    "AMD3-RV5a": "Original per-side scope differences and matching controls exercise exact set equality. Widening the declared sides beyond registered sides loses the golden refusal contract, not merely source spelling.",
    "AMD3-RV10a": "Registered excluded-symbol identity must match, not accept any superset. Current scope/golden and generated flawed-authority assertions directly compare exact NO_BRAIN_AUTHORITY behavior.",
    "AMD3-RV6": "Native authority size factors.5/.75 must clip to quantity.500/.750 with literal verdict/money fields and independent verification; forcing1 changes actual approved size assertions.",
    "AMD3-RV7a": "Existing cluster/family/family-excluding-another cases are real approved controls. Removing family coverage turns valid family-scoped decisions into refusals, caught by _assert_approved's exact verdict/payload assertions.",
    "AMD3-RV7b": "The explicit cluster case relies on cluster membership even without listed symbols. Dropping cluster expansion in covers loses a genuine approved control, not a fabricated source-only assertion.",
    "AMD3-RV8": "Current golden deadline cross product independently varies guard_age_ns0/1s/max while keeping evaluation time fixed. Using old guard.as_of_ns can admit expired authority; exact refusal/approval golden assertions detect that time-source error.",
    "AMD3-RV9": "The existing cluster scope must expand to the registry's symbols. Using only scope.symbols rejects a valid cluster control; both native golden scope/refusal controls and approved counterpart assertions remain.",
    "C6-M15": "Original runtime/settings tests include two different USER_SET values with the same status, so retaining the separate status check does not mask their hash mismatch. The existing expected ValueError(built from other settings) and equal-row positive are real composition contracts.",
    "C6-M25": "A current method-only setting change leaves all row-backed controls equal. Removing method comparison loses the original expected built-from-other-settings ValueError; the rig calls real build_risk_engine.",
    "C6-M26": "Non-limit HUMAN/SYSTEM rows leave the runtime's configured limits REGISTRY_DEFAULT. Marking the collected set USER_SET hits _configured_model's still-present status comparison and raises ValueError(built from other settings) before this valid composition test's direct status assertion.",
    "C6-M27": "The native StageA matrix has BTC/ETH correlation.8. Its configured thresholds.60/.85 must produce ((BTC,ETH),(XRP)) versus three singles; fixing.60 changes direct collected BookTerms clusters and valid preview assertions.",
    "C6-M28": "ROW_CHANGES independently alters verdict age versus depth-snapshot age, and _term_values directly compares exactly one changed term and its hash. Swapping only verdict control changes this real projection assertion even though defaults are equal.",
}

SEMANTIC = {
    "C4-M30": ("AttributeError", "'dict' object has no attribute 'key'", "src/trader/risk/inputs.py", "GuardSelection.judge_leverage", "or bound.key != key", "valid alternate-type source must return None"),
    "H5A-M4": ("ValueError", "is not in list", "tests/unit/risk/test_verify_independence.py", "test_the_verifier_rereads_the_lab_books_without_the_engine_helper", "statements.index", "structural AST lookup in retained second primary; not a native financial exception waiver"),
    "H5A-M5": ("ValueError", "is not in list", "tests/unit/risk/test_verify_independence.py", "test_the_verifier_rereads_the_lab_books_without_the_engine_helper", "statements.index", "also nonunique inherited whole-file source anchor"),
    "H5A-M8": ("ValueError", "is not in list", "tests/unit/risk/test_verify_independence.py", "test_the_verifier_rereads_the_lab_books_without_the_engine_helper", "statements.index", "structural AST lookup plus behavioral primary; preserve both"),
    "H5A-TSV1": ("ValueError", "is not in list", "tests/unit/risk/test_verify_independence.py", "test_the_verifier_rereads_the_lab_books_without_the_engine_helper", "statements.index", "structural AST lookup plus behavioral primary; preserve both"),
    "F1-M14": ("AttributeError", "'dict' object has no attribute 'expected_release_sha256'", "src/trader/risk/cash.py", "rederived_native_amount", "epoch.expected_release_sha256", "first dict argument is enclosed by pytest.raises(TypeError), not AttributeError"),
    "F1-M18": ("ValueError", "the last price of USD_M:BTCUSDT is stale", "src/trader/risk/cash.py", "rederived_native_amount", "original.policy.book_terms.restore()", "looser20s positive sees15s age rejected by held10s terms; tighter negative differs too"),
    "C5-M22": ("ValueError", "now_utc_ns and max_age_ns are nonnegative integers", "src/trader/risk/inputs.py", "_moment", "raise ValueError", "FixedClock(None) expected CollectorUnavailable(moment) reaches GuardRead.select->_moment"),
    "R-M02": ("CollectorUnavailable", "no owned exchange-corrected moment", "src/trader/risk/inputs.py", "RiskCollector._pin", "raise CollectorUnavailable", "valid reduction must use unread0 instead of entry-only clock refusal"),
    "F-M02": ("ValueError", "a local fee model cannot mix with an observation-age policy", "src/trader_domain/risk_evaluate.py", "EvaluationPolicy.__post_init__", "raise ValueError", "LIVE positive collection inherits fee_max_age_ns120s and now binds an unintended model"),
    "F-M03": ("ValueError", "a local fee model cannot mix with an observation-age policy", "src/trader_domain/risk_evaluate.py", "EvaluationPolicy.__post_init__", "raise ValueError", "inactive capture retains activation; model bound into original observation-age terms"),
    "F-M06": ("ValueError", "a local fee model cannot mix with an observation-age policy", "src/trader_domain/risk_evaluate.py", "EvaluationPolicy.__post_init__", "raise ValueError", "SIMULATION capture accepted for PAPER before original observation-age model conflict"),
    "C6-M26": ("ValueError", "the runtime was built from other settings", "src/trader/admin/ctl/virtual_account.py", "_configured_model", "selection.configured_limits.status is not limits.status", "valid non-limit-only settings now falsely become USER_SET, while native runtime remains REGISTRY_DEFAULT"),
}
COMPOSITE = {"D-ADD-held-leg", "D-ADD-credit-twice", "D-G9-coin-pool", "D-G16-pause", "D-M98", "RV-D-G8-reserved-pairs", "RV-D-G16-count", "RV-D-G9-reserved-risk"}


def definitions(text):
    result = {}
    def walk(node, prefix=()):
        for child in ast.iter_child_nodes(node):
            if isinstance(child, (ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef)):
                name = (*prefix, child.name)
                result.setdefault(".".join(name), []).append(child)
                walk(child, name)
            else:
                walk(child, prefix)
    walk(ast.parse(text))
    return result


manifest = read(ARCHIVE / "manifest.json")
assert manifest["head"] == "cef0f2a9ab1b2dae56a2bbc97db867409796cc79"
assert sha(ARCHIVE / "manifest.json") == "8cc3d6622de74f2f314e355c9d47d2d8469efe789af1559cd87ef03ee6c72630"
assert sha(V2) == "099a90c23899717e8782e1ff22b0e01b5d8c1bf2f011a2c6b3224aed7290e3dd"
assert sha(V3) == "aeefb8de5c460037a63f3c58c24d531b49e1aa5d2ece7caace46415fa001b21e"
assert sha(ORIGINAL) == "7bf7218d008aa3065872f9fc65c88fc21d697d29b15a3e68c70057e60d01290a"
v2, v3 = read(V2), read(V3)
all_rows = {row["id"]: row for row in v2["mutations"]}
all_rows.update({row["id"]: row for row in v3["mutations"]})
assert len(all_rows) == 509
pending = sorted([row for row in all_rows.values() if row.get("primary_causal_review", {}).get("status") == "PENDING_NOT_REVIEWED"], key=lambda row: row["origin"]["row_index"])
assert len(pending) == 401
selected = pending[:100]
assert [row["origin"]["row_index"] for row in selected] == list(range(67, 167))
assert set(NOTES) == {row["origin"]["id"] for row in selected}
texts, maps, pins, functions = {}, {}, {}, {}


def source(path):
    if path not in texts:
        pins[path] = sha(SOURCE / path)
        assert pins[path] == manifest["files"][path], path
        texts[path] = (SOURCE / path).read_text(encoding="utf-8")
        maps[path] = definitions(texts[path])
    return texts[path]


def record_function(path, name):
    source(path)
    nodes = maps[path].get(name, [])
    if len(nodes) != 1:
        return None
    node = nodes[0]
    key = path + "::" + name
    if key not in functions:
        start = min([node.lineno, *[d.lineno for d in getattr(node, "decorator_list", [])]])
        functions[key] = {"path": path, "qualified_name": name, "file_sha256": pins[path], "line": node.lineno, "end_line": node.end_lineno, "ast_sha256": h(ast.dump(node)), "decorated_source": "".join(texts[path].splitlines(keepends=True)[start-1:node.end_lineno]), "assertions": [{"line": item.lineno, "source": ast.get_source_segment(texts[path], item)} for item in ast.walk(node) if isinstance(item, ast.Assert)], "raises_calls": [{"line": item.lineno, "source": ast.get_source_segment(texts[path], item)} for item in ast.walk(node) if isinstance(item, ast.Call) and isinstance(item.func, ast.Attribute) and item.func.attr in {"raises", "fail"}]}
    return functions[key]


rows, decisions = [], []
for saved in selected:
    row = copy.deepcopy(saved)
    ident = row["origin"]["id"]
    text = source(row["path"])
    assert pins[row["path"]] == row["base_sha256"]
    scope = row["application"]["scope"]
    first, end = 0, len(text)
    producer = None
    if scope:
        producer = record_function(row["path"], scope)
        assert producer is not None, row["id"]
        node = maps[row["path"]][scope][0]
        lines = text.splitlines(keepends=True)
        start = min([node.lineno, *[d.lineno for d in getattr(node, "decorator_list", [])]])
        first, end = sum(map(len, lines[:start-1])), sum(map(len, lines[:node.end_lineno]))
    anchor_count = text[first:end].count(row["application"]["old"])
    reasons = []
    if anchor_count != 1:
        reasons.append("EXACT_SOURCE_ANCHOR_MISSING_OR_NONUNIQUE")
    if not row["primary_nodes"]:
        reasons.append("NO_NAMED_PRIMARY_ORACLE")
    if ident in SEMANTIC:
        reasons.append("SEMANTIC_EXCEPTION_REVIEW_EXISTING_DRIVER_UNCHANGED")
    if ident in COMPOSITE:
        reasons.append("DECLARED_COMPOSITE_FAULT_NOT_ENCODED_BY_SINGLE_FILE_APPLICATION")
    references = []
    for selector in row["primary_nodes"]:
        path, name = selector.split("::", 1)
        name = name.split("[", 1)[0]
        body = record_function(path, name)
        if body is None:
            reasons.append("MISSING_OR_AMBIGUOUS_NAMED_SELECTOR")
            references.append({"selector": selector, "resolved": False})
            continue
        closure = {name}
        frontier = [(name, 0)]
        while frontier:
            item_name, depth = frontier.pop()
            node = maps[path][item_name][0]
            if depth >= 4:
                continue
            for call in ast.walk(node):
                if isinstance(call, ast.Call) and isinstance(call.func, ast.Name):
                    helper = call.func.id
                    choices = maps[path].get(helper, [])
                    if len(choices) == 1 and isinstance(choices[0], (ast.FunctionDef, ast.AsyncFunctionDef)) and helper not in closure:
                        closure.add(helper)
                        record_function(path, helper)
                        frontier.append((helper, depth + 1))
        has_witness = any(functions[path + "::" + name][field] for name in closure for field in ("assertions", "raises_calls"))
        if not has_witness:
            reasons.append("NO_ACTUAL_ASSERT_OR_RAISES_IN_NAMED_HELPER_CLOSURE")
        references.append({"selector": selector, "resolved": True, "path_sha256": pins[path], "function_ast_sha256": body["ast_sha256"], "line": body["line"], "actual_assertions": body["assertions"], "raises_calls": body["raises_calls"], "local_helper_closure": sorted(closure), "parameter_id_review": "Original parameter spelling retained after reading its current decorator/data. No collection or dynamic selector invention; current same-source baseline still must actually collect every designated parameter."})
    candidate_hash = None
    if anchor_count == 1:
        changed = text[:first] + text[first:end].replace(row["application"]["old"], row["application"]["new"], 1) + text[end:]
        candidate_hash = h(changed)
        assert candidate_hash == saved["candidate_mutant_sha256"], row["id"]
    signature = None
    if ident in SEMANTIC:
        cls, message, path, name, expression, context = SEMANTIC[ident]
        trace = record_function(path, name)
        assert trace is not None
        signature = {"status": "STATIC_EXPECTED_SIGNATURE_NOT_EXECUTED_NOT_NATIVE_FAILURE_PROOF", "exception_class": cls, "message_exact_or_required_fragment": message, "message_match_kind": "contains" if message == "is not in list" else "exact", "producer_or_oracle_trace": {"path": path, "function": name, "line": trace["line"], "end_line": trace["end_line"], "file_sha256": trace["file_sha256"], "ast_sha256": trace["ast_sha256"], "expression": expression}, "valid_original_call_contract": context, "future_policy_boundary": "Only independently reviewed per-row expected call cause after a fresh GREEN exact baseline, zero collection/setup/import errors, native target/origin pins and exact restoration. Never blanket exception credit; current driver stays unchanged."}
    reasons = list(dict.fromkeys(reasons))
    status = "BLOCKED" if reasons else "READY"
    row["status"] = status
    row["disposition"] = ("BLOCKED: " + "; ".join(reasons) if reasons else "STATIC_ELIGIBILITY_ONLY: actual current native producer/fixture/named assertion reviewed; no runtime or kill credit") + ". " + NOTES[ident]
    row["static_anchor_matches"] = anchor_count
    row["primary_causal_review"] = {"status": "REVIEWED_METADATA_ELIGIBLE_NATIVE_PROOF_PENDING" if status == "READY" else "REVIEWED_HELD_NO_RUNTIME_CREDIT", "expected_behavior": NOTES[ident], "references": references, "blocking_reasons": reasons, "semantic_exception_signature": signature, "actual_runtime_status": "NOT_EXECUTED", "no_new_or_rewritten_test_or_assertion": True, "no_source_transplant_or_semantic_reanchor": True, "source_head": manifest["head"]}
    row["fresh_execution_credit"] = 0
    decisions.append({"id": row["id"], "original_row_index": row["origin"]["row_index"], "original_id": ident, "status": status, "path": row["path"], "scope": scope, "anchor_count": anchor_count, "candidate_mutant_sha256": candidate_hash, "expected_behavior": NOTES[ident], "primary_nodes": row["primary_nodes"], "blocking_reasons": reasons, "semantic_exception_signature": signature})
    rows.append(row)

# Read/pin shared imported native fixture helpers actually used by these originals.
HELPERS = {
    "tests/unit/risk/test_engine_app.py": ["_preview"],
    "tests/unit/risk/test_collector.py": ["_live_rig", "_collector", "_configuration", "_configured_world", "_model_terms", "_never", "_terms", "LoggedClock", "LoggedGuard", "LoggedLeverage", "StampingLeverage"],
    "tests/unit/risk/test_guard_selection.py": ["_live", "StaticLeverage", "StaticGuard", "StaticVirtualGuard"],
    "tests/unit/risk/test_engine_execution_caps.py": ["_live_stage_case"],
    "tests/unit/risk/engine_support.py": ["entry_case", "test_gate_policy"],
    "tests/unit/risk/family_support.py": ["family_case"],
    "tests/unit/risk/test_cash_memory.py": ["_exact"],
    "tests/unit/risk/test_cash_requirement.py": ["_held_epoch"],
    "src/trader/risk/memory_store.py": ["CashHoldView", "_cash_for"],
    "src/trader/risk/inputs.py": ["GuardSelection", "_read_bound", "_select_virtual", "read_guard", "RiskCollector._account", "RiskCollector._snapshot", "RiskCollector._read", "RiskCollector._instrument", "RiskCollector._venue_facts", "RiskCollector._fee_model", "RiskCollector._collect"],
    "src/trader_domain/risk_intent.py": ["TradeIntent", "authority_ref_valid", "parse_intent_json"],
    "src/trader_domain/risk_evaluate.py": ["_EntryCase._guard_inputs", "_EntryCase._fences", "EvaluationPolicy.__post_init__"],
}
for path, names in HELPERS.items():
    for name in names:
        record_function(path, name)

statuses = dict(Counter(row["status"] for row in rows))
assert len(rows) == 100
before = {key: copy.deepcopy(row) for key, row in all_rows.items()}
overlaid = dict(all_rows)
overlaid.update({row["id"]: row for row in rows})
assert len(overlaid) == 509
assert all(overlaid[key] == row for key, row in before.items() if key not in {r["id"] for r in rows})
assert sum(row.get("primary_causal_review", {}).get("status") == "PENDING_NOT_REVIEWED" for row in overlaid.values()) == 301
catalogue = {"schema": "h4-pack-v1", "pack_id": "r11-reviewed-extension-v4a-first100", "source_head": manifest["head"], "source_manifest_sha256": sha(ARCHIVE / "manifest.json"), "source_archive_sha256": manifest["archive_sha256"], "source_file_count": 1257, "status": "FROZEN_STATIC100_DELTA_NO_EXECUTION_NO_ACCEPTANCE", "delta_only_not_full509_catalogue": True, "prior_catalogue": str(V2), "prior_catalogue_sha256": sha(V2), "prior_v3_delta": str(V3), "prior_v3_delta_sha256": sha(V3), "mutations": rows, "fresh_kill_credit": 0, "acceptance_complete": False}
catalogue_sha = write("catalogue.json", catalogue)
selection_sha = write("selection.json", {"source_pending": 401, "selected_pending_positions": [0, 100], "exact_original_row_indexes": list(range(67,167)), "rows": [{"id": r["id"], "origin": r["origin"]} for r in rows], "disjoint_peer_next100_indexes": [167,266], "earlier67_original_reviews_and41_exclusion_metadata_unchanged": True})
function_sha = write("reviewed-functions.json", functions)
blocked_sha = write("mapping-and-policy-blockers.json", [row for row in decisions if row["status"] == "BLOCKED"])
review = {"schema": "h4-r11-bounded-static-review-v4a", "status": "FROZEN100_ACTUAL_SOURCE_ORACLE_DECISIONS_NO_EXECUTION", "catalogue_sha256": catalogue_sha, "source_head": manifest["head"], "source_manifest_sha256": sha(ARCHIVE / "manifest.json"), "source_archive_sha256": manifest["archive_sha256"], "source_files": 1257, "original_task_mutation_rows": 468, "preserved_historical_exclusion_metadata_witnesses": 41, "original_total_inventory": 509, "new_original_rows_reviewed": 100, "selected_original_indexes_inclusive": [67,166], "delta_statuses": statuses, "prior67_plus_this100_originals_reviewed": 167, "original_rows_still_pending_excluding_peer_v4b": 301, "prior_static_READY57_plus_this_READY": 57 + statuses.get("READY",0), "two_already_accepted_C3_promotions_are_separate_from_prior_base57": True, "no_prior302_reexecution_or_relabel": True, "all_other409_inventory_rows_preserved_by_overlay": True, "root_static_single_edit_payload_and_original_selectors_preserved": True, "decisions": decisions, "source_and_test_pins": pins, "function_evidence_file": "reviewed-functions.json", "function_evidence_sha256": function_sha, "selection_sha256": selection_sha, "blockers_sha256": blocked_sha, "review_method": "Read current CEF native producer control flow and each designated named test/fixture/independent assertion. Exact scopes/byte hashes and source function/helper ASTs are retained. Metadata eligibility never claims that the future mutant is guaranteed killed.", "policy": "Current driver unchanged. Valid-call domain exceptions are SEMANTIC_EXCEPTION_REVIEW, not automatically environment infrastructure. Static forecast signatures are not runtime proof. Composite prose/payload debts, missing/nonunique anchors and unnamed primaries remain BLOCKED; no test invention, selector removal, producer transplant or broad exception grant.", "corrected_provisional_analysis": "After reading TradeIntent's actual shape validators, H5A-M7 parser-exception concern was withdrawn: schema accepts the reference shape and its explicit helper assertions are real. CashHoldView is plain, so F1-M21 reaches _exact's type assertion, not a constructor exception. No native failures had been claimed for either provisional concern.", "latest_handoff_board": {"path": str(ROOT / "docs/HANDOFF.md"), "sha256_at_cache_review": sha(ROOT / "docs/HANDOFF.md"), "current_checkpoint": "first302 accepted; H4/V open; root owns separate Phase5 E0 architecture/contract tests only", "competing_active_source_editor_for_immutable_CEF_inputs_detected": False, "review_is_read_only_even_if_other_branches_advance": True}, "input_pins": {"v2": sha(V2), "v3": sha(V3), "original468": sha(ORIGINAL)}, "activity": {"project_imports":0,"tests":0,"mutants":0,"Docker":0,"Git":0,"source_or_Handoff_edits":0,"new_credit":0}, "next": "Root independently reviews this100 delta and future semantic/composite policy debt, combines disjoint v4b by original IDs, then releases only accepted eligibility under a frozen native pack. Do not rerun302 or count earlier468 producer campaign as current acceptance."}
review_sha = write("review.json", review)
assert sha(V2) == "099a90c23899717e8782e1ff22b0e01b5d8c1bf2f011a2c6b3224aed7290e3dd"
assert sha(V3) == "aeefb8de5c460037a63f3c58c24d531b49e1aa5d2ece7caace46415fa001b21e"
assert sha(ORIGINAL) == "7bf7218d008aa3065872f9fc65c88fc21d697d29b15a3e68c70057e60d01290a"
final = {"status":review["status"],"catalogue_sha256":catalogue_sha,"review_sha256":review_sha,"new100_statuses":statuses,"rows":100,"original_indexes_inclusive":[67,166],"all_other409_rows_preserved":True,"prior67_plus_100_reviewed":167,"pending301_not_including_unfrozen_peer":301,"fresh_execution_credit":0,"files_sha256":{name:sha(HERE/name) for name in ["build_overlay.py","catalogue.json","review.json","selection.json","reviewed-functions.json","mapping-and-policy-blockers.json"]}}
write("pack-finalization.json",final)
print(json.dumps(final))
