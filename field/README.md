# Field data: the real numbers only we will have

Field data replaces the stale and `field_pending` values in `config/assumptions.yaml`. It is also the "real gap" evidence in the pitch. Most teams will skip this step, so it is our moat.

## Where to go (Nov weekends)

| Date | Place | Whom | Target |
|---|---|---|---|
| Sat 14 Nov | Kolar APMC + 2 villages (Kolar taluk / Srinivaspur) | Tomato farmers, tempo drivers, 1–2 commission agents | 10 farmer interviews, 5 transport quotes |
| Sun 15 Nov | Chintamani APMC or Chikkaballapur | Tomato farmers, drivers | 6 interviews, 4 quotes |
| Sat 21 Nov | Tumakuru APMC (Antharasanahalli) | Farmers (tomato/onion), FPO manager, warehouse | 6 interviews, storage quote |
| Sat 28 Nov | An onion market found in Phase 1 (or a Bengaluru wholesale market) | Onion farmers, warehouse operator | 6 interviews, storage + loss figures |
| Any | A JanAI Café (e.g. H.D. Kote / Mysuru) | 1–2 operators | Usability test of the café console |

## Rules

1. **Consent first.** Read the Kannada consent script aloud, record the consent audio, and fill `consent_recorded_yn`.
2. **No personal identifiers.** No names, phone numbers, Aadhaar or bank details in the CSVs. Use `interview_id` codes (e.g. KLR-001). Use `notes_no_pii` for context only.
3. **Exact units.** Write the unit every time (per crate, per box, per quintal, per bag, per trip, percent). Don't convert in the field.
4. **Dates matter.** `sale_date` + `mandi_sold` let us look up the real modal price that day and compute the gap between what the farmer received and the market price.
5. **Audio** (consented only) goes in `field/audio/`, which git ignores. It is our Kannada voice test set.

## Files

- `farmer_interviews_template.csv`: copy to `farmer_interviews.csv`; one row per farmer per sale.
- `transport_quotes_template.csv`: copy to `transport_quotes.csv`; one row per quote (from a driver or a farmer).

## The six official PS 6.1 field questions (ask all six)

1. Where did you sell last season, and why there?
2. How did you learn that day's price?
3. Do you owe the trader money, and does that decide where you sell?
4. What storage is available nearby, and at what cost?
5. How much was lost to spoilage last harvest?
6. Would you wait for a better price if you could borrow against stored produce?

Also ask about business-model fit: would you pay a small fee only on the extra money earned? What do you pay for transport per crate at your distance? What commission and hamali are deducted?

After each trip, tell Claude Code: *"New field data is in field/. Run P8."*
