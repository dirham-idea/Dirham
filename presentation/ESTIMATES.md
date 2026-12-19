# Pitch-deck estimates: inputs, assumptions, sources

Estimates, not verified figures. Research done December 2026. 1 USD ≈ 135 DZD (official rate).
Edit the numbers in `Sources/Presentation/Data.swift` and the plan cards in `BusinessSlide` (`Slides.swift`).

## Pricing (seat-based, in dinars) — proposal

| Plan | For | Price | Per year |
|---|---|---|---|
| Free | start | 0, 1 user, a few checks a month | 0 |
| Pro | law firms and companies | 3,000 DZD / seat / month (≈ $22) | 36,000 DZD |
| Enterprise | banks and large companies | 6,000 DZD / seat / month (≈ $44), 20-seat minimum, on-premise included | 72,000 DZD |

A bank with 30 seats pays 2.16M DZD a year (≈ $16K). Our own judgement, anchored on legal-AI tools priced $30–100 per user per month abroad ([Spellbook pricing guide](https://spellbook.com/learn/automated-contract-review-software-pricing), a vendor source) and lowered for the local market. Test it with real Algerian buyers.
Note: the PRD (FR-PLAN-01) still says Enterprise is "priced on quote". Update it if you keep seat pricing.

## Market (Algeria, per year, seat prices)

| Line | Math | Result |
|---|---|---|
| **Total** | 30 banks × 30 seats × 72K + 41K companies (10+ staff) × 3 seats × 36K + 55K lawyers × 36K | **≈ 6.5B DZD (≈ $48M)** |
| **Serviceable** | all banks + 10% of lawyers (5.5K seats) + 15% of those companies (6.1K) | **≈ 0.9B DZD (≈ $7M)** |
| **Year-3 target** | seats below | **≈ 140M DZD (≈ $1.0M)** |

The total is an upper bound. The whole Middle East and Africa contract-software market is about $131M in 2025 ([Grand View Research](https://www.grandviewresearch.com/horizon/outlook/contract-lifecycle-management-software-market/mea)), so expect questions about it.

## Revenue plan (DZD millions)

| | Year 1 | Year 2 | Year 3 |
|---|---|---|---|
| Banks (30 seats each, 72K) | 4.3 (2 banks) | 8.6 (4) | 17.3 (8) |
| Law firms (36K per seat) | 4.3 (120 seats) | 14.4 (400) | 36.0 (1,000) |
| Companies (3 seats, 36K per seat) | 16.2 (150) | 37.8 (350) | 86.4 (800) |
| **Total** | **24.8** | **60.8** | **139.7** |

Customer counts are targets, not a pipeline. Replace them with real conversations.

## Inputs and sources

| Input | Value | Source, and how solid |
|---|---|---|
| SMEs | 1,359,803 at end of 2022, 56% legal entities | [Statista summary of an academic article](https://statista.com/statistics/1285670/number-of-smes-in-algeria-by-size); "more than 1.3 million" also from the [Ministry of Industry](https://news.radioalgerie.dz/fr/node/21929). Medium. |
| Very small enterprises | ~97% under 10 staff, so 3% (≈ 41K) have 10+ | [Maghreb Emergent](https://maghrebemergent.news/fr/algerie-industrie-600-000-pme-seulement-creees-en-dix-97-du-tissu-industriel-constitue-de-tpe/). Medium. |
| Lawyers | ~55,000 | One unofficial blog ([Legal Alphabet](https://legalalphabet.com/blog/top-law-firms-algeria-2026)). **Weak. Confirm with the UNOA.** |
| Banks | 30 (21 commercial banks + other institutions) | [Oxford Business Group](https://oxfordbusinessgroup.com/reports/algeria/2015-report/economy/a-greater-role-regulatory-reforms-across-the-sector-seek-to-drive-development-across-the-wider-economy): 20 banks in 2015. 21 is from an AI-written page. Check the Bank of Algeria list. |
| Seats per bank, per company | 30 and 3 | **Our assumption.** |
| Exchange rate | ≈ 135 DZD / USD | [Observ'Algérie](https://observalgerie.com/2026/12/06/economie/le-dinar-algerien-enregistre-un-record-a-la-baisse-face-au-dollar-americain/): ~139 on 6 Dec 2026. Parallel market much higher. |
| Qatar / Syria banking | 16 banks (4 Islamic) / ~26 banks (3–4 Islamic) | [PwC](https://www.pwc.com/m1/en/publications/2026/docs/qatar-banking-sector-report.pdf), [OBG](https://oxfordbusinessgroup.com/reports/syria/2026-report/banking/gradual-growth-pace-of-expansion-will-depend-on-syrias-economic-recovery-investment-reforms-and-international-banking-connectivity-analysis/). Not used in the maths. |

## The ask (no longer in the deck)

The ask slide was replaced by "Why us". Kept here in case it comes back: $750K (≈ 100M DZD) for 18 months, split 35% law packs and lawyer review, 25% engineering, 25% deployments and sales, 15% GPU and infrastructure. Our estimate, no source for typical Algerian seed rounds. The repo caps a Brev GPU instance at $3.30 an hour, about $29K a year per instance running around the clock.

## Not found

An official count of Algerian lawyers, the annual value of Algerian public tenders in DZD, a median seed round for the region, and public prices for Luminance, Ironclad and Juro.
