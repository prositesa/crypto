import sys
from decimal import Decimal as D
from fractions import Fraction as F
sys.path.insert(0, r"C:/Users/NSDAA/CRYPTO-brain/src")
sys.path.insert(0, r"C:/Users/NSDAA/CRYPTO-brain")
from trader_domain import brain_ensemble as be
from trader_domain.brain_catalog import ProviderId as P, Role, VendorPlan
from trader_domain.brain_outputs import ForecastStatus
from trader_domain.market_quality import VerdictStatus
from trader_domain.brain_pack import PackSession
ACC = "acc_01JABCDEFGHJKMNPQRSTVWXYZ0"
ACC2 = "acc_01JABCDEFGHJKMNPQRSTVWXYZ1"
sub = be.PoolSubject("pk_0123456789abcdef", "BTCUSDT", 3600)
def fc(p, probs, acc=ACC, ref=sub.pack_ref):
    st = ForecastStatus.FORECAST if probs else ForecastStatus.ABSTAIN
    return be.PoolForecast(be.Voter(p, acc, "m1"), "BTCUSDT", 3600, ref, st, probs)
clim = (F(3,10), F(4,10), F(3,10))
w = {P.CLAUDE_CLI: D("0.5"), P.AGY_CLI: D("0.5"), P.OLLAMA: D("0.15")}
r = be.pool([fc(P.CLAUDE_CLI, (F(6,10), F(2,10), F(2,10))), fc(P.AGY_CLI, None)], w, clim, D("0.25"), subject=sub)
print(r.probs, r.diversity, r.view())
print(be.candidate_gate(r, VerdictStatus.PASS, PackSession.CONTINUOUS, be.DebateCounters(now_ms=0, started_today=0)))
r2 = be.pool([fc(P.OLLAMA, (F(6,10), F(2,10), F(2,10)))], w, clim, D("0.25"), subject=sub)
print(r2.members[0].weight, r2.unweighted, r2.probs)
states = {p: be.SeatState(True, None) for p in (P.CLAUDE_CLI, P.AGY_CLI, P.CODEX_CLI, P.OLLAMA, P.COPILOT_CLI)}
for role in Role: print(role, be.DEFAULT_ROUTING.chain(role, states))
s = be.DiscussionState.start(1000)
s = s.pooled(2000).candidate(3000, episode_deadline_ms=900_000).open_round(3000)
print(s)
s = s.open_round(160_000); print(s); s = s.open_round(300_000); print(s); print(s.checked(1_000_000))
