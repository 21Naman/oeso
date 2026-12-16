"""Demand desk for brands and distributors: a read-only page with its own URL, no login and no app.

Three honest sections: what is committed this cycle (paid deposits only), what the forecast says for next month
(built on demo history, labelled), and what villagers asked for that nobody stocks yet.
"""
import html
import os
import re
import statistics
from collections import defaultdict

from . import forecast

SUPPRESSED = "fewer than {k} households"


def k_min():
    """k-anonymity floor: an aggregate built from fewer households than this is not shown. Env K_ANON_MIN, default 5."""
    try:
        return max(1, int(os.environ.get("K_ANON_MIN", "5")))
    except ValueError:
        return 5


def mask_phone(text):
    """Keep only the last 2 digits of any phone-like number, for log lines."""
    return re.sub(r"\+?\d[\d •\-]{7,}\d", lambda m: "***" + re.sub(r"\D", "", m.group())[-2:], str(text))


QUOTED = ("ACCEPTED", "ORDERED", "PACKED", "AT_VILLAGE", "DELIVERED")


def data(store):
    snap = store.snapshot()
    k = k_min()
    pooled = [{"item": s["names"]["en"], "supplier": s["supplier"], "committed": s["qty"], "interest": s["interest_qty"],
               "price": s["price"], "retail": s["retail"], "next_min": s["next_min"], "next_price": s["next_price"],
               "households": s["participants"]} for s in snap["skus"]]
    # Price tiers are public catalogue facts, but committed and interest volumes reveal individual households when few.
    pooled = [p if p["households"] >= k else {**p, "committed": None, "interest": None, "households": None, "suppressed": SUPPRESSED.format(k=k)}
              for p in pooled]
    fc = [{"item": f["names"]["en"], "units": f["district_next_month"], "price": f["guaranteed_price"],
           "revenue": f["supplier_revenue"], "villages": len(f["villages"])} for f in forecast.build(True)]
    groups = defaultdict(lambda: {"item": "", "households": set(), "units": 0, "agreed": 0, "prices": []})
    for r in snap["requests"]:
        g = groups[r["name"]["en"].strip().lower()]
        g["item"] = g["item"] or r["name"]["en"]
        g["households"].add(r["hh"])
        g["units"] += r["qty"]
        if r["status"] in QUOTED:
            g["agreed"] += 1
        if r.get("quote"):
            g["prices"].append(r["quote"]["unit_price"])
    asked = sorted(({"item": g["item"], "households": len(g["households"]), "units": g["units"], "agreed": g["agreed"],
                     "median_price": round(statistics.median(g["prices"])) if g["prices"] else None} for g in groups.values()),
                   key=lambda x: (-x["households"], -x["units"]))
    asked = [a if a["households"] >= k else {"item": None, "households": None, "units": None, "agreed": None, "median_price": None,
                                             "suppressed": SUPPRESSED.format(k=k)} for a in asked]
    return {"cycle_status": snap["cycle"]["status"], "pooled": pooled, "forecast": fc, "asked": asked}


def _cell(row, key, fmt=lambda v: v):
    return row["suppressed"] if row.get("suppressed") else fmt(row[key])


def _rs(n):
    return "-" if n is None else f"₹{n:,}"


def _table(head, rows):
    th = "".join(f"<th>{html.escape(h)}</th>" for h in head)
    tr = "".join("<tr>" + "".join(f"<td>{html.escape(str(c))}</td>" for c in row) + "</tr>" for row in rows)
    return f"<table><thead><tr>{th}</tr></thead><tbody>{tr or '<tr><td colspan=9>Nothing yet.</td></tr>'}</tbody></table>"


def render(d):
    pooled = _table(["Item", "Supplier", "Committed units", "Interest only", "Clearing price", "Next tier", "Households"],
                    [[p["item"], p["supplier"], _cell(p, "committed"), _cell(p, "interest"), _rs(p["price"]),
                      f"{p['next_min']} units at {_rs(p['next_price'])}" if p["next_min"] else "Best tier reached", _cell(p, "households")]
                     for p in d["pooled"]])
    fc = _table(["Item", "Next month, district", "Price you could guarantee", "Pre-paid volume"],
                [[f["item"], f"{f['units']} units across {f['villages']} villages", _rs(f["price"]), _rs(f["revenue"])] for f in d["forecast"]])
    asked = _table(["Asked for", "Households", "Units", "Price agreed by", "Typical quote"],
                   [[a["item"] or "Other request", _cell(a, "households"), _cell(a, "units"),
                     _cell(a, "agreed", lambda v: f"{v} household(s)"), _cell(a, "median_price", _rs)] for a in d["asked"]])
    return f"""<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>Gaon Mandi demand desk</title><style>
:root{{color-scheme:dark;--bg:#0b0a10;--ink:#f2f0fa;--mute:#a9a4c0;--line:#272339;--p:#8b5cf6}}
body{{margin:0;background:var(--bg);color:var(--ink);font:16px/1.55 system-ui,sans-serif}}
main{{max-width:980px;margin:0 auto;padding:40px 16px 72px}}
h1{{font-size:30px;margin:0 0 6px}} h2{{font-size:18px;margin:38px 0 4px}} p{{color:var(--mute);margin:4px 0 12px}}
.wrap{{overflow-x:auto;border:1px solid var(--line);border-radius:14px}}
table{{border-collapse:collapse;width:100%;font-size:14px}} th,td{{text-align:left;padding:11px 14px;border-bottom:1px solid var(--line);white-space:nowrap}}
th{{color:var(--mute);font-weight:500}} tr:last-child td{{border:0}} .tag{{color:var(--p)}}
</style></head><body><main>
<h1>Gaon Mandi <span class="tag">demand desk</span></h1>
<p>For brands and distributors. Read-only, no login. Demand here is paid-for commitment, so you can plan on it.</p>
<h2>Committed this cycle</h2>
<p>Only units backed by a refundable deposit count. Interest without a deposit is shown separately and never moves the price.</p>
<div class="wrap">{pooled}</div>
<h2>Forecast for next month</h2>
<p>Weighted level plus trend with a festival uplift. Built on illustrative demo history until real cycles accumulate.</p>
<div class="wrap">{fc}</div>
<h2>Asked for, not stocked</h2>
<p>Things villagers asked for outside the staples, and what a city shop quoted. This is the long tail nobody has recorded before.</p>
<div class="wrap">{asked}</div>
</main></body></html>"""
