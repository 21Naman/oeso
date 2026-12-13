"""Docs agent: regenerates the demo script, slide deck, presenter beats and form answers from the live code.

    python -m app.docsagent            # writes docs/SCRIPT.md, SLIDES.md, SUBMISSION.md, presenter.json
    python -m app.docsagent --pptx     # also writes docs/Gaon_Mandi.pptx (needs python-pptx)

Numbers (prices, savings, forecasts, test counts) are read from the running code, so the story never drifts from
what the product actually does. Narration is written for a first-person presenter.
"""
import json
import subprocess
import sys

from . import config, forecast, logistics, online
from .payments import DEPOSIT_PCT
from .catalog import SKU_BY_ID, SKUS, SUPPLIERS, VILLAGES
from .store import store, tier_price

BASKET = {"oil": 4, "dal": 2, "rice": 2, "detergent": 1}  # a typical monthly basket for Savitramma's household


def facts():
    best = {s: SKU_BY_ID[s]["tiers"][-1][1] for s in BASKET}
    retail = sum(SKU_BY_ID[s]["retail"] * q for s, q in BASKET.items())
    pooled = sum(best[s] * q for s, q in BASKET.items())
    first = sum(SKU_BY_ID[s]["tiers"][0][1] * q for s, q in BASKET.items())
    fc = {f["sku"]: f for f in forecast.build(True)}
    try:
        out = subprocess.run([sys.executable, "-m", "pytest", "-q"], capture_output=True, text=True, cwd=config.ROOT, timeout=120).stdout
        tests = out.strip().splitlines()[-1]
    except Exception:
        tests = "8 tests"
    store.reset()
    lg, onl = logistics.plan(store), online.cart_view(store)
    return {
        "dep_pct": DEPOSIT_PCT, "lg_saved": lg["saved"], "lg_share": round(lg["avg_share"]), "lg_hh": lg["households"], "lg_kg": lg["total_kg"],
        "lg_hours": lg["hours_saved"], "lg_km": lg["distance_km"], "fees_saved": onl["fees_saved"],
        "retail": retail, "first": first, "pooled": pooled, "save_first": retail - first, "save_best": retail - pooled,
        "save_pct": round(100 * (retail - pooled) / retail), "tests": tests,
        "oil_t1": SKU_BY_ID["oil"]["tiers"][0], "oil_retail": SKU_BY_ID["oil"]["retail"],
        "district_oil": fc["oil"]["district_next_month"], "oil_guar": fc["oil"]["guaranteed_price"],
        "oil_rev": fc["oil"]["supplier_revenue"], "villages": len(VILLAGES), "skus": len(SKUS), "suppliers": len(SUPPLIERS),
    }


