"""Docs agent: regenerates the demo script, slide deck, presenter beats and form answers from the live code.

    python -m app.docsagent            # writes docs/SCRIPT.md, SLIDES.md, SUBMISSION.md, presenter.json
    python -m app.docsagent --pptx     # also writes docs/Gaon_Mandi.pptx (needs python-pptx)

Numbers (prices, savings, forecasts, deposit and commission rates, test counts) are read from the running code, so
the story never drifts from what the product actually does. Narration is written for a first-person presenter.
"""
import json
import subprocess
import sys

from . import config, forecast
from .catalog import SKU_BY_ID, SKUS, SUPPLIERS, VILLAGES
from .fulfil import COMMISSION_PCT, MAX_OTP_TRIES
from .payments import DEPOSIT_PCT

BASKET = {"oil": 4, "dal": 2, "rice": 2, "detergent": 1}  # a typical monthly basket for Savitramma's household


def facts():
    best = {s: SKU_BY_ID[s]["tiers"][-1][1] for s in BASKET}
    retail = sum(SKU_BY_ID[s]["retail"] * q for s, q in BASKET.items())
    pooled = sum(best[s] * q for s, q in BASKET.items())
    fc = {f["sku"]: f for f in forecast.build(True)}
    try:
        out = subprocess.run([sys.executable, "-m", "pytest", "-q"], capture_output=True, text=True, cwd=config.ROOT, timeout=120).stdout
        tests = out.strip().splitlines()[-1]
    except Exception:
        tests = "tests not run"
    return {
        "dep_pct": DEPOSIT_PCT, "comm_pct": COMMISSION_PCT, "otp_tries": MAX_OTP_TRIES,
        "retail": retail, "pooled": pooled, "save_best": retail - pooled, "save_pct": round(100 * (retail - pooled) / retail),
        "tests": tests, "oil_t1": SKU_BY_ID["oil"]["tiers"][0], "oil_retail": SKU_BY_ID["oil"]["retail"],
        "district_oil": fc["oil"]["district_next_month"], "oil_guar": fc["oil"]["guaranteed_price"],
        "villages": len(VILLAGES), "skus": len(SKUS), "suppliers": len(SUPPLIERS),
    }


