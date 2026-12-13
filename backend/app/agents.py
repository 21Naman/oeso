"""The four agents. Each does one visible job and logs to the shared trace the UI shows live.

  Intake    voice/text in any Indian language -> structured basket   (LLM JSON, with a rules fallback)
  Market    answers questions with tools + RAG, quotes live prices    (LLM tool-calling loop, with a fallback)
  Guardian  anti-manipulation rules live in store.py; here it explains alerts in plain language
  Forecast  transparent demand model in forecast.py; here it writes the supplier brief
"""
import json
import re
import time

from . import gnani
from .catalog import SKU_BY_ID, SKUS
from .rag import index
from .store import next_tier, store, tier_price

NUMBER_WORDS = {
    # Kannada
    "ಒಂದು": 1, "ಎರಡು": 2, "ಮೂರು": 3, "ನಾಲ್ಕು": 4, "ಐದು": 5, "ಆರು": 6, "ಏಳು": 7, "ಎಂಟು": 8, "ಒಂಬತ್ತು": 9, "ಹತ್ತು": 10,
    "ondu": 1, "eradu": 2, "mooru": 3, "nalku": 4, "aidu": 5, "aaru": 6, "elu": 7, "entu": 8, "hattu": 10,
    # Hindi
    "एक": 1, "दो": 2, "तीन": 3, "चार": 4, "पांच": 5, "पाँच": 5, "छह": 6, "छः": 6, "सात": 7, "आठ": 8, "नौ": 9, "दस": 10,
    "ek": 1, "do": 2, "teen": 3, "char": 4, "paanch": 5, "panch": 5, "saat": 7, "das": 10,
    # English
    "one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6, "seven": 7, "eight": 8, "nine": 9, "ten": 10,
}
KN_DIGITS = str.maketrans("೦೧೨೩೪೫೬೭೮೯", "0123456789")
HI_DIGITS = str.maketrans("०१२३४५६७८९", "0123456789")
TOKEN = re.compile(r"[^\s,.;:!?()\"'।|/\\\-]+")


def detect_lang(text, hint=None):
    """The language of the utterance decides the reply language. Script wins; for Latin script trust the STT hint."""
    kn = sum("ಀ" <= c <= "೿" for c in text)
    hi = sum("ऀ" <= c <= "ॿ" for c in text)
    if kn > hi and kn:
        return "kn"
    if hi:
        return "hi"
    return hint if hint in ("kn", "hi") else "en"


def _num(tok):
    tok = tok.translate(KN_DIGITS).translate(HI_DIGITS).lower()
    if tok.isdigit():
        return int(tok)
    return NUMBER_WORDS.get(tok)


def rules_intake(text):
    """Deterministic fallback: alias match + nearby number word. Keeps the demo alive with no network."""
    toks = TOKEN.findall(text)
    used, found, last_hit = set(), {}, {}
    for i, t in enumerate(toks):
        low = t.lower()
        for sku in SKUS:
            if any(a.lower() in low or (len(low) > 2 and low in a.lower() and len(low) >= 4) for a in sku["aliases"]):
                if i - last_hit.get(sku["id"], -9) <= 1:  # "ತೊಗರಿ ಬೇಳೆ" is one item, not two
                    last_hit[sku["id"]] = i
                    break
                last_hit[sku["id"]] = i
                qty = None
                for j in list(range(i - 1, max(-1, i - 4), -1)) + [i + 1, i + 2]:
                    if 0 <= j < len(toks) and j not in used and _num(toks[j]) is not None:
                        qty, _ = _num(toks[j]), used.add(j)
                        break
                found[sku["id"]] = found.get(sku["id"], 0) + (qty or 1)
                break
    return [{"sku_id": k, "qty": v} for k, v in found.items()]