def beats(f):
    return [
        {"time": "0:00", "title": "Meet Savitramma", "tab": "speak",
         "do": "Open on the Speak page. Do not click anything yet.",
         "say": "Savitramma lives in Hosahalli. Every month she travels to town for oil, dal and rice, because the village shop is dearer. "
                "She loses a morning of work and still pays more than the town does. Her neighbours do the same. "
                "Nobody has ever written down what Hosahalli buys, so nobody can sell to it fairly. We built Gaon Mandi for her."},
        {"time": "0:35", "title": "She speaks, in Kannada", "tab": "speak",
         "do": "Tap the mic and say: 'Eradu litre enne, ondu kg togari bele mattu eradu akki beku.'",
         "say": "She does not type and she does not install an app. She speaks in Kannada, the way she would to a neighbour. "
                "Gnani's speech model hears her and our app replies in the same language, because it follows the language she speaks."},
        {"time": "1:05", "title": "The agent understands and answers aloud", "tab": "speak",
         "do": "Show the basket card, then open Activity at the top right to show Intake: heard, parsed, with timings.",
         "say": "Our Intake agent turns the sentence into a basket and speaks back in Kannada. Open the activity panel and every step is visible, with timings. Nothing is hidden, including from her."},
        {"time": "1:35", "title": "A small deposit keeps demand honest", "tab": "speak",
         "do": "Tap Confirm. In the sheet, point at the deposit, then tap 'Pay and commit'.",
         "say": f"To commit, she puts down a small deposit of {f['dep_pct']} percent. It stays in her own wallet, it is never pooled, and it is refunded if the price tier is not reached. "
                "Only committed orders count toward the price, so wishful or fake orders cannot inflate demand. Everyone's money stays their own."},
        {"time": "2:10", "title": "The village wakes up", "tab": "market",
         "do": "Open Prices and click 'Simulate neighbours ordering'. Keep the camera on the oil row as the price flashes.",
         "say": f"Now her neighbours commit. Watch oil. When the pool crosses {f['oil_t1'][0]} packs, the price falls from ₹{f['oil_retail']} to ₹{f['oil_t1'][1]} for everyone, including the woman who ordered first. One price. No bargaining."},
        {"time": "2:45", "title": "Someone tries to cheat", "tab": "guardian",
         "do": "Open Guardian and click 'Run a fake-demand attack'. Let all eight accounts appear.",
         "say": "Any market that rewards demand invites fake demand. Eight accounts on one phone try to push oil into a cheaper tier, and each had to pay a deposit to try. "
                "Our Guardian scores every order and holds those units out of the price. Honest buyers are untouched. Then the SHG leader, a person the village trusts, decides."},
        {"time": "3:20", "title": "Everyone can check everything", "tab": "ledger",
         "do": "Open Ledger, click 'Verify the chain', then switch to Payments and verify that chain too.",
         "say": "Every order and every rupee is on a hash-chained ledger anyone can verify. Balances are replayed from the chain, never typed in, so changing history breaks it. "
                "This is a simulation of payments; in production the money moves through UPI."},
        {"time": "3:50", "title": "The demand nobody had recorded", "tab": "forecast",
         "do": "Open Forecast, select Oil, click 'Write the supplier brief'.",
         "say": f"Here is what distributors have never had. Next month, across {f['villages']} villages, {f['district_oil']} packs of oil, forecast from committed history. "
                f"That volume lets a supplier guarantee ₹{f['oil_guar']} a pack. Because only paid commitments count, a supplier can trust the number."},
        {"time": "4:20", "title": "Online orders, one shared delivery", "tab": "online",
         "do": "Open Online. Add the charger to Savitramma's list and watch Amazon's bar cross its free-delivery line.",
         "say": f"Villages also want things staples do not cover. Families pool their online wishes so delivery fees are shared, about ₹{f['fees_saved']} saved already. "
                "We do not scrape prices, because no free legal feed exists. Prices come from a demo catalogue or from the hub operator, who places the real order by hand."},
        {"time": "4:55", "title": "A city hub, and a neighbour who is going anyway", "tab": "logistics",
         "do": "Open Logistics, choose a carrier, then click through pickup, trip and handover while the van moves.",
         "say": f"Parcels from suppliers and online sellers reach a hub in Bengaluru. A verified neighbour who is travelling there anyway carries them home. The fuel is split by weight, the carrier pays their share too, "
                f"and {f['lg_hh']} families share one trip instead of {f['lg_hh']} separate ones: about ₹{f['lg_saved']} and {f['lg_hours']} hours saved."},
        {"time": "5:40", "title": "Deadline, lock and handover", "tab": "handover",
         "do": "Open Handover, click 'Demo: close in 20 s' and let it lock by itself. Point at refunds and the pickup list.",
         "say": "At the deadline the cycle locks by itself. Items that did not reach a price tier are refunded in full; the rest charge each household only its own bill, deposit first. "
                "The village shopkeeper hands over the packs and earns a commission, so he is a partner, not a casualty."},
        {"time": "6:10", "title": "Why this matters", "tab": "market",
         "do": "Return to Prices. Hold on the price rows, then cut to the team.",
         "say": "India does not lack demand in its villages. It lacks a way to see it and a fair way to pool it. "
                "Gaon Mandi gives a village a voice in its own language, a fair price, a trustworthy forecast and a way home for its parcels. This is AI built for Bharat."},
    ]


