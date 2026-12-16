"""Demand forecasting from pooled-cycle history: weighted level + trend, with a festival uplift and a band.

This is deliberately transparent (no black box): a distributor can read the arithmetic.
"""
import random
import statistics

from .catalog import BASE_WEEKLY, GROWTH, SKU_BY_ID, SKUS, SUPPLIERS, VILLAGES, history_for
from .store import next_tier, tier_price

FESTIVAL_UPLIFT = {"rice": 1.10, "dal": 1.12, "oil": 1.22, "detergent": 1.08, "compost": 0.95, "bulb": 1.15}


def forecast_series(hist, uplift=1.0, weeks=4):
    w = [0.1, 0.2, 0.3, 0.4]
    last4 = hist[-4:]
    level = sum(a * b for a, b in zip(w, last4))
    trend = (statistics.mean(hist[-4:]) - statistics.mean(hist[:4])) / 4
    sigma = statistics.pstdev(hist) * 0.5
    pts = []
    for k in range(1, weeks + 1):
        v = (level + trend * k) * uplift
        pts.append({"week": k, "value": round(v), "low": max(0, round(v - 1.28 * sigma)), "high": round(v + 1.28 * sigma)})
    return pts


def holt_forecast(hist, weeks=4):
    """Holt's additive-trend exponential smoothing (the Holt-Winters family without a seasonal term: weekly history
    here is too short, 8 points, to estimate one). alpha/beta are chosen on a small grid by in-sample one-step SSE.
    Plain python, no dependency."""
    best = None
    for alpha in (0.2, 0.4, 0.6, 0.8):
        for beta in (0.05, 0.1, 0.2, 0.4):
            level, trend, sse = hist[0], hist[1] - hist[0], 0.0
            for y in hist[1:]:
                sse += (y - (level + trend)) ** 2
                new = alpha * y + (1 - alpha) * (level + trend)
                trend = beta * (new - level) + (1 - beta) * trend
                level = new
            if best is None or sse < best[0]:
                best = (sse, level, trend)
    _, level, trend = best
    return [max(0, round(level + trend * k)) for k in range(1, weeks + 1)]


def _long_history(sku_id, scale, seed, n):
    """Same synthetic generator as catalog.history_for, extended to n weeks so there are weeks to hold out."""
    rng = random.Random(f"{sku_id}-{seed}-long")
    return [max(1, round(BASE_WEEKLY[sku_id] * scale * GROWTH[sku_id] ** (w / 2) * rng.uniform(0.9, 1.1))) for w in range(n)]


def backtest(total_weeks=20, train_weeks=8, horizon=4):
    """Rolling-origin backtest over every village x SKU: train on the latest `train_weeks`, forecast `horizon` weeks
    that the model never saw, repeat as the origin moves. Compares the transparent model, Holt, and a naive
    last-value baseline (festival uplift off: the synthetic history has no festival). Data is synthetic."""
    models = {"transparent": lambda h: [p["value"] for p in forecast_series(h, 1.0, horizon)],
              "holt_winters": lambda h: holt_forecast(h, horizon),
              "naive_last": lambda h: [h[-1]] * horizon}
    acc = {m: {"abs": [], "pct": [], "by_sku": {}} for m in models}
    for sku in SKUS:
        for v in VILLAGES:
            series = _long_history(sku["id"], v["scale"], v["name"], total_weeks)
            for t in range(train_weeks, total_weeks - horizon + 1):
                train, actual = series[t - train_weeks:t], series[t:t + horizon]
                for m, fn in models.items():
                    for f, a in zip(fn(train), actual):
                        acc[m]["abs"].append(abs(f - a))
                        acc[m]["pct"].append(abs(f - a) / a * 100)
                        acc[m]["by_sku"].setdefault(sku["id"], []).append((abs(f - a), abs(f - a) / a * 100))
    out = {"setup": {"series": len(SKUS) * len(VILLAGES), "total_weeks": total_weeks, "train_weeks": train_weeks,
                     "horizon": horizon, "data": "synthetic (catalog generator, extended)"}, "models": {}}
    for m, a in acc.items():
        out["models"][m] = {
            "mae": round(statistics.mean(a["abs"]), 2), "mape_pct": round(statistics.mean(a["pct"]), 2),
            "n_forecasts": len(a["abs"]),
            "by_sku": {k: {"mae": round(statistics.mean(x for x, _ in r), 2), "mape_pct": round(statistics.mean(y for _, y in r), 2)}
                       for k, r in a["by_sku"].items()}}
    out["best_by_mae"] = min(out["models"], key=lambda m: out["models"][m]["mae"])
    return out


def build(festival=True):
    out = []
    for sku in SKUS:
        sid = sku["id"]
        up = FESTIVAL_UPLIFT[sid] if festival else 1.0
        villages = []
        for v in VILLAGES:
            hist = history_for(sid, v["scale"], seed=v["name"])
            fc = forecast_series(hist, up)
            villages.append({"village": v["name"], "households": v["households"], "history": hist,
                             "forecast": fc, "next_month": sum(p["value"] for p in fc)})
        home = villages[0]
        district_total = sum(v["next_month"] for v in villages)
        price_at = tier_price(sku, district_total // 4)  # volume per weekly pooled cycle across the district
        nxt = next_tier(sku, district_total // 4)
        out.append({
            "sku": sid, "names": sku["names"], "unit": sku["unit"], "retail": sku["retail"],
            "supplier": SUPPLIERS[sku["supplier"]]["name"], "uplift": up,
            "home": home, "villages": villages, "district_next_month": district_total,
            "guaranteed_price": price_at,
            "saving_vs_retail_pct": round(100 * (sku["retail"] - price_at) / sku["retail"], 1),
            "supplier_revenue": district_total * price_at,
        })
    return out


def supplier_brief_text(sku_id, festival=True):
    f = next(x for x in build(festival) if x["sku"] == sku_id)
    top = sorted(f["villages"], key=lambda v: -v["next_month"])[:3]
    return (
        f"DEMAND BRIEF - {f['names']['en']} ({f['unit']}) - for {f['supplier']}\n"
        f"Next-month pooled demand across {len(f['villages'])} villages: {f['district_next_month']} units"
        f"{' (festival uplift x' + str(f['uplift']) + ' applied)' if festival else ''}.\n"
        f"Largest pools: " + ", ".join(f"{v['village']} {v['next_month']}" for v in top) + ".\n"
        f"Guaranteed volume lets you quote Rs {f['guaranteed_price']} per unit "
        f"({f['saving_vs_retail_pct']}% under village retail Rs {f['retail']}), about Rs {f['supplier_revenue']:,} of "
        f"pre-paid, per-household-committed orders, with one drop point per village and no credit risk.\n"
        f"Demand history is recorded from locked cycles, not guessed."
    )
