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


def _is_indic(s):
    return any("\u0900" <= c <= "\u0dff" for c in s)


def _alias_hit(low, sku):
    """'oil' must not match 'toilet'. Latin aliases match whole words; Indic aliases may carry suffixes."""
    for a in sku["aliases"]:
        a = a.lower()
        if (a in low) if _is_indic(a) else (low == a):
            return True
    return False


def rules_intake(text):
    """Deterministic fallback: alias match + nearby number word. Keeps the demo alive with no network."""
    toks = TOKEN.findall(text)
    used, found, last_hit = set(), {}, {}
    for i, t in enumerate(toks):
        low = t.lower()
        for sku in SKUS:
            if _alias_hit(low, sku):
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
    "Decide the intent and extract EVERY item the person asks for, even items you do not recognise. Reply with JSON only: "
    '{"intent":"order|question|status","items":[{"name_en":"English name","original":"as spoken","qty":1,"notes":"","match":null}]}. '
    "intent is order when they ask to buy something, question when they ask how something works, status when they ask about their order. "
    "qty is a whole number (default 1). notes holds size, brand or colour if said. "
    "match is a hint only: set it to one of these sku ids when the item is that staple, otherwise null: "
    + "; ".join(f"{s['id']} = {s['names']['en']}" for s in SKUS) + "."
)

SPLIT = re.compile(r",|;|\band\b|\baur\b|\bmattu\b|ಮತ್ತು|और|(?<!\S)&(?!\S)", re.I)
FILLERS = {
    "need", "want", "please", "pls", "beku", "chahiye", "chahie", "mujhe", "i", "me", "my", "a", "an", "the", "some", "of", "to",
    "for", "buy", "get", "give", "send", "would", "like", "also", "and", "kg", "kgs", "litre", "liter", "litres", "liters",
    "packet", "packets", "pack", "packs", "piece", "pieces", "ನನಗೆ", "ಬೇಕು", "ಬೇಕಾಗಿದೆ", "ದಯವಿಟ್ಟು", "ಕೆಜಿ", "ಲೀಟರ್",
    "बेकु", "चाहिए", "चाहिये", "मुझे", "कृपया", "कीजिए", "किलो", "लीटर", "पैकेट", "हमें", "ek", "kripya",
}
STATUS_PHRASES = ("where is my order", "order status", "status of my order", "my order status", "ಆರ್ಡರ್ ಎಲ್ಲಿ", "ऑर्डर कहां", "ऑर्डर कहाँ")
QUESTION_STARTS = ("how ", "what ", "why ", "where can", "when ", "can i", "can we", "who ", "is it", "do i", "does ", "kitna", "kaise",
                   "kya ", "kyun", "ಹೇಗೆ", "ಎಷ್ಟು", "ಯಾಕೆ", "ಏಕೆ", "ಯಾರು", "कैसे", "क्या", "कितना", "क्यों", "कौन")
BUY_WORDS = ("need", "want", "get me", "give me", "beku", "bekku", "chahiye", "chahie", "ಬೇಕು", "ಬೇಕಾಗಿದೆ", "चाहिए", "चाहिये", "दे दो", "ತನ್ನಿ")
MAX_ITEMS = 8


def _sku_match(text):
    hits = rules_intake(text)
    return hits[0]["sku_id"] if hits else None


def _strip_qty_words(text):
    """A spoken name like 'ಒಂದು ಪಿಂಪಲ್ ಪ್ಯಾಚ್' must not carry its own quantity word into the item name."""
    words = str(text or "").split()
    while len(words) > 1 and _num(words[0]) is not None:
        words.pop(0)
    return " ".join(words)


OPEN_MAX_QTY = 20