INTAKE_SYSTEM = (
    "You are the Intake agent for a village group-buying app in India. The user speaks Kannada, Hindi, English or a mix. "
    "Extract what they want to buy. Reply with JSON only: "
    '{"language":"kn|hi|en","items":[{"sku_id":"...","qty":1}],"confidence":0.0}. '
    "Use only these sku_ids: " + "; ".join(f"{s['id']} = {s['names']['en']} ({s['unit']})" for s in SKUS) +
    ". qty is a whole number of packs (default 1). If nothing matches, return an empty items list."
)


def intake(text, hint=None):
    t0 = time.time()
    lang = detect_lang(text, hint)
    items, via = [], "rules"
    if gnani.llm_enabled():
        try:
            msg = gnani.chat([{"role": "system", "content": INTAKE_SYSTEM}, {"role": "user", "content": text}],
                             json_mode=True, max_tokens=300, temperature=0)
            data = json.loads(msg["content"])
            items = [{"sku_id": i["sku_id"], "qty": int(i.get("qty", 1))} for i in data.get("items", [])
                     if i.get("sku_id") in SKU_BY_ID and int(i.get("qty", 1)) > 0]
            via = "evon-v3.5"
        except Exception as e:  # network, quota, bad JSON: fall back, never fail the villager
            store.add_trace("Intake", "warn", f"LLM unavailable ({type(e).__name__}); using rules parser")
            items = []
    if not items:
        items, via = rules_intake(text), "rules"
    ms = round((time.time() - t0) * 1000)
    store.add_trace("Intake", "parse", f"“{text}” → " + (", ".join(f"{i['qty']}× {SKU_BY_ID[i['sku_id']]['names']['en']}" for i in items) or "nothing recognised"),
                    ms, {"via": via, "lang": lang})
    return {"language": lang, "items": items, "via": via, "ms": ms}


# ---------------------------------------------------------------- replies (templates keep numbers exact in every language)
T = {
    "kn": {
        "parsed": "ಸರಿ {name}, ನಿಮ್ಮ ಆರ್ಡರ್: {items}. ಗುಂಪು ಖರೀದಿಯಲ್ಲಿ ನೀವು ಸುಮಾರು {save} ರೂಪಾಯಿ ಉಳಿಸಬಹುದು. ಖಚಿತಪಡಿಸಲು ಬಟನ್ ಒತ್ತಿ.",
        "none": "ಕ್ಷಮಿಸಿ, ಯಾವ ಸಾಮಾನು ಬೇಕು ಎಂದು ಅರ್ಥವಾಗಲಿಲ್ಲ. ಇನ್ನೊಮ್ಮೆ ಹೇಳಿ.",
        "done": "ನಿಮ್ಮ ಆರ್ಡರ್ ದಾಖಲಾಯಿತು. {line}",
        "line": "{item}: ಈಗಿನ ಬೆಲೆ {price} ರೂಪಾಯಿ, ಎಲ್ಲರಿಗೂ ಒಂದೇ ಬೆಲೆ.{more}",
        "more": " ಇನ್ನೂ {need} ಪ್ಯಾಕ್ ಬುಕ್ ಆದರೆ ಬೆಲೆ {next} ರೂಪಾಯಿ ಆಗುತ್ತದೆ.",
    },
    "hi": {
        "parsed": "ठीक है {name}, आपका ऑर्डर: {items}। समूह खरीद से आप लगभग {save} रुपये बचाएंगे। पक्का करने के लिए बटन दबाएँ।",
        "none": "माफ़ कीजिए, समझ नहीं आया कि कौन सा सामान चाहिए। कृपया दोबारा बोलें।",
        "done": "आपका ऑर्डर दर्ज हो गया। {line}",
        "line": "{item}: अभी का भाव {price} रुपये, सबके लिए एक ही भाव।{more}",
        "more": " {need} पैक और बुक हुए तो भाव {next} रुपये हो जाएगा।",
    },
    "en": {
        "parsed": "Okay {name}, your order: {items}. You could save about Rs {save} by buying together. Press the button to confirm.",
        "none": "Sorry, I could not tell which items you want. Please say it again.",
        "done": "Your order is recorded. {line}",
        "line": "{item}: price now Rs {price}, the same for everyone.{more}",
        "more": " {need} more packs and the price drops to Rs {next}.",
    },
}


