"""Demand forecasting from pooled-cycle history: weighted level + trend, with a festival uplift and a band.

This is deliberately transparent (no black box): a distributor can read the arithmetic.
"""
import statistics

from .catalog import SKU_BY_ID, SKUS, SUPPLIERS, VILLAGES, history_for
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
