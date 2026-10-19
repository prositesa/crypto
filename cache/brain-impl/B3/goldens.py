import sys, time, hashlib
sys.path.insert(0, r"C:/Users/NSDAA/CRYPTO-brain/src"); sys.path.insert(0, r"C:/Users/NSDAA/CRYPTO-brain")
from decimal import Decimal
t0 = time.perf_counter()
import tests.integration.brain.test_replay_scores as m
r = m.replay(); t1 = time.perf_counter(); print("replay s", round(t1 - t0, 2))
print("cycles", r.cycles)
print("outcomes", {h: {k.value: v for k, v in d.items()} for h, d in r.outcomes.items()})
s = m.scores(); t2 = time.perf_counter(); print("scores s", round(t2 - t1, 2))
for (p, h), sc in sorted(s.items(), key=lambda kv: (kv[0][0].value, kv[0][1])):
    print(f"    (ProviderId.{p.name}, {h}): (Decimal(\"{sc.mean_brier}\"), Decimal(\"{sc.skill_all.mean}\"), Decimal(\"{sc.skill_all.n_eff}\"), {sc.n_abstain}),", "lcb", sc.skill_all.lcb90, "bss", sc.bss, "ece", sc.ece, "hit", sc.hit_rate)
from trader_domain.brain_weights import BrainSkill, weight_snapshot, w_clim_next
from trader_domain.brain_calibration import CalibrationRow, calibrate_cell, calibration_snapshot
from trader_domain.brain_scoring import ScoredForecast, ScoreKind, skill_estimates
from trader_domain.brain_targets import LabelStatus
from trader_domain.brain_catalog import ProviderId
skills = [BrainSkill(cell=m.score_cell(p, 3600), all_time=s[(p, 3600)].skill_all, recent=s[(p, 3600)].skill_recent) for p, _ in m.STUBS]
w = weight_snapshot(skills, previous=None, w_clim=Decimal("0.25"), as_of_ms=r.as_of_ms)
for mem in w.members: print("  weight", mem.provider.name, mem.weight, "target", mem.target, "excl", mem.excluded, "cap", mem.local_capped, "lcb", mem.lcb90, "ucb", mem.ucb90, "n", mem.n_eff)
shares = {mem.provider: mem.weight for mem in w.members}
rows = m.pool_rows(shares, 3600)
obs = [ScoredForecast(cycle_ms=x.cycle_ms, symbol=x.symbol, kind=ScoreKind.FORECAST, label=LabelStatus.RESOLVED, resolved_ms=x.resolved_ms, probs=x.brains, clim=x.clim, outcome=x.outcome) for x in rows]
ps = skill_estimates(obs, horizon_s=3600, cadence_s=7200, as_of_ms=r.as_of_ms)[0]
share = w_clim_next(Decimal("0.25"), pool_n_eff=ps.n_eff, rows=rows, as_of_ms=r.as_of_ms)
print("pool", ps.n_eff, ps.mean, share)
mrows = [CalibrationRow(cycle_ms=x.cycle_ms, symbol=x.symbol, resolved_ms=x.resolved_ms, probs=x.effective_probs, outcome=x.outcome) for x in r.observations[(ProviderId.CODEX_CLI, 3600)] if x.outcome is not None]
cal = calibrate_cell(m.score_cell(ProviderId.CODEX_CLI, 3600), mrows, n_eff=s[(ProviderId.CODEX_CLI, 3600)].skill_all.n_eff, as_of_ms=r.as_of_ms)
print("calibration", cal.source, cal.a, cal.gain_nats, cal.eval_rows)
snap = calibration_snapshot([cal], r.as_of_ms)
digest = hashlib.sha256(b"".join(sc.canonical() for _, sc in sorted(s.items(), key=lambda kv: (kv[0][0].value, kv[0][1]))) + w.canonical() + snap.canonical()).hexdigest()
print("digest", digest)
print("total s", round(time.perf_counter() - t0, 2))
