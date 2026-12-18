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
    groups = defaultdict(lambda: {"item": "", "households": set(), "units": 0, "agreed": set(), "prices": []})
    for r in snap["requests"]:
        if r.get("batch_id"):
            continue
        g = groups[r["name"]["en"].strip().lower()]
        g["item"] = g["item"] or r["name"]["en"]
        g["households"].add(r["hh"])
        g["units"] += r["qty"]
        if r["status"] in QUOTED:
            g["agreed"].add(r["hh"])
        if r.get("quote"):
            g["prices"].append(r["quote"]["unit_price"])
    asked = sorted(({"item": g["item"], "households": len(g["households"]), "units": g["units"], "agreed": len(g["agreed"]),
                     "median_price": round(statistics.median(g["prices"])) if g["prices"] else None} for g in groups.values()),
                   key=lambda x: (-x["households"], -x["units"]))
    asked = [a if a["households"] >= k else {"item": None, "households": None, "units": None, "agreed": None, "median_price": None,
                                             "suppressed": SUPPRESSED.format(k=k)} for a in asked]
    batch = snap["oil_batch"]
    oil = next(p for p in pooled if p["item"] == "Sunflower Oil")
    if oil.get("suppressed"):
        batch = None
    return {"cycle_status": snap["cycle"]["status"], "village": snap["cycle"]["village"], "oil_batch": batch,
            "pooled": pooled, "forecast": fc, "asked": asked}


def _cell(row, key, fmt=lambda v: v):
    return row["suppressed"] if row.get("suppressed") else fmt(row[key])


def _rs(n):
    return "-" if n is None else f"₹{n:,}"


def _table(head, rows):
    th = "".join(f"<th>{html.escape(h)}</th>" for h in head)
    tr = "".join("<tr>" + "".join(f"<td>{html.escape(str(c))}</td>" for c in row) + "</tr>" for row in rows)
    return f"<table><thead><tr>{th}</tr></thead><tbody>{tr or '<tr><td colspan=9>Nothing yet.</td></tr>'}</tbody></table>"


def render(d):
    batch = d["oil_batch"]
    shipment = ""
    if batch:
        stage = {"READY": "Paid at lock · awaiting city shop", "ORDERED": "Prepared by city shop",
                 "PACKED": "In transit", "AT_VILLAGE": "At kirana · pickup underway", "DELIVERED": "Picked up"}
        shipment = (
            "<h2>Sunflower oil · locked village order</h2>"
            "<p>The same batch follows the city shop, shipment and kirana handover. Payments are simulated.</p>"
            '<div class="wrap">' +
            _table(["Batch", "Village", "Paid packs", "Group price", "Shipment", "Stage", "Picked up"],
                   [[batch["id"], batch["village"], batch["units"], _rs(batch["unit_price"]),
                     batch.get("shipment", "—"), stage[batch["status"]], f'{batch["picked_up_units"]} / {batch["units"]} packs']]) +
            "</div><p>" +
            f'Wholesale order {_rs(batch["wholesale"])} · platform fee {_rs(batch["platform_fee"])} · '
            f'supplier proceeds {_rs(batch["supplier_net"])} after fee, before production costs.</p>'
        )
    pooled = _table(["Item", "Supplier", "Committed units", "Interest only", "Current tier price", "Next tier", "Households"],
                    [[p["item"], p["supplier"], _cell(p, "committed"), _cell(p, "interest"), _rs(p["price"]),
                      f"{p['next_min']} units at {_rs(p['next_price'])}" if p["next_min"] else "Best tier reached", _cell(p, "households")]
                     for p in d["pooled"]])
    fc = _table(["Item", "Estimated units next month", "Indicative tier price", "Estimated sales value"],
                [[f["item"], f"{f['units']} units across {f['villages']} villages", _rs(f["price"]), _rs(f["revenue"])] for f in d["forecast"]])
    asked = _table(["Requested product", "Households asking", "Units requested", "Households that accepted a quote", "Typical quote per unit"],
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
.nav{{display:flex;justify-content:space-between;gap:12px;flex-wrap:wrap;margin-bottom:20px;color:var(--mute);font-size:14px}}
.nav a{{color:#c6adff}} .eyebrow{{color:#c6adff;font-size:13px;font-weight:650}}
</style></head><body><main>
<div class="nav"><a href="/">← Back to Gaon Mandi</a><span>Demo data · Read-only</span></div>
<div class="eyebrow">{html.escape(d["village"])} · {html.escape(d["cycle_status"].lower().capitalize())} buying cycle</div>
<h1>Gaon Mandi <span class="tag">demand desk</span></h1>
<p>See what households asked for, what they committed to buy this cycle, and what they may need next month.</p>
{shipment}
<h2>Requested products outside the catalogue</h2>
<p>Use these requests to spot demand for products a village shop might not carry. A household that accepts a quote is taking the next step towards purchase.</p>
<div class="wrap">{asked}</div>
<h2>Committed this cycle</h2>
<p>Commitments are backed by deposits. On an open cycle the balance is still due. Interest counts separately and never moves the price.</p>
<div class="wrap">{pooled}</div>
<h2>Forecast for next month</h2>
<p>Estimates based on illustrative buying history. Estimated sales value is forecast units multiplied by the indicative tier price.</p>
<div class="wrap">{fc}</div>
</main></body></html>"""
