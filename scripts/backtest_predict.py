"""Walk-forward backtest of the team win-probability model (src/apollo/predict.py) against simple baselines, for every registered program.
Every game is predicted using only games played before it. Writes results/predict_backtest.json (key = "<team>:<sport>").
Usage: PYTHONPATH=src python scripts/backtest_predict.py"""
import json
from pathlib import Path
from apollo.predict import Predictor, LABEL
from apollo import teams

ROOT = Path(__file__).resolve().parents[1]
out = {}
for key, t in teams.registry().items():
    P = Predictor(ROOT / t["data_dir"], vs_is_home=(t.get("kind") == "added"))
    for s in t["sports"]:
        b = P.backtest(s)
        if b.get("n"):
            out[f"{key}:{s}"] = b
(ROOT / "results").mkdir(exist_ok=True)
(ROOT / "results" / "predict_backtest.json").write_text(json.dumps(out, indent=2))
print(f"{'program':26} {'n':>3} {'acc':>5} {'base':>5} | {'brier':>6} {'base':>6} {'diff':>7}  90% CI of diff")
for k, b in out.items():
    team, sport = k.split(":")
    print(f"{teams.registry()[team]['short'] + ' ' + LABEL[sport]:26} {b['n']:>3} {b['accuracy']*100:4.0f}% {b['baseline_accuracy']*100:4.0f}% | {b['brier']:6.3f} {b['baseline_brier']:6.3f} "
          f"{b['brier_diff_vs_baseline']:+7.3f}  [{b['brier_diff_ci90'][0]:+.3f}, {b['brier_diff_ci90'][1]:+.3f}]")
