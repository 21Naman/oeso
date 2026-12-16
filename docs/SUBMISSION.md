# Submission form answers (copy into HackCulture)


## Project Title
Gaon Mandi: voice-first group buying that gives villages a price and a voice

## Brief Explanation of the Idea
Households, farmers and small village businesses buy one pack at a time at retail prices, and distributors cannot see rural demand because it has never been recorded. Gaon Mandi lets a village pool its purchases by speaking in Kannada, Hindi or English. For staples, the price falls for everyone at once as the village commits, with one clearing price per item. For anything else, a city shopkeeper quotes the item and one shipment brings it home. A refundable 5% deposit turns wishes into commitments, so fake or unsure orders cannot inflate demand, and each household pays only its own money. The village shopkeeper hands over with a pickup code and earns a commission, the SHG leader verifies accounts, and a company reads committed demand on its own page.

## Innovation
An intent router and open-ended extraction in the village's own language: no hard-coded catalogue, any item can be asked for. Agents for Intake (Gnani Prisma + Evon), Market (tool-calling with RAG and source citations), Guardian (holds fake demand out of the price) and Forecast (committed history to supplier briefs). Fairness is in the market design: uniform price, fair-share caps, refundable deposits, SHG-verified quarantine, re-consent when a price changes, and two public hash-chained ledgers anyone can verify. Online prices are shown only as a labelled, sourced reference and never charged.

## Tech stack / tools / datasets
FastAPI (Python), React + Vite, one Docker service on Render. Gnani Prisma v3.0 (STT, language detection), Timbre v3.0 (TTS), Evon v3.5 (extraction, tool calling, web search). Dependency-free BM25 RAG over a Kannada/Hindi/English knowledge base. Transparent forecast model. Simulated payments on a SHA-256 hash-chained ledger with balances replayed from the chain. Data: synthetic demo village and supplier tier tables, labelled as such. No scraping and no affiliate feeds: online prices come only from web search results with sources.

## Scale and sustain
Revenue: success fee from suppliers and brands on guaranteed locked volume; demand-forecast subscriptions for distributors; 3% commission to the village shopkeeper; margin for the city shop. Villagers pay nothing extra. Scale: SHG federations and panchayats onboard village by village; each locked cycle adds recorded rural demand. Next steps: UPI mandate at lock time, supplier price APIs, a Kannada/Hindi basket model fine-tuned on field phrases, and a pilot in one SHG-anchored village.

## Talked to users?
[WRITE THIS FROM YOUR REAL CALLS. Cover the six field questions: what they buy and where; past pooling and what happened; who they would trust to hold goods; shopkeeper reaction; what reaches them online; how far they travel. If no calls happened, write NA. Do not invent interviews.]

## Tests
86 passed, 1 warning in 6.80s

## Remaining items you provide
- Theme: Rural FMCG and logistics
- GitHub repo link, deployed Render URL, public YouTube demo link, PPT/PDF from SLIDES.md