def beats(f):
    return [
        {"time": "0:00", "title": "Meet Savitramma", "tab": "speak",
         "do": "Open on the Speak page as the consumer. Do not click anything yet.",
         "say": "Savitramma lives in Hosahalli. Every month she travels to town for oil, dal and rice, because the village shop is dearer. "
                "She loses a morning of work and still pays more than the town does. Nobody has ever written down what Hosahalli buys, so nobody can sell to it fairly. We built Gaon Mandi for her."},
        {"time": "0:35", "title": "She speaks, in Kannada", "tab": "speak",
         "do": "Tap the mic and say: 'Eradu litre enne, ondu kg togari bele mattu eradu akki beku.'",
         "say": "She does not type and she does not install anything. She speaks in Kannada, the way she would to a neighbour. "
                "Gnani's speech model hears her, and the app answers in the language she spoke."},
        {"time": "1:05", "title": "The agent understands, and shows its work", "tab": "speak",
         "do": "Show the basket card, then open Activity at the top right to show Intake: heard, parsed, with timings.",
         "say": "Our Intake agent turns the sentence into a basket and decides whether she is ordering, asking a question, or checking on an order. "
                "Open the activity panel and every step is visible. Nothing is hidden, including from her."},
        {"time": "1:35", "title": "A small deposit keeps demand honest", "tab": "speak",
         "do": "Tap Confirm. In the sheet, point at the deposit, then tap 'Pay and commit'.",
         "say": f"To commit she puts down a deposit of {f['dep_pct']} percent. It stays in her own wallet, it is never pooled, and it is refunded if the price tier is not reached. "
                "Only committed orders count toward the price, so wishful or fake orders cannot inflate demand."},
        {"time": "2:10", "title": "The village wakes up", "tab": "market",
         "do": "Open the Village board and click 'Simulate neighbours ordering'. Keep the camera on the oil row as the price flashes.",
         "say": f"Now her neighbours commit. Watch oil. When the pool crosses {f['oil_t1'][0]} packs, the price falls from ₹{f['oil_retail']} to ₹{f['oil_t1'][1]} for everyone, including the woman who ordered first. One price. No bargaining."},
        {"time": "2:45", "title": "Someone tries to cheat", "tab": "guardian",
         "do": "Open Guardian as the SHG leader and click 'Run a fake-demand attack'. Let all eight accounts appear.",
         "say": "Eight accounts on one phone try to push oil into a cheaper tier, and each had to pay a deposit to try. "
                "The Guardian scores every order and holds those units out of the price. Honest buyers are untouched, and the SHG leader, a person the village trusts, makes the call."},
        {"time": "3:20", "title": "Something that is not a staple", "tab": "speak",
         "do": "As the consumer, type or say: 'I want a rice cooker.' Confirm. Then switch View as to City shop and open Requests.",
         "say": "A village does not only need oil. She asks for a rice cooker, and no list anywhere has it, because we have no hard-coded catalogue. "
                "The request goes to a city shopkeeper, who types a price and a delivery charge. Pressing Check online shows what web search finds for the same item, with the sources. "
                "That is a guide only, clearly labelled, and nobody is ever charged on it. The shopkeeper's quote is the price."},
        {"time": "4:00", "title": "She decides, and the price can change", "tab": "speak",
         "do": "As the consumer, Accept the quote. Then as the City shop press 'Change price', and back as the consumer show 'Price changed'. Finish by pressing 'Not available' to show the refund.",
         "say": f"Accepting holds a {f['dep_pct']} percent deposit. If the shop changes the price after she said yes, she must say yes again, and her deposit adjusts to the new price. "
                "If the item cannot be supplied, the deposit goes straight back. Every edge is handled, not hidden."},
        {"time": "4:40", "title": "One shipment, one pickup code", "tab": "buylist",
         "do": "As the City shop open Buy list: Mark ordered, then 'Pack all into one shipment'. As the Village shop press 'Receive shipment'. Show the code on the consumer screen, then enter it as the village shop.",
         "say": f"The city shop buys everything ordered and sends one shipment, not one trip per family. The village shopkeeper receives it, and each household gets a four-digit code on its phone. "
                f"Handing over needs that code, and {f['otp_tries']} wrong guesses issue a new one. She pays on pickup, the shop is paid, and the village shopkeeper earns {f['comm_pct']} percent, so he is a partner, not a casualty."},
        {"time": "5:25", "title": "Deadline, lock and refunds", "tab": "handover",
         "do": "Open Pickup and handover, click 'Demo: close in 20 s' and let the cycle lock by itself. Point at refunds.",
         "say": "At the deadline the staples cycle locks by itself. Items that did not reach a price tier are refunded in full; the rest charge each household only its own bill, deposit first."},
        {"time": "5:50", "title": "Everyone can check everything", "tab": "ledger",
         "do": "Open Ledger, click 'Verify the chain', then switch to Payments and verify that chain too.",
         "say": "Every order and every rupee is on a hash-chained ledger anyone can verify. Balances are replayed from the chain, so changing history breaks it. Payments here are simulated; in production the money moves through UPI."},
        {"time": "6:15", "title": "The company's view, and why it matters", "tab": "forecast",
         "do": "Open the company demand desk in a new tab at /company, then return to the Demand brief and write the supplier brief for Oil.",
         "say": f"A brand does not need our app. It opens one page and sees what is committed, paid for, and what villagers ask for that nobody stocks. Next month across {f['villages']} villages the forecast is {f['district_oil']} packs of oil, "
                f"enough for a supplier to guarantee ₹{f['oil_guar']} a pack. India does not lack demand in its villages. It lacks a way to see it and a fair way to pool it."},
    ]