def item_label(sku_id, qty, lang):
    return f"{qty} × {SKU_BY_ID[sku_id]['names'][lang]}"


def projected_saving(items):
    save = 0
    for it in items:
        sku = SKU_BY_ID[it["sku_id"]]
        qty_after = store.effective(sku["id"]) + it["qty"]
        price = tier_price(sku, qty_after)
        if price == sku["retail"]:
            nxt = next_tier(sku, qty_after)
            price = nxt[1] if nxt else price
        save += (sku["retail"] - price) * it["qty"]
    return save


def reply_for_parse(items, lang, name):
    lang = lang if lang in T else "en"
    t = T[lang]
    if not items:
        return t["none"]
    return t["parsed"].format(name=name, items=", ".join(item_label(i["sku_id"], i["qty"], lang) for i in items),
                              save=projected_saving(items))


def reply_for_commit(results, lang):
    lang = lang if lang in T else "en"
    t = T[lang]
    lines = []
    for r in results:
        if not r.get("ok"):
            if r.get("reason"):
                lines.append(r["reason"])
            continue
        if r.get("code") not in ("ACTIVE", "INTEREST"):
            continue
        sku = SKU_BY_ID[r["sku_id"]]
        more = t["more"].format(need=r["need"], next=r["next_price"]) if r.get("next_min") else ""
        lines.append(t["line"].format(item=sku["names"][lang], price=r["price"], more=more))
    return t["done"].format(line=" ".join(lines)) if lines and any(x for x in results if x.get("ok")) else (" ".join(lines) or t["none"])


# ---------------------------------------------------------------- Market agent: tool-calling assistant
TOOLS = [
    {"type": "function", "function": {
        "name": "search_kb", "description": "Search the village-buying knowledge base (group-buy rules, fair prices, product safety, how it works).",
        "parameters": {"type": "object", "properties": {"query": {"type": "string"}}, "required": ["query"]}}},
    {"type": "function", "function": {
        "name": "market_status", "description": "Live pool size, current price and next tier for one item.",
        "parameters": {"type": "object", "properties": {"sku_id": {"type": "string", "enum": [s["id"] for s in SKUS]}}, "required": ["sku_id"]}}},
    {"type": "function", "function": {
        "name": "check_price", "description": "Is a price the villager was quoted fair? Compares with town reference and the group price.",
        "parameters": {"type": "object", "properties": {"sku_id": {"type": "string", "enum": [s["id"] for s in SKUS]}, "price": {"type": "number"}}, "required": ["sku_id", "price"]}}},
]


def tool_market_status(sku_id):
    v = store.sku_view(SKU_BY_ID[sku_id])
    return {k: v[k] for k in ("id", "unit", "retail", "price", "qty", "next_min", "next_price", "need", "participants")}


def tool_check_price(sku_id, price):
    sku = SKU_BY_ID[sku_id]
    ref, group = sku["ref_price"], tier_price(sku, store.effective(sku_id))
    verdict = "fair" if price <= ref * 1.03 else "high"
    return {"quoted": price, "town_reference": ref, "village_retail": sku["retail"], "group_price_now": group,
            "verdict": verdict, "extra_paid_vs_group": round(price - group, 2),
            "note": "Reference prices are illustrative; connect Agmarknet/retail survey feeds for production."}


def run_tool(name, args):
    if name == "search_kb":
        return [{"source": h["id"], "title": f"{h['doc']}: {h['heading']}", "text": h["text"][:700]} for h in index.search(args.get("query", ""), 3)]
    if name == "market_status":
        return tool_market_status(args["sku_id"])
    if name == "check_price":
        return tool_check_price(args["sku_id"], float(args["price"]))
    return {"error": "unknown tool"}


