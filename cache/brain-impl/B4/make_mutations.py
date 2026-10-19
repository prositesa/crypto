"""Write mutations.json for task B4 (M34, M38-M45, plus two record-chain mutations)."""
import json
from pathlib import Path

E = "src/trader_domain/brain_ensemble.py"
R = "src/trader_domain/brain_records.py"
ENS = "tests/unit/brain/test_ensemble.py"
PROP = "tests/unit/brain/test_ensemble_properties.py"
REC = "tests/unit/brain/test_records.py"
DET = "tests/unit/brain/test_ensemble_determinism.py"
ALL = [ENS, PROP, REC, DET]

M = [
    ("M34", "two accounts vote twice: the provider weight times its number of accounts", E,
     "    raw = {provider: _weight(weights.get(provider, Decimal(0)), provider) for provider in voters}",
     "    raw = {provider: _weight(weights.get(provider, Decimal(0)), provider) * len(voters[provider].accounts) for provider in voters}"),
    ("M38a", "pool: an ABSTAIN counted as HOLD (a FLAT forecast)", E,
     "        if not item.ok or item.pack_ref != subject.pack_ref or item.probs is None:\n            continue\n        voting = voters.setdefault(item.voter.provider, _Voting())\n        voting.models.add(item.voter.model_id)\n        voting.accounts.add(item.voter.account_id)\n        voting.forecasts.append(power_map(item.probs, item.voter.calibration_a))",
     "        if item.pack_ref != subject.pack_ref:\n            continue\n        held = item.probs if item.probs is not None else (Fraction(0), Fraction(1), Fraction(0))\n        voting = voters.setdefault(item.voter.provider, _Voting())\n        voting.models.add(item.voter.model_id)\n        voting.accounts.add(item.voter.account_id)\n        voting.forecasts.append(power_map(held, item.voter.calibration_a))"),
    ("M38b", "discussion: an advisor's ABSTAIN counted as a vote", E,
     "    return not (isinstance(given, AdvisorV1) and given.stance is Stance.ABSTAIN)",
     "    return True"),
    ("M39", "re-normalised over every configured provider, not over the OK answers", E,
     "    shares = _shares(raw, Fraction(policy.local_weight_cap))",
     "    shares = {p: s * sum(raw.values(), _ZERO) / (sum((Fraction(w) for w in weights.values()), _ZERO) or 1) for p, s in _shares(raw, Fraction(policy.local_weight_cap)).items()}"),
    ("M40a", "the RISK quorum removed", E,
     "    if not finals or not risks or not sides:",
     "    if not finals or not sides:"),
    ("M40b", "the FINAL quorum removed (the first counted answer moderates)", E,
     "    if not finals or not risks or not sides:\n        return NoDecision(NoDecisionReason.AI_UNAVAILABLE)\n    return Quorum(final=finals[0], risks=risks, sides=sides)",
     "    if not risks or not sides:\n        return NoDecision(NoDecisionReason.AI_UNAVAILABLE)\n    return Quorum(final=(finals or [*sides, *risks])[0], risks=risks, sides=sides)"),
    ("M41a", "a tie between two moderators broken by order (the first FINAL wins)", E,
     "    if len(finals) > 1:",
     "    if len(finals) > 99:"),
    ("M41b", "two answers of one call settled by order (the duplicate check removed)", E,
     "    if len(set(calls)) != len(calls):",
     "    if len(set(calls)) != len(calls) and False:"),
    ("M42", "the risk veto ignored", E,
     "    if veto.vetoed:",
     "    if veto.vetoed and False:"),
    ("M43a", "a local model in FINAL or BULL: the routing-time check removed", E,
     "        if _is_local(provider) and role not in LOCAL_ROLES:\n            return False",
     "        if False:\n            return False"),
    ("M43b", "a local model in FINAL or BULL: the configuration check removed", E,
     "        if _is_local(provider) and role not in LOCAL_ROLES:\n            raise ValueError",
     "        if False:\n            raise ValueError"),
    ("M43c", "a local model in FINAL or BULL: counted in a discussion", E,
     "    if given.symbol != symbol or (_is_local(answer.provider) and answer.role not in LOCAL_ROLES):",
     "    if given.symbol != symbol:"),
    ("M44a", "float shares", E,
     "    shares = {provider: weight / total for provider, weight in raw.items()}",
     "    shares = {provider: Fraction(float(weight / total)) for provider, weight in raw.items()}"),
    ("M44b", "unsorted pool members (the answers' order kept)", E,
     "        for provider in sorted(voters, key=lambda item: item.value)",
     "        for provider in voters"),
    ("M44c", "unsorted discussion answers (the answers' order kept)", E,
     "    counted = sorted((item for item in answers if _counts(item, pack_ref, symbol)), key=_answer_key)",
     "    counted = [item for item in answers if _counts(item, pack_ref, symbol)]"),
    ("M45a", "pool: an answer reused from an older pack", E,
     "        if not item.ok or item.pack_ref != subject.pack_ref or item.probs is None:",
     "        if not item.ok or item.probs is None:"),
    ("M45b", "discussion: an answer reused from an older pack", E,
     "    if given is None or answer.pack_ref != pack_ref or given.pack_hash != pack_ref:",
     "    if given is None:"),
    ("R1", "journal: the canonical-line check removed", R,
     "    if written.line() != line:",
     "    if written.line() != line and False:"),
    ("R2", "journal: the chain hashes the record without prev_hash", R,
     '    return canonical_sha256({"prev_hash": prev_hash, "record": record.body()})',
     '    return canonical_sha256({"record": record.body()})'),
]
out = [{"id": i, "edit": e, "file": f, "old": o, "new": n, "tests": ALL} for i, e, f, o, n in M]
root = Path(__file__).resolve().parents[3]
for item in out:
    text = (root / item["file"]).read_text(encoding="utf-8")
    assert text.count(item["old"]) == 1, item["id"]
Path(__file__).with_name("mutations.json").write_text(json.dumps(out, indent=1), encoding="utf-8")
print(len(out), "mutations")