def slides(f):
    return [
        ("Gaon Mandi: every village, one buyer", ["Voice-first group buying for rural India", "Team: <names> · Theme: Rural FMCG & Logistics · Problem 5.2", "Image: Savitramma, a composite persona, counting coins at the village shop"]),
        ("Villages buy alone, and pay for it", ["Households, farmers and tiny businesses buy one pack at a time at retail price", "A trip to town costs a morning and a bus fare; online deals never reach the pin code", "Brands and distributors cannot see rural demand because nobody has ever recorded it", "[Add 1-2 real quotes from your field calls here]"]),
        ("What we heard in the field", ["Fill from your interviews: what households buy, past pooling attempts, who they trust to hold goods, shopkeeper reaction", "Key insight to state: trust is in the SHG leader and the shopkeeper, not in an app", "If calls are not done, say so plainly and show the open questions instead"]),
        ("Who is in the picture", ["Villager: speaks, sees her orders and her pickup code", f"Village shop: receives the shipment, hands over with the code, earns {f['comm_pct']}%", "City shop: quotes any item, orders, packs one shipment", "Company: reads committed demand on its own page, no login", "SHG leader: verifies accounts and decides on flagged demand"]),
        ("The product in one picture", ["Staples pool: one price per item that falls as the village commits", "Anything else: a city shop quotes it, the villager accepts, one shipment brings it", "Each household pays only its own money; nothing is pooled", "Reply language follows the language she speaks"]),
        ("Commitment, not clicks", [f"A {f['dep_pct']}% refundable deposit turns a wish into a commitment", "Only committed units count toward price tiers and forecasts", "Refunded in full if the first tier is not reached or the item cannot be supplied", "Simulated here on a hash-chained ledger; production settles through UPI"]),
        ("Agents, each with one job", ["Intake: Gnani Prisma speech-to-text + Evon, routes order, question or status, extracts any item", "Market: tool-calling + RAG over rules and prices, answers with sources", "Guardian: scores fake demand and holds it out of the price", "Forecast: committed history to supplier demand briefs", "Docs agent: keeps script, slides and form answers in step with the code"]),
        ("No catalogue: any item, priced by a person", ["Villagers can ask for anything; the request is captured in their own words", "The city shop's quote is the only price anyone is charged on", "'Check online' shows web search results with sources, labelled indicative and never charged", "Wide price spreads are flagged low confidence instead of hidden"]),
        ("Fair by design, resistant to manipulation", ["Uniform clearing price: no bargaining games", "Fair-share caps and deposits make fake demand costly", "Guardian: shared device, unverified, new account, concentration, tier-pushing orders", "Held units never move the price; public hash-chained ledgers"]),
        ("Edge cases we handle", ["Price changes after she accepted: she must say yes again, deposit adjusts", "Item not available: deposit refunded", f"Pickup code: {f['otp_tries']} wrong guesses issue a new one; only the villager sees it", "Not enough money at pickup: parcel stays, deposit is kept safe", "Double taps, impersonation, replayed alerts and absurd quantities are rejected"]),
        ("Live demo", ["Voice order, deposit, village wakes up, price drops", "Fake ring held out of the price", "Rice cooker: quote, accept, price change, refund", "One shipment, pickup code, commission; company demand desk"]),
        ("Demand that was never recorded", [f"{f['villages']} villages, {f['skus']} staples: transparent forecast (weighted level + trend + festival uplift) with a confidence band", f"Oil next month across the district: {f['district_oil']} packs, a supplier can guarantee ₹{f['oil_guar']}", "Committed demand is separate from interest, so companies can trust it", "The long tail: what villagers ask for that nobody stocks"]),
        ("Business model", ["Suppliers and brands pay a success fee on guaranteed, locked volume", "Distributors subscribe to demand forecasts and briefs", f"Village shopkeepers earn a {f['comm_pct']}% handover commission", "City shops earn the margin on what they quote and supply", "Villagers pay nothing extra; their saving is the product"]),
        ("Built for low literacy, low connectivity, low-cost phones", ["Voice in Kannada, Hindi and English (Gnani Prisma + Timbre)", "No app install; text fallback; short audio clips under 30 seconds", "One small service on a free tier; works on a basic browser"]),
        ("What is real and what is simulated", ["Real: voice pipeline, intent routing, quotes, deposits and refunds, pickup codes, forecast maths, ledgers, web-search price reference", "Simulated: payments (UPI in production), village data and history, supplier tier tables, city and village shop roles", "Not claimed: live Amazon, Flipkart or Instamart prices; we do not scrape", f"Quality: {f['tests']}"]),
        ("Path to a venture", ["Pilot: one SHG-anchored village, 4 weekly cycles, real baskets", "Scale village by village through SHG federations and panchayats", "Next: UPI mandate at lock, supplier price APIs, a fine-tuned Kannada/Hindi basket model", "Moat: recorded rural demand + trusted local operators"]),
        ("The ask", ["Pilot villages and an SHG federation partner", "A city shop partner and supplier introductions", "Gaon Mandi: voice for the village, a fair price for every family"]),
    ]


