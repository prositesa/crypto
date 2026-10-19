import sys, json
from decimal import Decimal as D
from fractions import Fraction as F
sys.path.insert(0, r"C:/Users/NSDAA/CRYPTO-brain/src"); sys.path.insert(0, r"C:/Users/NSDAA/CRYPTO-brain")
from trader_domain import brain_ensemble as be, brain_records as br
from trader_domain.brain_catalog import ProviderId as P, Role
from trader_domain.brain_outputs import ForecastStatus, AdvisorV1, DecisionV1
from trader_domain.brain_ids import cycle_id_of, episode_id_of, request_id_of
from tests.unit.brain import pack_builders as pb
pack = pb.evidence_pack()
cyc = pb.CYCLE
sub = be.PoolSubject(pack.pack_ref, "BTCUSDT", 3600)
ACC = pb.ACCOUNT
def fc(p, probs):
    st = ForecastStatus.FORECAST if probs else ForecastStatus.ABSTAIN
    return be.PoolForecast(be.Voter(p, ACC, "m1"), "BTCUSDT", 3600, pack.pack_ref, st, probs)
r = be.pool([fc(P.CLAUDE_CLI, (F(6,10), F(2,10), F(2,10)))], {P.CLAUDE_CLI: D(1)}, (F(3,10),F(4,10),F(3,10)), D("0.25"), subject=sub)
pr = br.PoolRecord.of(r, cycle_id=cyc, at_utc_ns=5)
e1 = br.JournalEntry.seal(br.GENESIS_HASH, pr)
g = be.candidate_gate(r, be.VerdictStatus.PASS, be.PackSession.CONTINUOUS, be.DebateCounters(now_ms=1, started_today=0))
cr = br.CandidateRecord.of(r, g, cycle_id=cyc, at_utc_ns=6)
e2 = br.JournalEntry.seal(e1.record_hash, cr)
epi = episode_id_of(cyc, "BTCUSDT")
adv = AdvisorV1.model_validate_json(json.dumps(pb.advisor_answer(pack, "BULL")))
risk = AdvisorV1.model_validate_json(json.dumps(pb.advisor_answer(pack, "RISK")))
dec = DecisionV1.model_validate_json(json.dumps(pb.decision_answer(pack)))
def ra(role, p, ans):
    return be.RoleAnswer(role, p, ACC, request_id_of(epi, role, p, 0, round_no=1), pack.pack_ref, ans)
out = be.discussion_outcome([ra(Role.BULL, P.AGY_CLI, adv), ra(Role.RISK, P.CODEX_CLI, risk), ra(Role.FINAL, P.CLAUDE_CLI, dec)], pack_ref=pack.pack_ref, symbol="BTCUSDT")
print(out.kind, out.action, out.source, out.direction)
dr = br.DecisionRecord.of(out, cycle_id=cyc, at_utc_ns=7)
e3 = br.JournalEntry.seal(e2.record_hash, dr)
lines = [e.line() for e in (e1, e2, e3)]
print(len(lines[2]), lines[1][:200])
print(len(br.verify_chain(lines)))
bad = bytearray(lines[1]); bad[150] ^= 1
try:
    br.verify_chain([lines[0], bytes(bad), lines[2]])
except br.ChainError as ex: print("broken at", ex.position, ex.fault)
