# Field data: the real numbers only we will have

Field data replaces the stale and `field_pending` values in `config/assumptions.yaml`. It is also the "real gap" evidence in the pitch. Most teams will skip this step, so it is our moat.

**What each trip must bring back** (these unblock specific parts of the build):

| Number | Unblocks | `assumptions.yaml` entry |
|---|---|---|
| Commission % and hamali per crate, by mandi | Field-calibrated headline; removes the "before hamali" label | `mandi_charges.commission_agent_pct_of_gross`, `handling.hamali_inr_per_crate` |
| Transport quotes **per trip** with vehicle capacity, one-way vs round trip | Solo transport scenario; replaces the 2015-16 bands | `transport.solo_trip_charge_inr`, `transport.per_crate_bands_inr` |
| Crates damaged or rejected on long vs short trips | Transit loss (compared against the backtest break-even) | `transit_loss.tomato_pct_of_gross_by_band` |
| Days from sale to cash in hand, by mandi and buyer | Payment date on every option card | `payment.delay_days_by_mandi` |
| How many days earlier/later picking is possible | Backtesting the picking-time advice | `picking.tomato_flex_days` |
| Trader's quoted price on the sale day | "Real gap": quote vs modal | (analysis, BACKTEST_PROTOCOL §8) |
| Onion storage cost per bag/quintal-month and loss per month | **Onion ₹ headline** (deadline 19 Nov, else forecast-only) | `storage.onion_*`, `transport.onion_per_quintal_inr` |
| KCC holding and the rate farmers report; bank view on e-NWR loans | Credit comparison (still cite the RBI circular) | `credit.kcc_interest_annual_pct` |

## Where to go (Nov weekends)

| Date | Place | Whom | Target |
|---|---|---|---|
| Sat 14 Nov | Kolar APMC + 2 villages (Kolar taluk / Srinivaspur) | Tomato farmers, tempo drivers, 1–2 commission agents | 10 farmer interviews, 5 transport quotes (per trip, with capacity) |
| Sun 15 Nov | Chintamani APMC or Chikkaballapur | Tomato farmers, drivers | 6 interviews, 4 quotes |
| Sat 21 Nov | Tumakuru APMC (Antharasanahalli) | Farmers (tomato/onion), FPO manager, **warehouse operator**, **a bank branch or FPO credit person** | 6 interviews, **onion storage quote + loss figure**, KCC / e-NWR loan terms |
| Sat 28 Nov | An onion market found in P1 (or a Bengaluru wholesale market) | Onion farmers, warehouse operator | 6 interviews, more storage + loss figures |
| Any | A JanAI Café (e.g. H.D. Kote / Mysuru) | 1–2 operators | Usability test of the café console; cases per day (for the jobs estimate) |

## Rules

1. **Consent first.** Read the Kannada consent script aloud, record the consent audio, and fill `consent_recorded_yn`.
2. **No personal identifiers.** No names, phone numbers, Aadhaar or bank details in the CSVs. Use `interview_id` codes (e.g. KLR-001). Use `notes_no_pii` for context only.
3. **Exact units.** Write the unit every time (per crate, per box, per quintal, per bag, per trip, percent). Don't convert in the field.
4. **Dates matter.** `sale_date` + `mandi_sold` let us look up the real modal price that day and compute the gap between what the farmer received and the market price.
5. **Audio** (consented only) goes in `field/audio/`, which git ignores. It is our Kannada voice test set.

## Files

- `farmer_interviews_template.csv`: copy to `farmer_interviews.csv`; one row per farmer per sale.
- `transport_quotes_template.csv`: copy to `transport_quotes.csv`; one row per quote (from a driver or a farmer). Always fill `capacity_value`, `charge_basis` and `one_way_or_round_trip`.
  The app reads this file directly (D61): `charge_basis` = `per_trip` | `per_crate` | `per_quintal`; for `per_trip` give
  `capacity_value` with `capacity_unit` = `crates` | `kg` | `quintal` | `tonne`; `road_km_reported` decides the distance band;
  `amount_inr` = what the farmer pays. A band switches from the 2015-16 rates to your quotes at 3 quotes.

## The six official PS 6.1 field questions (ask all six)

1. Where did you sell last season, and why there?
2. How did you learn that day's price?
3. Do you owe the trader money, and does that decide where you sell?
4. What storage is available nearby, and at what cost?
5. How much was lost to spoilage last harvest?
6. Would you wait for a better price if you could borrow against stored produce?

## Our extra questions (each fills a CSV column)

7. What price did the trader quote you that day? (`trader_quoted_price_*`)
8. How many days after the sale did the cash reach you? How soon did you need it? (`payment_delay_days`, `need_cash_within_days`)
9. How many crates were damaged or rejected on the way? How far was the trip? (`transit_damage_*`, `trip_road_km_reported`)
10. Could you pick a few days earlier or later without losing quality? How many days? (`pick_earlier_days_possible`, `pick_later_days_possible`)
11. Would you share a vehicle with neighbours to go to a farther mandi? (`would_share_vehicle_yn`)
12. Do you have a Kisan Credit Card? What interest do you pay on it? (`has_kcc_yn`, `kcc_interest_pct_reported`)
13. Would you pay a small fee only on the extra money earned? (`would_pay_success_fee_yn`)
14. What do you pay for transport per crate (or per trip) at your distance? What commission and hamali are deducted?

After each trip, run phase P8 (validate the field files, update assumptions with sources, re-run the backtest).
