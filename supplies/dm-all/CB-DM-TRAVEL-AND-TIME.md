# CB-DM-TRAVEL-AND-TIME

Audience: dm-all · Version: 0.2.9
Purpose: Read for any travel, rest or time skip. The ride-time chart is the only source of route times.

- Route times come only from `traveltime.py get A B --mode foot|horse|cart`. Never invent a time for a listed route.
- A new place gets a row (both directions; foot, horse, cart) with `traveltime.py add` BEFORE the trip is narrated.
- Start a trip with `campaign.py travel-start DEST --hours H --mode M`; advance with `travel-progress HOURS` (stop part-way: `--stop`). It refuses a route off the chart (add the row, then `--new-route`) and a trip already under way. The handoff carries the travel position. Durations in the prose match the chart (reply_check warns).
- The chart time is the WHOLE leg. If the party stops partway (or the card ends mid-route), advance only the part walked and narrate the part: "two hours walked, three to go" (walked + remaining = chart; the status block shows the rest). Never give a part as the leg's time.
- The clock never jumps backward (`campaign.py clock HOURS`).
- Long rest = 8 hours with the default watch rotation (`campaign.py rest long`); plan each night as a full long rest. Short rest = 1 hour.
- Day and time show in the status block.