ASK_SYSTEM = (
    "You are Gaon Mandi's Market agent helping a villager in India. Answer in the SAME language as the question "
    "(Kannada, Hindi or English), in 2-4 short, warm, plain sentences. Always use tools for prices, pool status and rules; "
    "never invent numbers. Cite knowledge-base sources by putting the exact 'source' value from search_kb in square brackets, for example [trust_and_safety#0]. Prices and allocations are public to everyone; each person "
    "pays only for their own order. Never give investment advice."
)


def ask(question, lang_hint=None):
    t0 = time.time()
    lang = detect_lang(question, lang_hint)
    calls, sources = [], []
    if gnani.llm_enabled():
        try:
            msgs = [{"role": "system", "content": ASK_SYSTEM}, {"role": "user", "content": question}]
            for _ in range(4):
                m = gnani.chat(msgs, tools=TOOLS, max_tokens=500)
                if not m.get("tool_calls"):
                    ms = round((time.time() - t0) * 1000)
                    store.add_trace("Market", "answer", f"answered via {len(calls)} tool call(s)", ms, {"calls": calls})
                    return {"answer": (m.get("content") or "").strip(), "sources": sources, "tool_calls": calls, "via": "evon-v3.5", "lang": lang, "ms": ms}
                msgs.append(m)
                for tc in m["tool_calls"]:
                    args = json.loads(tc["function"]["arguments"] or "{}")
                    out = run_tool(tc["function"]["name"], args)
                    calls.append({"tool": tc["function"]["name"], "args": args})
                    if tc["function"]["name"] == "search_kb":
                        sources += [{"id": o["source"], "title": o["title"]} for o in out]
                    store.add_trace("Market", "tool", f"{tc['function']['name']}({json.dumps(args, ensure_ascii=False)})")
                    msgs.append({"role": "tool", "tool_call_id": tc["id"], "content": json.dumps(out, ensure_ascii=False)})
        except Exception as e:
            store.add_trace("Market", "warn", f"LLM unavailable ({type(e).__name__}); answering from the knowledge base")
    hits = index.search(question, 2)
    sources = [{"id": h["id"], "title": f"{h['doc']}: {h['heading']}"} for h in hits]
    calls = [{"tool": "search_kb", "args": {"query": question}}]
    store.add_trace("Market", "tool", f"search_kb({json.dumps(question, ensure_ascii=False)}) → {len(hits)} passages")
    answer = "\n\n".join(h["text"].split("\n", 1)[-1].strip()[:420] for h in hits) or {
        "kn": "ಕ್ಷಮಿಸಿ, ಇದಕ್ಕೆ ಉತ್ತರ ಸಿಗಲಿಲ್ಲ.", "hi": "माफ़ कीजिए, इसका जवाब नहीं मिला।"}.get(lang, "Sorry, I could not find an answer.")
    ms = round((time.time() - t0) * 1000)
    return {"answer": answer, "sources": sources, "tool_calls": calls, "via": "retrieval", "lang": lang, "ms": ms}


# ---------------------------------------------------------------- Guardian explanation
def explain_alert(alert_id, lang="en"):
    a = next((x for x in store.alerts if x["id"] == alert_id), None)
    if not a:
        return {"text": ""}
    base = a["detail"]
    if gnani.llm_enabled() and lang != "en":
        try:
            m = gnani.chat([{"role": "system", "content": "Translate for a village SHG leader into simple "
                             + {"kn": "Kannada", "hi": "Hindi"}[lang] + ". Keep all numbers. 2 sentences max."},
                            {"role": "user", "content": base}], max_tokens=250, temperature=0)
            store.add_trace("Guardian", "explain", f"explained {alert_id} in {lang}")
            return {"text": m["content"].strip(), "via": "evon-v3.5"}
        except Exception:
            pass
    return {"text": base, "via": "template"}
