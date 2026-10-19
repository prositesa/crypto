from pathlib import Path
p = Path(r"C:/Users/NSDAA/CRYPTO-brain/tests/unit/brain/discussion_builders.py")
t = p.read_text(encoding="utf-8")
old = t[t.index("@cache\ndef score_snapshot"):]
new = '''@cache
def score_snapshot() -> CellScore:
    """A cell's score over three resolved UP rows (climatology a third each)."""
    rows = [observation(AS_OF_MS + index * HOUR_MS, OutcomeClass.UP) for index in range(3)]
    return cell_score(cell(), rows, as_of_ms=AS_OF_MS + 10 * HOUR_MS, cadence_s=900)


@cache
def weights() -> WeightSnapshot:
    """The first weight snapshot of two FORECASTER brains (below the n_eff floor: equal)."""
    members = [brain(P.CLAUDE_CLI, "0.01", "120"), brain(P.AGY_CLI, "0.0", "40")]
    return weight_snapshot(members, previous=None, w_clim=W_CLIM, as_of_ms=AS_OF_MS)


@cache
def calibration() -> CalibrationSnapshot:
    """The identity map of one cell without evidence."""
    mapped = calibrate_cell(cell(), (), n_eff=Decimal(0), as_of_ms=AS_OF_MS)
    return calibration_snapshot([mapped], AS_OF_MS)
'''
t = t.replace(old, new)
t = t.replace("from trader_domain.brain_calibration import calibrate_cell, calibration_snapshot",
 "from trader_domain.brain_calibration import (\n    CalibrationSnapshot,\n    calibrate_cell,\n    calibration_snapshot,\n)")
t = t.replace("from trader_domain.brain_scoring import Probs, cell_score",
 "from trader_domain.brain_pack import OutcomeClass\nfrom trader_domain.brain_scoring import CellScore, Probs, cell_score\nfrom trader_domain.brain_targets import HOUR_MS")
t = t.replace("from trader_domain.brain_weights import weight_snapshot",
 "from trader_domain.brain_weights import WeightSnapshot, weight_snapshot")
p.write_text(t, encoding="utf-8", newline="\n")
print("ok")
