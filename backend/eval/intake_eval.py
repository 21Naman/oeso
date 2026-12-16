"""Score the rules-based Intake (no LLM, deterministic) on eval/intake_set.json; writes eval/results.json["intake"].
Usage: python eval/intake_eval.py (from backend/).

intent accuracy: predicted intent == label.
item match (exact): predicted multiset of (sku or 'open', qty) == labelled multiset. Scored on order-labelled
utterances only (n_orders): the app ignores items for questions and status.
item match (sku only): same but ignoring quantity.
"""
import json
import pathlib
import sys
from collections import Counter

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))
from app import agents, gnani  # noqa: E402
from backtest import merge_write  # noqa: E402

SET = pathlib.Path(__file__).with_name("intake_set.json")


def run(rows=None):
    gnani.llm_enabled = lambda: False  # the rules lane only: this measures the offline fallback
    rows = rows or json.loads(SET.read_text())
    per = {}
    misses = []
    for r in rows:
        out = agents.intake(r["text"], r["lang"])
        got = [(i.get("sku_id") if i["kind"] == "pooled" else "open", i["qty"]) for i in out["items"]]
        want = [(i["sku"], i["qty"]) for i in r["items"]]
        ok_intent = out["intent"] == r["intent"]
        ok_exact = Counter(got) == Counter(want)
        ok_sku = Counter(s for s, _ in got) == Counter(s for s, _ in want)
        b = per.setdefault(r["lang"], {"n": 0, "n_orders": 0, "intent": 0, "item_exact": 0, "item_sku": 0})
        b["n"] += 1
        b["intent"] += ok_intent
        is_order = r["intent"] == "order"
        b["n_orders"] += is_order
        b["item_exact"] += ok_exact and is_order
        b["item_sku"] += ok_sku and is_order
        if not ok_intent or (is_order and not ok_exact):
            misses.append({"text": r["text"], "lang": r["lang"], "want_intent": r["intent"], "got_intent": out["intent"],
                           "want": want, "got": got})
    tot = {k: sum(b[k] for b in per.values()) for k in ("n", "n_orders", "intent", "item_exact", "item_sku")}
    per["all"] = tot
    for b in per.values():
        b["intent_acc"] = round(b["intent"] / b["n"], 3)
        for k in ("item_exact", "item_sku"):
            b[k + "_acc"] = round(b[k] / b["n_orders"], 3)
    return {"via": "rules (no LLM)", "per_language": per, "misses": misses}


if __name__ == "__main__":
    res = run()
    print(f"{'lang':<6}{'n':>4}{'orders':>7}{'intent':>9}{'item exact':>12}{'item sku':>10}")
    for lang, b in res["per_language"].items():
        print(f"{lang:<6}{b['n']:>4}{b['n_orders']:>7}{b['intent_acc']:>9}{b['item_exact_acc']:>12}{b['item_sku_acc']:>10}")
    for m in res["misses"]:
        print("MISS", m)
    merge_write("intake", res)
