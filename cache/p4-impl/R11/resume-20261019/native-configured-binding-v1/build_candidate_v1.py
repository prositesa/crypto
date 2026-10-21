from pathlib import Path
import ast
import hashlib
import json

ROOT = Path('C:/Users/NSDAA/CRYPTO')
HERE = Path(__file__).resolve().parent
OUT = HERE / 'candidates-v1'
assert OUT.exists() and not any(OUT.iterdir())
PATHS = ('src/trader/risk/paper_config.py', 'src/trader/risk/memory_store.py', 'src/trader/admin/ctl/virtual_account.py')
originals = {p: (ROOT / p).read_text() for p in PATHS}
changed = dict(originals)


def replace(path, before, after):
    assert changed[path].count(before) == 1, (path, before, changed[path].count(before))
    changed[path] = changed[path].replace(before, after, 1)


p = PATHS[0]
replace(p, 'from trader_domain.risk_inputs import FeeRates', 'from trader_domain.risk_book import BookTerms\nfrom trader_domain.risk_evaluate import EvaluationPolicy, GatePolicy\nfrom trader_domain.risk_inputs import FeeRates')
replace(p, '            FeeRates,\n            InstrumentKey,', '            FeeRates,\n            EvaluationPolicy,\n            GatePolicy,\n            BookTerms,\n            InstrumentKey,')
replace(p, '                    "_check_fee_model",\n                    "_fee_current",', '                    "_check_fee_model",\n                    "_fee_current",\n                    "_check_risk_model",\n                    "_risk_current",')
replace(p, '            "FeeRates",\n            "InstrumentKey",', '            "FeeRates",\n            "EvaluationPolicy",\n            "GatePolicy",\n            "BookTerms",\n            "InstrumentKey",')
replace(p, '    @_hold_owner_core\n    def fee_rates(', (HERE / 'risk_methods_v1.txt').read_text() + '\n    @_hold_owner_core\n    def fee_rates(')
p = PATHS[1]
replace(p, 'from trader.risk.paper_config import PaperConfigurationOwner, _ConfigActive, _RiskSlotSnapshot', 'from trader.risk.paper_config import (\n    PaperConfigurationOwner, _ConfigActive, _RiskSlotSnapshot, _NativeStorage, _NativeIdentityLink,\n)')
replace(p, 'if TYPE_CHECKING:\n    from trader.risk.paper_guard import PaperGuardOwner', 'if TYPE_CHECKING:\n    from trader.risk.paper_guard import PaperGuardOwner\n    from trader_domain.risk_evaluate import EvaluationPolicy\n    from trader_domain.risk_limits import RiskLimitSet')
replace(p, 'type _FeeMatch = Callable[', 'type _RiskAssociation = tuple[\n    _ConfigActive, tuple[_RiskSlotSnapshot, ...], tuple[_NativeStorage, ...], tuple[_NativeIdentityLink, ...]\n]\n\ntype _RiskMatch = Callable[\n    [PaperConfigurationOwner, _Root, RiskLimitSet, EvaluationPolicy], _RiskAssociation\n]\n\ntype _FeeMatch = Callable[')
replace(p, '    [PaperConfigurationOwner, _Root, _ConfigActive, tuple[_RiskSlotSnapshot, ...]], bool', '    [PaperConfigurationOwner, _Root, _ConfigActive, tuple[_RiskSlotSnapshot, ...], _RiskAssociation], bool')
replace(p, '    tuple[PaperConfigurationOwner, _ConfigActive, tuple[_RiskSlotSnapshot, ...]] | None,', '    tuple[PaperConfigurationOwner, _ConfigActive, tuple[_RiskSlotSnapshot, ...], _RiskAssociation] | None,')
replace(p, '    check_fees: _FeeMatch,\n) -> tuple[PaperConfigurationOwner, _ConfigActive, tuple[_RiskSlotSnapshot, ...]] | None:', '    check_fees: _FeeMatch,\n    check_risk: _RiskMatch,\n) -> tuple[PaperConfigurationOwner, _ConfigActive, tuple[_RiskSlotSnapshot, ...], _RiskAssociation] | None:')
replace(p, '    try:\n        active, slots = check_fees(', '    try:\n        risk_association = check_risk(owner, base, context.payload.decision.limits, policy)\n        active, slots = check_fees(')
replace(p, '    return owner, active, slots', '    return owner, active, slots, risk_association')
replace(p, '    current = PaperConfigurationOwner._fee_current  # noqa: SLF001 - original bounded identity check', '    fee_current = PaperConfigurationOwner._fee_current  # noqa: SLF001 - original bounded identity check\n    risk_check = PaperConfigurationOwner._check_risk_model  # noqa: SLF001 - held configured matcher\n    risk_current = PaperConfigurationOwner._risk_current  # noqa: SLF001 - held bounded model check')
replace(p, '    ) -> tuple[PaperConfigurationOwner, _ConfigActive, tuple[_RiskSlotSnapshot, ...]] | None:\n        return original_association(repository, base, candidate, key, check)', '    ) -> tuple[PaperConfigurationOwner, _ConfigActive, tuple[_RiskSlotSnapshot, ...], _RiskAssociation] | None:\n        return original_association(repository, base, candidate, key, check, risk_check)')
replace(p, '    def invoke(repository: MemoryRiskRepository, unit: PreparedDecision) -> Result:', '''    def current(
        owner: PaperConfigurationOwner,
        root: _Root,
        active: _ConfigActive,
        slots: tuple[_RiskSlotSnapshot, ...],
        risk: _RiskAssociation,
    ) -> bool:
        return fee_current(owner, root, active, slots) and risk_current(owner, root, *risk)

    def invoke(repository: MemoryRiskRepository, unit: PreparedDecision) -> Result:''')
replace(p, '                        fee_association[0], base, fee_association[1], fee_association[2]', '                        fee_association[0], base, fee_association[1], fee_association[2], fee_association[3]')
p = PATHS[2]
replace(p, '            "_check_fee_model",\n            "_fee_current",', '            "_check_fee_model",\n            "_fee_current",\n            "_check_risk_model",\n            "_risk_current",')
rows = {}
for path, code in changed.items():
    ast.parse(code)
    target = OUT / path
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_bytes(code.replace('\r\n', '\n').encode())
    rows[path] = {'actual_preimage_sha256': hashlib.sha256((ROOT / path).read_bytes()).hexdigest(), 'candidate_sha256': hashlib.sha256(target.read_bytes()).hexdigest(), 'candidate': str(target)}
receipt = HERE / 'source-prototype-v1.json'
assert not receipt.exists()
receipt.write_text(json.dumps({'schema': 'native-configured-binding-source-prototype-cache-v1', 'status': 'UNREVIEWED_UNEXECUTED_CACHE_ONLY', 'paths': rows, 'preserved_initial_preparation_failure': 'Initial stdin builder stopped at a nonunique TYPE_CHECKING import substring before writing any candidate files; this builder uses the exact TYPE_CHECKING context.', 'notes': ['Risk matcher first, original fee check last; old fee check ABI and original late-fee controls retained.', 'Only native owner inventory2names added; actual source untouched.', 'No new DTO/policyfield/wire or native completion; fixture/test/statics/reviews remain.']}, indent=2) + '\n')
print(json.dumps({'receipt': str(receipt), 'sha256': hashlib.sha256(receipt.read_bytes()).hexdigest(), 'paths': rows, 'actual_sources_unchanged': all(hashlib.sha256((ROOT / p).read_bytes()).hexdigest() == row['actual_preimage_sha256'] for p, row in rows.items())}))
