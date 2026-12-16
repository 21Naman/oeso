"""Run the forecast backtest and write eval/results.json. Usage: python eval/backtest.py (from backend/)."""
import json
import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))
from app.forecast import backtest  # noqa: E402

OUT = pathlib.Path(__file__).with_name("results.json")


def merge_write(key, value):
    cur = json.loads(OUT.read_text()) if OUT.exists() else {}
    cur[key] = value
    OUT.write_text(json.dumps(cur, indent=2, ensure_ascii=False) + "\n")


if __name__ == "__main__":
    r = backtest()
    print(f"{r['setup']['series']} series, rolling origin, {r['setup']['horizon']}-week horizon, train {r['setup']['train_weeks']}w")
    print(f"{'model':<14}{'MAE':>8}{'MAPE %':>9}{'n':>7}")
    for m, v in r["models"].items():
        print(f"{m:<14}{v['mae']:>8}{v['mape_pct']:>9}{v['n_forecasts']:>7}")
    print("best by MAE:", r["best_by_mae"])
    merge_write("backtest", r)
