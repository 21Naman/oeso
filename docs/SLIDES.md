# Gaon Mandi: slide-by-slide content


## Slide 1: Gaon Mandi: every village, one buyer
- Voice-first group buying for rural India
- Team: <names> · Theme: Rural FMCG & Logistics · Problem 5.2
- Image: Savitramma, a composite persona, counting coins at the village shop

## Slide 2: Villages buy alone, and pay for it
- Households, farmers and tiny businesses buy one pack at a time at retail price
- A trip to town costs a morning and a bus fare; online deals never reach the pin code
- Brands and distributors cannot see rural demand because nobody has ever recorded it
- [Add 1-2 real quotes from your field calls here]

## Slide 3: What we heard in the field
- Fill from your interviews: what households buy, past pooling attempts, who they trust to hold goods, shopkeeper reaction
- Key insight to state: trust is in the SHG leader and the shopkeeper, not in an app
- If calls are not done, say so plainly and show the open questions instead

## Slide 4: Who is in the picture
- Villager: speaks, sees her orders and her pickup code
- Village shop: receives the shipment, hands over with the code, earns 3%
- City shop: quotes any item, orders, packs one shipment
- Company: reads committed demand on its own page, no login
- SHG leader: verifies accounts and decides on flagged demand

## Slide 5: The product in one picture
- Staples pool: one price per item that falls as the village commits
- Anything else: a city shop quotes it, the villager accepts, one shipment brings it
- Each household pays only its own money; nothing is pooled
- Reply language follows the language she speaks

## Slide 6: Commitment, not clicks
- A 5% refundable deposit turns a wish into a commitment
- Only committed units count toward price tiers and forecasts
- Refunded in full if the first tier is not reached or the item cannot be supplied
- Simulated here on a hash-chained ledger; production settles through UPI

## Slide 7: Agents, each with one job
- Intake: Gnani Prisma speech-to-text + Evon, routes order, question or status, extracts any item
- Market: tool-calling + RAG over rules and prices, answers with sources
- Guardian: scores fake demand and holds it out of the price
- Forecast: committed history to supplier demand briefs
- Docs agent: keeps script, slides and form answers in step with the code

## Slide 8: No catalogue: any item, priced by a person
- Villagers can ask for anything; the request is captured in their own words
- The city shop's quote is the only price anyone is charged on
- 'Check online' shows web search results with sources, labelled indicative and never charged
- Wide price spreads are flagged low confidence instead of hidden

## Slide 9: Fair by design, resistant to manipulation
- Uniform clearing price: no bargaining games
- Fair-share caps and deposits make fake demand costly
- Guardian: shared device, unverified, new account, concentration, tier-pushing orders
- Held units never move the price; public hash-chained ledgers

## Slide 10: Edge cases we handle
- Price changes after she accepted: she must say yes again, deposit adjusts
- Item not available: deposit refunded
- Pickup code: 5 wrong guesses issue a new one; only the villager sees it
- Not enough money at pickup: parcel stays, deposit is kept safe
- Double taps, impersonation, replayed alerts and absurd quantities are rejected

## Slide 11: Live demo
- Voice order, deposit, village wakes up, price drops
- Fake ring held out of the price
- Rice cooker: quote, accept, price change, refund
- One shipment, pickup code, commission; company demand desk

## Slide 12: Demand that was never recorded
- 6 villages, 6 staples: transparent forecast (weighted level + trend + festival uplift) with a confidence band
- Oil next month across the district: 2424 packs, a supplier can guarantee ₹121
- Committed demand is separate from interest, so companies can trust it
- The long tail: what villagers ask for that nobody stocks

## Slide 13: Business model
- Suppliers and brands pay a success fee on guaranteed, locked volume
- Distributors subscribe to demand forecasts and briefs
- Village shopkeepers earn a 3% handover commission
- City shops earn the margin on what they quote and supply
- Villagers pay nothing extra; their saving is the product

## Slide 14: Built for low literacy, low connectivity, low-cost phones
- Voice in Kannada, Hindi and English (Gnani Prisma + Timbre)
- No app install; text fallback; short audio clips under 30 seconds
- One small service on a free tier; works on a basic browser

## Slide 15: What is real and what is simulated
- Real: voice pipeline, intent routing, quotes, deposits and refunds, pickup codes, forecast maths, ledgers, web-search price reference
- Simulated: payments (UPI in production), village data and history, supplier tier tables, city and village shop roles
- Not claimed: live Amazon, Flipkart or Instamart prices; we do not scrape
- Quality: 65 passed, 1 warning in 2.78s

## Slide 16: Path to a venture
- Pilot: one SHG-anchored village, 4 weekly cycles, real baskets
- Scale village by village through SHG federations and panchayats
- Next: UPI mandate at lock, supplier price APIs, a fine-tuned Kannada/Hindi basket model
- Moat: recorded rural demand + trusted local operators

## Slide 17: The ask
- Pilot villages and an SHG federation partner
- A city shop partner and supplier introductions
- Gaon Mandi: voice for the village, a fair price for every family
