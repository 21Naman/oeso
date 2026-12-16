import json
import pathlib
import sys

from app import anomaly
from app.forecast import backtest, forecast_series, holt_forecast
from app.store import store

EVAL = pathlib.Path(__file__).resolve().parents[1] / "eval"
sys.path.insert(0, str(EVAL))


def setup_function(_):
    store.reset()


def test_anomaly_is_deterministic_and_ranks_ring_above_honest():
    assert anomaly.available()
    honest = anomaly.score(anomaly.features(0, 20, 2, 6, 30, False))
    ring = anomaly.score(anomaly.features(3, 0, 5, 6, 20, True))
    assert honest == anomaly.score(anomaly.features(0, 20, 2, 6, 30, False))
    assert ring > honest and anomaly.is_anomalous(ring) and not anomaly.is_anomalous(honest)


def test_honest_big_order_is_not_held_and_ring_alert_shows_score():
    r = store.commit("HH-01", "oil", 6)
    assert r["code"] == "ACTIVE" and r["anomaly"] is not None
    outs = [store.attack_step(i) for i in range(8)]
    assert any(o["code"] == "QUARANTINED" for o in outs)
    assert all("anomaly" in o for o in outs)
    a = store.alerts[0]
    assert a["anomaly"] is not None and a["scores"]


def test_anomaly_alone_can_hold_demand(monkeypatch):
    monkeypatch.setattr(anomaly, "is_anomalous", lambda s: True)
    r = store.commit("HH-02", "dal", 1)
    assert r["code"] == "QUARANTINED" and any(f["code"] == "ANOMALY" for f in r["flags"])


def test_guardian_degrades_to_rules_without_sklearn(monkeypatch):
    monkeypatch.setattr(anomaly, "_model", None)
    monkeypatch.setattr(anomaly, "IsolationForest", None)
    assert anomaly.score([0, 10, 1, 0, 0]) is None and not anomaly.is_anomalous(None)
    r = store.commit("HH-02", "dal", 1)
    assert r["code"] == "ACTIVE" and r["anomaly"] is None


def test_holt_tracks_a_clean_trend():
    assert holt_forecast([10, 12, 14, 16, 18, 20, 22, 24], 2) == [26, 28]
    assert len(forecast_series([10] * 8)) == 4


def test_backtest_reports_real_errors_for_each_model():
    r = backtest()
    assert set(r["models"]) == {"transparent", "holt_winters", "naive_last"}
    for m in r["models"].values():
        assert m["mae"] > 0 and m["mape_pct"] > 0 and m["n_forecasts"] == 36 * 9 * 4 and set(m["by_sku"]) >= {"rice", "oil"}
    assert backtest() == r  # deterministic


def test_intake_eval_set_and_script():
    rows = json.loads((EVAL / "intake_set.json").read_text())
    assert len(rows) >= 30 and {r["lang"] for r in rows} == {"en", "hi", "kn"}
    import intake_eval
    res = intake_eval.run(rows)
    assert res["per_language"]["all"]["n"] == len(rows)
    assert all(0 <= b["intent_acc"] <= 1 for b in res["per_language"].values())
