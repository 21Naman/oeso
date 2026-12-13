# Submission form answers (copy into HackCulture)


## Project Title
Gaon Mandi: voice-first group buying and logistics that give villages a price and a voice

## Brief Explanation of the Idea
Households, farmers and small village businesses buy one pack at a time at retail prices, and distributors cannot see rural demand because it has never been recorded. Gaon Mandi lets a village pool its weekly purchases by speaking in Kannada, Hindi or English. A supplier publishes tier prices; as the village commits, the price falls for everyone at once, with one clearing price per item. A refundable 5% deposit turns wishes into commitments, so fake or unsure orders cannot inflate demand. Each household pays only its own money. The local shopkeeper is the pickup partner, the SHG leader verifies accounts, and a city hub with carry-back trips brings online and wholesale parcels home cheaply.

## Innovation
Five cooperating agents: Intake (Gnani Prisma speech-to-text + Evon extraction, reply language follows the speaker), Market (tool-calling agent with RAG and live price maths), Guardian (scores and holds fake demand without moving honest buyers' price), Forecast (committed history to supplier demand briefs) and Logistics (chooses a carrier and splits cost). Fairness is in the market design: uniform price, fair-share caps, refundable deposits, SHG-verified quarantine, and two public hash-chained ledgers (events and payments) anyone can verify. City hub and carry-back turns a neighbour's existing trip into last-mile delivery, splitting fuel by weight.

## Tech stack / tools / datasets
FastAPI (Python), React + Vite, one Docker service on Render. Gnani Prisma v3.0 (STT, auto language detection), Timbre v3.0 (TTS), Evon v3.5 (JSON extraction, tool calling). Dependency-free BM25 RAG over a Kannada/Hindi/English knowledge base. Transparent forecast model. Simulated payments on a SHA-256 hash-chained ledger with balances replayed from the chain. Data: synthetic demo village, carriers and hub; illustrative reference prices and a demo online catalogue (clearly labelled). No scraping: official price APIs plug in when affiliate access exists.

## Scale and sustain
Revenue: success fee from suppliers/brands on guaranteed locked volume; demand-forecast subscriptions for distributors; hub handling fee; 3% shopkeeper commission. Villagers pay nothing extra. Scale: SHG federations and panchayats onboard village by village; each locked cycle adds recorded rural demand. Next steps: UPI mandate at lock time, live Agmarknet feeds, a Kannada/Hindi basket model fine-tuned on field phrases, a hub partner in Bengaluru, and a pilot in one SHG-anchored village.

## Talked to users?
[WRITE THIS FROM YOUR REAL CALLS. Cover the six field questions: what they buy and where; past pooling and what happened; who they would trust to hold goods; shopkeeper reaction; what reaches them online; how far they travel. If no calls happened, write NA. Do not invent interviews.]

## Tests
20 passed, 1 warning in 1.47s

## Remaining items you provide
- Theme: Rural FMCG and logistics
- GitHub repo link, deployed Render URL, public YouTube demo link, PPT/PDF from SLIDES.md
