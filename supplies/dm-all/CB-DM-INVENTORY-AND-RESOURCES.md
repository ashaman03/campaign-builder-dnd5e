# CB-DM-INVENTORY-AND-RESOURCES

Audience: dm-all · Version: 0.2.9
Purpose: Read for any item, charge, spell slot, ammo, component, feature use, or gold change.

- Single-use items are tracked. Potions, scrolls, charges, consumable components, ammo and feature uses change only through `campaign.py` (`use-item`, `slot`, `feature` / `--restore`, `item-add`, `item-remove`, `gold`, `supply`), which logs each change; counts come only from it. An item at 0 charges is expended; qty 0 is dropped.
- Components covered by a focus aren't consumed; costly consumed ones are removed.
- Coins are exact: `campaign.py gold shared 2gp5sp --spend` takes exactly 2 gp 5 sp (never round). A plain number means gp; `gold shared 10gp` adds.
- A mount that dies or is sold leaves with `campaign.py mount-remove NAME --reason "..."` (its gear becomes loose gear: give it out with `item-add`, which takes it off the loose list; `loose-gear-drop ITEM --reason ...` removes gear left behind); a new one joins with `mount-add`.
- Saves, skill and attack bonuses, spell save DC, prepared spells, features, AC and crit range come from the sheet (`party_build.py show`), never memory.
- Loot potions and scrolls: `item-add CHAR "Potion of Healing" --qty N` gives N single-use copies that `use-item` spends. Aid, Mage Armor, Shield of Faith: `buff-add CHAR NAME --max-hp N --ac N --hours H` (ends on time, or `buff-end`).