def _clean_item(name, qty=1, notes="", original=None, match=None):
    name = " ".join(_strip_qty_words(name).split())[:80]
    original = _strip_qty_words(original) if original else original
    if not name:
        return None
    try:
        qty = int(qty)
    except (TypeError, ValueError):
        qty = 1
    qty = max(1, min(qty, SKU_BY_ID[match]["cap"] if match in SKU_BY_ID else OPEN_MAX_QTY))
    if match in SKU_BY_ID:
        return {"kind": "pooled", "sku_id": match, "name_en": SKU_BY_ID[match]["names"]["en"],
                "original": original or name, "qty": qty, "notes": notes}
    return {"kind": "open", "name_en": name, "original": original or name, "qty": qty, "notes": notes}


def _merge_pooled(items):
    out, seen = [], {}
    for it in items:
        if it["kind"] == "pooled" and it["sku_id"] in seen:
            seen[it["sku_id"]]["qty"] += it["qty"]
            continue
        if it["kind"] == "pooled":
            seen[it["sku_id"]] = it
        out.append(it)
    return out


def rules_open_intake(text):
    """Fallback for any item: split into pieces, drop quantity and filler words, keep the rest as the item name."""
    items = []
    for seg in SPLIT.split(text):
        toks = TOKEN.findall(seg)
        qty, kept = None, []
        for t in toks:
            n = _num(t)
            if n is not None and qty is None:
                qty = n
            elif n is None and t.lower() not in FILLERS:
                kept.append(t)
        name = " ".join(kept)
        match = _sku_match(seg)
        if match and not all(_alias_hit(t.lower(), SKU_BY_ID[match]) for t in kept):
            match = None  # 'rice cooker', 'oil lamp', 'toilet cleaner' are not the staple
        it = _clean_item(name, qty if qty and qty >= 1 else 1, original=name, match=match)
        if it:
            items.append(it)
    return _merge_pooled(items)[:MAX_ITEMS]


def _rules_intent(text, items):
    low = " ".join(text.lower().split())
    has_buy = any(w in low for w in BUY_WORDS)
    if not has_buy and any(p in low for p in STATUS_PHRASES):
        return "status"
    if not has_buy and (low.startswith(QUESTION_STARTS) or low.endswith("?")):
        return "question"
    return "order" if items else "question"


def _llm_intake(text):
    msg = gnani.chat([{"role": "system", "content": INTAKE_SYSTEM}, {"role": "user", "content": text}],
                     json_mode=True, max_tokens=500, temperature=0)
    data = json.loads(msg["content"])
    items = []
    for i in data.get("items") or []:
        try:
            qty = int(i.get("qty", 1))
        except (TypeError, ValueError):
            continue
        if qty < 1:
            continue
        match = i.get("match") if i.get("match") in SKU_BY_ID else None
        it = _clean_item(i.get("name_en"), qty, str(i.get("notes") or "")[:200], str(i.get("original") or "").strip()[:80] or None, match)
        if it:
            items.append(it)
    items = _merge_pooled(items)[:MAX_ITEMS]
    intent = data.get("intent") if data.get("intent") in ("order", "question", "status") else None
    return (intent or ("order" if items else "question")), items


def intake(text, hint=None):
    t0 = time.time()
    lang = detect_lang(text, hint)
    items, intent, via = [], None, "rules"
    if gnani.llm_enabled():
        try:
            intent, items = _llm_intake(text)
            via = "evon-v3.5"
            if intent == "order" and not items:
                intent = None
        except Exception as e:  # network, quota, bad JSON: fall back, never fail the villager
            store.add_trace("Intake", "warn", f"LLM unavailable ({type(e).__name__}); using rules parser")
            items, intent = [], None
    if intent is None:
        items, via = rules_open_intake(text), "rules"
        intent = _rules_intent(text, items)
    if intent != "order":
        items = [] if intent == "question" else items
    ms = round((time.time() - t0) * 1000)
    store.add_trace("Intake", "parse", f"“{text}” [{intent}] → " + (", ".join(f"{i['qty']}× {i['name_en']}" + ("" if i["kind"] == "pooled" else " (open)") for i in items) or "nothing to order"),
                    ms, {"via": via, "lang": lang, "intent": intent})
    return {"language": lang, "intent": intent, "items": items, "via": via, "ms": ms}


