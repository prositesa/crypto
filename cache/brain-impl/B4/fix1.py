from pathlib import Path
p = Path(r"C:/Users/NSDAA/CRYPTO-brain/src/trader_domain/brain_records.py")
t = p.read_text(encoding="utf-8")
def sub(old, new):
    global t
    assert t.count(old) == 1, old[:60]
    t = t.replace(old, new)
sub("""from trader_domain.brain_catalog import (
    API_KEY_PROVIDERS,
    LOCAL_ROLES,
    ProviderId,
    Role,
    TermsStatus,
)
from trader_domain.brain_ensemble import (
    Candidate,
    DecisionSource,
    Diversity,
    GateVerdictError,
    NoDecisionReason,
    OutcomeKind,
    PoolResult,
    Skip,
    SkipReason,
    DiscussionOutcome,
    grid_value,
    pool_edge,
)
from trader_domain.brain_ids import (
    MAX_INT64,
""", """from trader_domain.brain_catalog import API_KEY_PROVIDERS, ProviderId, Role, TermsStatus
from trader_domain.brain_ensemble import (
    Candidate,
    DecisionSource,
    DiscussionOutcome,
    Diversity,
    NoDecisionReason,
    OutcomeKind,
    PoolResult,
    Skip,
    SkipReason,
    grid_value,
    pool_edge,
)
from trader_domain.brain_ids import (
    MAX_INT64,
    SHA256_PATTERN,
""")
sub("""_SUBJECT: Final = re.compile(r"^(prd|dec)_[0-9A-HJKMNP-TV-Z]{26}$")""",
"""_SUBJECT: Final = re.compile(r"^(prd|dec)_[0-9A-HJKMNP-TV-Z]{26}$")
_SHA256: Final = re.compile(SHA256_PATTERN)
_DIRECTIONAL: Final = frozenset({PlanSide.LONG, PlanSide.SHORT})
_VOTING_ROLES: Final = frozenset({Role.BULL, Role.BEAR, Role.RISK, Role.FINAL})""")
sub("""        chosen = self.verdict is GateVerdict.CANDIDATE
        if chosen != (self.episode_id is not None) or chosen != (self.skip_reason is None):
            raise ValueError("a CANDIDATE has an episode and no skip reason; a SKIP the reverse")
        if chosen != (self.side in {PlanSide.LONG, PlanSide.SHORT}) or (
            not chosen and self.side is not None
        ):
            raise ValueError("a CANDIDATE has the side LONG or SHORT; a SKIP has none")""",
"""        chosen = self.verdict is GateVerdict.CANDIDATE
        if chosen != (self.episode_id is not None) or chosen != (self.skip_reason is None):
            raise ValueError("a CANDIDATE has an episode and no skip reason; a SKIP the reverse")
        if (self.side in _DIRECTIONAL) if chosen else (self.side is not None):
            pass
        else:
            pass
        if chosen and self.side not in _DIRECTIONAL:
            raise ValueError("a CANDIDATE has the side LONG or SHORT")
        if not chosen and self.side is not None:
            raise ValueError("a SKIP has no side")""")
sub("""        subject = result.subject
        if isinstance(verdict, Candidate) and verdict.pool_sha256 != result.sha256():
            raise GateVerdictError("the candidate belongs to another pool")""",
"""        subject = result.subject
        if isinstance(verdict, Candidate) and verdict.pool_sha256 != result.sha256():
            raise ValueError("the candidate belongs to another pool")""")
sub("""        Raises:
            GateVerdictError: the verdict is about another pool.""",
"""        Raises:
            ValueError: the candidate is about another pool.""")
sub("""        if self.stance is Stance.ABSTAIN:
            raise ValueError("an ABSTAIN is absent, never a recorded vote")
        if self.role not in _DISCUSSION_ROLES or (
            self.role is not Role.FINAL and self.role is Role.PORTFOLIO
        ):
            raise ValueError("a vote is a BULL, BEAR, RISK or FINAL answer")""",
"""        if self.stance is Stance.ABSTAIN:
            raise ValueError("an ABSTAIN is absent, never a recorded vote")
        if self.role not in _VOTING_ROLES:
            raise ValueError("a vote is a BULL, BEAR, RISK or FINAL answer")""")
sub("""        forecast = self.status is ForecastStatus.FORECAST
        parts = (self.h1, self.h4, self.confidence_pct, self.regime_view, self.plan)
        if forecast != all(part is not None for part in parts) or (
            not forecast and any(part is not None for part in parts)
        ):
            raise ValueError("a FORECAST row has all its parts; an ABSTAIN row none of them")""",
"""        forecast = self.status is ForecastStatus.FORECAST
        given = [part is not None for part in (self.h1, self.h4, self.confidence_pct)]
        given += [self.regime_view is not None, self.plan is not None]
        if given != [forecast] * len(given):
            raise ValueError("a FORECAST row has all its parts; an ABSTAIN row none of them")""")
sub("""        decided = (
            self.direction.outcome if self.direction is not None else None
        ) is not None or (self.barrier is not None and self.barrier.outcome is not None)
        if decided != (self.status is LabelStatus.RESOLVED):""",
"""        part = self.direction if self.direction is not None else self.barrier
        decided = part is not None and part.outcome is not None
        if decided != (self.status is LabelStatus.RESOLVED):""")
sub("""    if not isinstance(record, BrainRecord):
        raise TypeError("record must be a BrainRecord")
    pack_ref_of(prev_hash)
    return canonical_sha256""", """    if not isinstance(record, BrainRecord):
        raise TypeError("record must be a BrainRecord")
    if not isinstance(prev_hash, str) or _SHA256.fullmatch(prev_hash) is None:
        raise ValueError("prev_hash is 64 lower-case hex characters")
    return canonical_sha256""")
sub("""    record = _record_of(tree["record"], position)
    try:
        entry = JournalEntry(prev_hash, record, chain(prev_hash, record))
    except ValueError:
        raise ChainError(position, ChainFault.BAD_ENTRY, "prev_hash is not a SHA-256") from None
    if entry.line() != replace_hash(line, record_hash, entry.record_hash):
        raise ChainError(position, ChainFault.NOT_CANONICAL, "not the canonical line of its record")
    if record_hash != entry.record_hash:
        raise ChainError(position, ChainFault.HASH_MISMATCH, "record_hash does not match")
    return entry


def replace_hash(line: bytes, written: str, computed: str) -> bytes:
    \"\"\"``line`` with the written ``record_hash`` value replaced by the computed one, so that the
    canonical comparison judges the rest of the line (a wrong hash is HASH_MISMATCH).\"\"\"
    marker = b'"record_hash":"'
    head, found, tail = line.rpartition(marker + written.encode("ascii", "replace") + b'"}')
    if not found:
        return line
    return head + marker + computed.encode("ascii") + b'"}' + tail
""", """    record = _record_of(tree["record"], position)
    written = JournalEntry(prev_hash, record, record_hash)
    if written.line() != line:
        raise ChainError(position, ChainFault.NOT_CANONICAL, "not the canonical line of its record")
    try:
        computed = chain(prev_hash, record)
    except ValueError:
        raise ChainError(position, ChainFault.BAD_ENTRY, "prev_hash is not a SHA-256") from None
    if record_hash != computed:
        raise ChainError(position, ChainFault.HASH_MISMATCH, "record_hash does not match")
    return written
""")
# remove the pass-pass block inserted above
sub("""        if (self.side in _DIRECTIONAL) if chosen else (self.side is not None):
            pass
        else:
            pass
""", "")
p.write_text(t, encoding="utf-8", newline="\n")
print("ok")