def submission(f):
    return {
        "Project Title": "Gaon Mandi: voice-first group buying that gives villages a price and a voice",
        "Brief Explanation of the Idea": (
            "Households, farmers and small village businesses buy one pack at a time at retail prices, and distributors cannot see rural demand because it has never been recorded. "
            "Gaon Mandi lets a village pool its purchases by speaking in Kannada, Hindi or English. For staples, the price falls for everyone at once as the village commits, with one clearing price per item. "
            "For anything else, a city shopkeeper quotes the item and one shipment brings it home. "
            f"A refundable {f['dep_pct']}% deposit turns wishes into commitments, so fake or unsure orders cannot inflate demand, and each household pays only its own money. "
            "The village shopkeeper hands over with a pickup code and earns a commission, the SHG leader verifies accounts, and a company reads committed demand on its own page."),
        "Innovation": (
            "An intent router and open-ended extraction in the village's own language: no hard-coded catalogue, any item can be asked for. Agents for Intake (Gnani Prisma + Evon), Market (tool-calling with RAG and source citations), "
            "Guardian (holds fake demand out of the price) and Forecast (committed history to supplier briefs). Fairness is in the market design: uniform price, fair-share caps, refundable deposits, SHG-verified quarantine, "
            "re-consent when a price changes, and two public hash-chained ledgers anyone can verify. Online prices are shown only as a labelled, sourced reference and never charged."),
        "Tech stack / tools / datasets": (
            "FastAPI (Python), React + Vite, one Docker service on Render. Gnani Prisma v3.0 (STT, language detection), Timbre v3.0 (TTS), Evon v3.5 (extraction, tool calling, web search). "
            "Dependency-free BM25 RAG over a Kannada/Hindi/English knowledge base. Transparent forecast model. Simulated payments on a SHA-256 hash-chained ledger with balances replayed from the chain. "
            "Data: synthetic demo village and supplier tier tables, labelled as such. No scraping and no affiliate feeds: online prices come only from web search results with sources."),
        "Scale and sustain": (
            f"Revenue: success fee from suppliers and brands on guaranteed locked volume; demand-forecast subscriptions for distributors; {f['comm_pct']}% commission to the village shopkeeper; margin for the city shop. Villagers pay nothing extra. "
            "Scale: SHG federations and panchayats onboard village by village; each locked cycle adds recorded rural demand. "
            "Next steps: UPI mandate at lock time, supplier price APIs, a Kannada/Hindi basket model fine-tuned on field phrases, and a pilot in one SHG-anchored village."),
        "Talked to users?": "[WRITE THIS FROM YOUR REAL CALLS. Cover the six field questions: what they buy and where; past pooling and what happened; who they would trust to hold goods; shopkeeper reaction; what reaches them online; how far they travel. If no calls happened, write NA. Do not invent interviews.]",
        "Tests": f["tests"],
    }