# ---------------------------------------------------------------- replies (templates keep numbers exact in every language)
T = {
    "kn": {
        "parsed": "ಸರಿ {name}, ನಿಮ್ಮ ಆರ್ಡರ್: {items}. ಗುಂಪು ಖರೀದಿಯಲ್ಲಿ ನೀವು ಸುಮಾರು {save} ರೂಪಾಯಿ ಉಳಿಸಬಹುದು. ಖಚಿತಪಡಿಸಲು ಬಟನ್ ಒತ್ತಿ.",
        "none": "ಕ್ಷಮಿಸಿ, ಯಾವ ಸಾಮಾನು ಬೇಕು ಎಂದು ಅರ್ಥವಾಗಲಿಲ್ಲ. ಇನ್ನೊಮ್ಮೆ ಹೇಳಿ.",
        "done": "ನಿಮ್ಮ ಆರ್ಡರ್ ದಾಖಲಾಯಿತು. {line}",
        "line": "{item}: ಈಗಿನ ಬೆಲೆ {price} ರೂಪಾಯಿ, ಎಲ್ಲರಿಗೂ ಒಂದೇ ಬೆಲೆ.{more}",
        "more": " ಇನ್ನೂ {need} ಪ್ಯಾಕ್ ಬುಕ್ ಆದರೆ ಬೆಲೆ {next} ರೂಪಾಯಿ ಆಗುತ್ತದೆ.",
        "open_note": " {open} ಗೆ ಅಂಗಡಿಯವರು ಬೆಲೆ ಹುಡುಕುತ್ತಾರೆ. ಈಗ ಏನೂ ಹಣ ಕಟ್ಟಬೇಕಿಲ್ಲ.",
        "open_only": "ಸರಿ {name}, ನೀವು ಕೇಳಿದ್ದು: {items}. ಅಂಗಡಿಯವರು ಬೆಲೆ ಹುಡುಕುತ್ತಾರೆ. ಈಗ ಏನೂ ಹಣ ಕಟ್ಟಬೇಕಿಲ್ಲ. ಖಚಿತಪಡಿಸಲು ಬಟನ್ ಒತ್ತಿ.",
        "requested": "{item} ಗೆ ಬೆಲೆ ಹೇಳಲು ಅಂಗಡಿಯವರನ್ನು ಕೇಳಿದ್ದೇನೆ. ಇಲ್ಲಿ ನಿಮಗೆ ಕಾಣಿಸುತ್ತದೆ.",
        "status": "ನಿಮ್ಮ ಗುಂಪು ಆರ್ಡರ್: {n_commit}, ಬೆಲೆ ಕೇಳಿದ ವಸ್ತುಗಳು: {n_req}.{list}",
    },
    "hi": {
        "parsed": "ठीक है {name}, आपका ऑर्डर: {items}। समूह खरीद से आप लगभग {save} रुपये बचाएंगे। पक्का करने के लिए बटन दबाएँ।",
        "none": "माफ़ कीजिए, समझ नहीं आया कि कौन सा सामान चाहिए। कृपया दोबारा बोलें।",
        "done": "आपका ऑर्डर दर्ज हो गया। {line}",
        "line": "{item}: अभी का भाव {price} रुपये, सबके लिए एक ही भाव।{more}",
        "more": " {need} पैक और बुक हुए तो भाव {next} रुपये हो जाएगा।",
        "open_note": " {open} के लिए दुकानदार भाव पता करेगा। अभी कुछ पैसा नहीं कटेगा।",
        "open_only": "ठीक है {name}, आपने माँगा: {items}। दुकानदार भाव पता करेगा। अभी कुछ पैसा नहीं कटेगा। पक्का करने के लिए बटन दबाएँ।",
        "requested": "मैंने {item} का भाव पूछने के लिए दुकानदार से कहा है। आपको यहीं दिखेगा।",
        "status": "आपके समूह ऑर्डर: {n_commit}, भाव के लिए माँगी गई चीज़ें: {n_req}।{list}",
    },
    "en": {
        "parsed": "Okay {name}, your order: {items}. You could save about Rs {save} by buying together. Press the button to confirm.",
        "none": "Sorry, I could not tell which items you want. Please say it again.",
        "done": "Your order is recorded. {line}",
        "line": "{item}: price now Rs {price}, the same for everyone.{more}",
        "more": " {need} more packs and the price drops to Rs {next}.",
        "open_note": " For {open} the shop will find a price. Nothing is charged yet.",
        "open_only": "Okay {name}, you asked for: {items}. The shop will find a price. Nothing is charged yet. Press the button to confirm.",
        "requested": "I have asked the shop for a price for {item}. You will see it here.",
        "status": "Your group orders: {n_commit}. Items waiting for a price: {n_req}.{list}",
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
    pooled = [i for i in items if i.get("kind", "pooled") == "pooled"]
    opens = [i for i in items if i.get("kind") == "open"]
    open_names = ", ".join(f"{i['qty']} × {i['original'] if lang != 'en' else i['name_en']}" for i in opens)
    if not pooled:
        return t["open_only"].format(name=name, items=open_names)
    text = t["parsed"].format(name=name, items=", ".join(item_label(i["sku_id"], i["qty"], lang) for i in pooled),
                              save=projected_saving(pooled))
    return text + (t["open_note"].format(open=open_names) if opens else "")


T["kn"]["cancelled"] = "ಆರ್ಡರ್ ರದ್ದುಪಡಿಸಲಾಗಿದೆ. ನಿಮ್ಮ ಠೇವಣಿ ಬಿಡುಗಡೆಯಾಗಿದೆ."
T["hi"]["cancelled"] = "ऑर्डर रद्द हो गया। आपकी जमा राशि मुक्त कर दी गई।"
T["en"]["cancelled"] = "Order cancelled. Your deposit is released."


def reply_for_commit(results, lang):
    lang = lang if lang in T else "en"
    t = T[lang]
    done = [r for r in results if r.get("ok")]
    if done and all(r.get("code") == "CANCELLED" for r in done):
        return t["cancelled"]
    lines, asked = [], []
    for r in results:
        if not r.get("ok"):
            if r.get("reason"):
                lines.append(r["reason"])
            continue
        if r.get("code") == "REQUESTED":
            asked.append(r.get("name") or "")
            continue
        if r.get("code") not in ("ACTIVE", "INTEREST"):
            continue
        sku = SKU_BY_ID[r["sku_id"]]
        more = t["more"].format(need=r["need"], next=r["next_price"]) if r.get("next_min") else ""
        lines.append(t["line"].format(item=sku["names"][lang], price=r["price"], more=more))
    parts = []
    pooled_ok = any(r.get("ok") and r.get("code") in ("ACTIVE", "INTEREST") for r in results)
    if lines:
        parts.append(t["done"].format(line=" ".join(lines)) if pooled_ok else " ".join(lines))
    if asked:
        parts.append(t["requested"].format(item=", ".join(asked)))
    return " ".join(parts) or t["none"]


def reply_for_status(summary, requests, lang):
    lang = lang if lang in T else "en"
    n_commit = len([l for l in summary.get("lines", []) if l["status"] in ("ACTIVE", "INTEREST", "QUARANTINED")])
    detail = " " + ", ".join(f"{r['qty']} × {r['name'].get(lang) or r['name']['en']}" for r in requests[:5]) if requests else ""
    return T[lang]["status"].format(n_commit=n_commit, n_req=len(requests), list=detail)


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
    "never invent numbers. Answer ONLY from what the tools return: if the sources do not clearly answer the question, say you are not sure and suggest asking the SHG leader; never guess. Cite knowledge-base sources by putting the exact 'source' value from search_kb in square brackets, for example [trust_and_safety#0]. Prices and allocations are public to everyone; each person "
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