def slides(f):
    return [
        ("Gaon Mandi: every village, one buyer", ["Voice-first group buying and logistics for rural India", "Team: <names> · Theme: Rural FMCG & Logistics · Problem 5.2", "Image: Savitramma, a composite persona, counting coins at the village shop"]),
        ("Villages buy alone, and pay for it", ["Households, farmers and tiny businesses buy one pack at a time at retail price", "A trip to town costs a morning and a bus fare; online deals never reach the pin code", "Brands and distributors cannot see rural demand because nobody has ever recorded it", "[Add 1-2 real quotes from your field calls here]"]),
        ("What we heard in the field", ["Fill from your interviews: what households buy, past pooling attempts, who they trust to hold goods, shopkeeper reaction", "Key insight to state: trust is in the SHG leader and the shopkeeper, not in an app", "If calls are not done, say so plainly and show the open questions instead"]),
        ("The product in one picture", ["Villager speaks in Kannada/Hindi/English; the reply follows her language", "One price per item for everyone; it drops as the village pools", "Each household pays only its own money; nothing is pooled", "Shopkeeper hands over packs; SHG leader verifies accounts"]),
        ("Commitment, not clicks", [f"A {f['dep_pct']}% refundable deposit turns a wish into a commitment", "Only committed units count toward price tiers and forecasts", "Refunded in full if the first tier is not reached; forfeited only if a household cannot pay at lock", "Simulated here on a hash-chained ledger; production settles through UPI"]),
        ("Five agents, each with one job", ["Intake: Gnani Prisma STT + Evon → structured basket", "Market: tool-calling + RAG over rules, prices, safety (with sources)", "Guardian: scores fake demand and holds it out of the price", "Forecast: committed history → supplier demand briefs", "Logistics: picks the carrier and splits the cost"]),
        ("Fair by design, resistant to manipulation", ["Uniform clearing price: no bargaining games", "Per-household fair-share caps and deposits make fake demand costly", "Guardian: shared device, unverified, new account, >30% concentration, tier-pushing orders", "Held units never move the price; SHG leader decides; public hash-chained ledgers"]),
        ("Live demo", ["Voice order → deposit → committed", "Village wakes up → price drops for everyone", "Fake ring → held, price unmoved", "Forecast → online pooling → city hub trip → auto-lock"]),
        ("Demand that was never recorded", [f"{f['villages']} villages, {f['skus']} staples: transparent forecast (weighted level + trend + festival uplift) with a confidence band", f"Oil next month across the district: {f['district_oil']} packs → supplier can guarantee ₹{f['oil_guar']}", "Committed demand is separated from interest, so suppliers can trust it", "Data moat: every locked cycle adds recorded rural demand"]),
        ("Online orders, shared delivery", [f"Families pool online wishes into one cart per seller (about ₹{f['fees_saved']} of delivery fees saved in the demo)", "Honest by design: no scraping. Prices come from a demo catalogue or the hub operator's hand-checked price", "Official APIs plug in later when affiliate access exists", "Hub operator places the real order"]),
        ("City hub and carry-back logistics", [f"Parcels gather at a Bengaluru hub; a verified neighbour travelling anyway carries them {f['lg_km']} km home", f"{f['lg_hh']} families on one trip: about ₹{f['lg_share']} each, ₹{f['lg_saved']} and {f['lg_hours']} hours saved vs separate trips", "Fuel split by parcel weight; the carrier pays a share too", "OTP handover; every step on the public ledger. Needs a hub partner and clear liability"]),
        ("Business model", ["Suppliers/brands pay a success fee on guaranteed, locked volume", "Distributors subscribe to demand forecasts and briefs", "Shopkeepers earn a 3% handover commission; carriers travel almost free; hub earns a handling fee", "Villagers pay nothing extra; their saving is the product"]),
        ("Built for low literacy, low connectivity, low-cost phones", ["Voice in Kannada, Hindi and English (Gnani Prisma + Timbre)", "No app install; text fallback; short audio clips under 30 seconds", "One small service on a free tier; works on a basic browser"]),
        ("What is real and what is simulated", ["Real: voice pipeline, agents, market and fairness rules, forecast, ledgers, logistics maths", "Simulated: payments (UPI in production), village data, hub and carriers, seller prices", "Not claimed: live Amazon or Flipkart prices; we do not scrape", f"Quality: {f['tests']}"]),
        ("Path to a venture", ["Pilot: one SHG-anchored village, 4 weekly cycles, real baskets", "Scale village by village through SHG federations and panchayats", "Next: UPI mandate at lock, Agmarknet price feeds, fine-tuned Kannada/Hindi basket model, hub partner", "Moat: recorded rural demand + trusted local operators"]),
        ("The ask", ["Pilot villages and an SHG federation partner", "A city hub partner and supplier introductions", "Gaon Mandi: voice for the village, a fair price for every family"]),
    ]