def render_script(f, bs):
    lines = ["# Gaon Mandi: demo video script (~6:45)\n",
             "_Generated by the Docs agent from the live product. Re-run `python -m app.docsagent` after changes._\n",
             "**Tone:** warm, unhurried, human. You are introducing a person, not a feature list. Speak slowly; pause after each price change.\n",
             "**Before recording:** open the app, click **Reset demo**, click **Presenter** (this panel shows the beat below on screen), and keep the browser at 1440×900. Use the **View as** switcher to change role.\n"]
    for b in bs:
        lines += [f"\n## {b['time']} · {b['title']}", f"**Screen / action:** {b['do']}", f"\n**Say:** {b['say']}"]
    lines += ["\n---\n**Closing line (to camera):** \"Savitramma's village was invisible to the market. Now it can speak, in Kannada, and be heard.\""]
    return "\n".join(lines) + "\n"


def render_slides(sl):
    out = ["# Gaon Mandi: slide-by-slide content\n"]
    for i, (title, bullets) in enumerate(sl, 1):
        out += [f"\n## Slide {i}: {title}"] + [f"- {b}" for b in bullets]
    return "\n".join(out) + "\n"


def render_submission(sub):
    out = ["# Submission form answers (copy into HackCulture)\n"]
    for k, v in sub.items():
        out += [f"\n## {k}\n{v}"]
    out += ["\n## Remaining items you provide\n- Theme: Rural FMCG and logistics\n- GitHub repo link, deployed Render URL, public YouTube demo link, PPT/PDF from SLIDES.md"]
    return "\n".join(out) + "\n"


def write_pptx(sl, path):
    from pptx import Presentation
    from pptx.dml.color import RGBColor
    from pptx.util import Inches, Pt
    prs = Presentation()
    prs.slide_width, prs.slide_height = Inches(13.333), Inches(7.5)
    for i, (title, bullets) in enumerate(sl):
        s = prs.slides.add_slide(prs.slide_layouts[6])
        bg = s.background.fill
        bg.solid(); bg.fore_color.rgb = RGBColor(0x1B, 0x10, 0x3A) if i == 0 else RGBColor(0x0B, 0x0A, 0x10)
        ink, muted = RGBColor(0xF2, 0xF0, 0xFA), RGBColor(0xA9, 0xA4, 0xC0)
        t = s.shapes.add_textbox(Inches(0.7), Inches(0.5), Inches(12), Inches(1.2)).text_frame
        t.text = title; t.paragraphs[0].font.size = Pt(38); t.paragraphs[0].font.bold = True; t.paragraphs[0].font.color.rgb = RGBColor(0xA7, 0x8B, 0xFA)
        b = s.shapes.add_textbox(Inches(0.9), Inches(1.9), Inches(11.5), Inches(5)).text_frame
        b.word_wrap = True
        for j, line in enumerate(bullets):
            p = b.paragraphs[0] if j == 0 else b.add_paragraph()
            p.text = ("" if i == 0 else "• ") + line; p.font.size = Pt(24); p.font.color.rgb = ink if i else muted; p.space_after = Pt(14)
    prs.save(path)


def main():
    f = facts()
    bs, sl, sub = beats(f), slides(f), submission(f)
    d = config.DOCS_DIR
    d.mkdir(parents=True, exist_ok=True)
    (d / "SCRIPT.md").write_text(render_script(f, bs), encoding="utf-8")
    (d / "SLIDES.md").write_text(render_slides(sl), encoding="utf-8")
    (d / "SUBMISSION.md").write_text(render_submission(sub), encoding="utf-8")
    (d / "presenter.json").write_text(json.dumps({"beats": bs}, ensure_ascii=False, indent=2), encoding="utf-8")
    msg = f"Wrote SCRIPT.md, SLIDES.md ({len(sl)} slides), SUBMISSION.md, presenter.json ({len(bs)} beats) to {d}"
    if "--pptx" in sys.argv:
        write_pptx(sl, d / "Gaon_Mandi.pptx"); msg += " + Gaon_Mandi.pptx"
    print(msg)


if __name__ == "__main__":
    main()