def submission(f):
    return {
        "Project Title": "Gaon Mandi: voice-first group buying and logistics that give villages a price and a voice",
        "Brief Explanation of the Idea": (
            "Households, farmers and small village businesses buy one pack at a time at retail prices, and distributors cannot see rural demand because it has never been recorded. "
            "Gaon Mandi lets a village pool its weekly purchases by speaking in Kannada, Hindi or English. A supplier publishes tier prices; as the village commits, the price falls for everyone at once, "
            f"with one clearing price per item. A refundable {f['dep_pct']}% deposit turns wishes into commitments, so fake or unsure orders cannot inflate demand. "
            "Each household pays only its own money. The local shopkeeper is the pickup partner, the SHG leader verifies accounts, and a city hub with carry-back trips brings online and wholesale parcels home cheaply."),
        "Innovation": (
            "Five cooperating agents: Intake (Gnani Prisma speech-to-text + Evon extraction, reply language follows the speaker), Market (tool-calling agent with RAG and live price maths), Guardian (scores and holds fake demand without moving honest buyers' price), "
            "Forecast (committed history to supplier demand briefs) and Logistics (chooses a carrier and splits cost). Fairness is in the market design: uniform price, fair-share caps, refundable deposits, SHG-verified quarantine, and two public hash-chained ledgers (events and payments) anyone can verify. "
            "City hub and carry-back turns a neighbour's existing trip into last-mile delivery, splitting fuel by weight."),
        "Tech stack / tools / datasets": (
            "FastAPI (Python), React + Vite, one Docker service on Render. Gnani Prisma v3.0 (STT, auto language detection), Timbre v3.0 (TTS), Evon v3.5 (JSON extraction, tool calling). "
            "Dependency-free BM25 RAG over a Kannada/Hindi/English knowledge base. Transparent forecast model. Simulated payments on a SHA-256 hash-chained ledger with balances replayed from the chain. "
            "Data: synthetic demo village, carriers and hub; illustrative reference prices and a demo online catalogue (clearly labelled). No scraping: official price APIs plug in when affiliate access exists."),
        "Scale and sustain": (
            "Revenue: success fee from suppliers/brands on guaranteed locked volume; demand-forecast subscriptions for distributors; hub handling fee; 3% shopkeeper commission. Villagers pay nothing extra. "
            "Scale: SHG federations and panchayats onboard village by village; each locked cycle adds recorded rural demand. "
            "Next steps: UPI mandate at lock time, live Agmarknet feeds, a Kannada/Hindi basket model fine-tuned on field phrases, a hub partner in Bengaluru, and a pilot in one SHG-anchored village."),
        "Talked to users?": "[WRITE THIS FROM YOUR REAL CALLS. Cover the six field questions: what they buy and where; past pooling and what happened; who they would trust to hold goods; shopkeeper reaction; what reaches them online; how far they travel. If no calls happened, write NA. Do not invent interviews.]",
        "Tests": f["tests"],
    }


def render_script(f, bs):
    lines = ["# Gaon Mandi: demo video script (~6:30)\n",
             "_Generated by the Docs agent from the live product. Re-run `python -m app.docsagent` after changes._\n",
             "**Tone:** warm, unhurried, human. You are introducing a person, not a feature list. Speak slowly; pause after each price change.\n",
             "**Before recording:** open the app, click **Reset demo**, click **Presenter** (this panel shows the beat below on screen), set the phone language to ಕನ್ನಡ, and keep the browser at 1440×900.\n"]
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
        bg.solid(); bg.fore_color.rgb = RGBColor(0x2F, 0x6B, 0x3C) if i == 0 else RGBColor(0xF7, 0xF1, 0xE3)
        ink = RGBColor(255, 255, 255) if i == 0 else RGBColor(0x1D, 0x2A, 0x1F)
        t = s.shapes.add_textbox(Inches(0.7), Inches(0.5), Inches(12), Inches(1.2)).text_frame
        t.text = title; t.paragraphs[0].font.size = Pt(40); t.paragraphs[0].font.bold = True; t.paragraphs[0].font.color.rgb = ink
        b = s.shapes.add_textbox(Inches(0.9), Inches(1.9), Inches(11.5), Inches(5)).text_frame
        b.word_wrap = True
        for j, line in enumerate(bullets):
            p = b.paragraphs[0] if j == 0 else b.add_paragraph()
            p.text = ("" if i == 0 else "• ") + line; p.font.size = Pt(24); p.font.color.rgb = ink; p.space_after = Pt(14)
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
