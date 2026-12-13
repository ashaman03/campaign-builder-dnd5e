---
name: campaign-scripts-17
description: Packed source of the Campaign Builder scripts, part 17 of 20. Use only on first run when the template import did not carry script files; the builder writes them to the box from here.
---
# Campaign scripts, packed (Q2 fallback, part 17 of 20)

Template-export fallback only. Use this ONLY if the template import did not bring the home's files (check:
`ls $CB_HOME/scripts/campaign.py $CB_HOME/supplies/manifest.json`; `CB_HOME` defaults to `~/campaign-builder`). If the files
are there, do nothing. The normal install needs no skills at all.

## Unpack (first run)
1. Write the unpacker once. Copy the FILE block for `scripts/unpack_skill.py` (in part 1) into `$CB_HOME/scripts/unpack_skill.py`
   exactly, using a quoted heredoc (`cat > ... <<'EOF'`), so nothing is changed.
2. Save this skill's text (every part) to `$CB_HOME/skill_parts/part_N.md` the same way, or point the unpacker at the
   skill files directly if you can read them on the box.
3. Run `python3 $CB_HOME/scripts/unpack_skill.py $CB_HOME/skill_parts/*.md --dest $CB_HOME`. It checks every sha256
   and refuses to write anything if a block was altered.
4. Run `python3 $CB_HOME/scripts/bootstrap.py check` (verifies scripts and supply sha256).
5. Delete `$CB_HOME/skill_parts/` afterwards (it is a copy).

<!-- FILE: scripts/srd_data.py sha256=1e6e96cf5bd3a083471d60b47c9dab360217b4bb707bdf0aeb5689ff122e5700 -->
~~~~~~python
"""Rules data for sheet rebuilds and fight rescaling: D&D 5e 2014 (SRD 5.1 names and numbers).
Monster stats: all checked against SRD 5.1 (owner, 2026-12-12; the 0.2.9 additions against the SRD 5.1 data the same day).
Coverage is deliberately small: levels 1-5, classes Fighter (Champion), Rogue (Thief), Cleric (Life), Wizard (Evocation).
Anything outside the tables is refused with a clear message, never guessed.
"""
LEVEL_RANGE = (1, 5)
SKILL_ABILITY = {
    "Acrobatics": "dex", "Animal Handling": "wis", "Arcana": "int", "Athletics": "str", "Deception": "cha", "History": "int",
    "Insight": "wis", "Intimidation": "cha", "Investigation": "int", "Medicine": "wis", "Nature": "int", "Perception": "wis",
    "Performance": "cha", "Persuasion": "cha", "Religion": "int", "Sleight of Hand": "dex", "Stealth": "dex", "Survival": "wis",
}
ARMOR = {  # name: (base AC, kind, dex cap or None)
    "Leather armor": (11, "light", None), "Studded leather armor": (12, "light", None), "Chain shirt": (13, "medium", 2),
    "Scale mail": (14, "medium", 2), "Breastplate": (14, "medium", 2), "Half plate": (15, "medium", 2),
    "Chain mail": (16, "heavy", 0), "Splint": (17, "heavy", 0), "Plate": (18, "heavy", 0),
}
WEAPONS = {  # name: (damage die, kind, finesse, versatile die)
    "Longsword": ("1d8", "melee", False, "1d10"), "Shortsword": ("1d6", "melee", True, None), "Mace": ("1d6", "melee", False, None),
    "Quarterstaff": ("1d6", "melee", False, "1d8"), "Shortbow": ("1d6", "ranged", False, None), "Dagger": ("1d4", "melee", True, None),
    "Rapier": ("1d8", "melee", True, None), "Light crossbow": ("1d8", "ranged", False, None),
}
SIMPLE = {"Mace", "Quarterstaff", "Dagger", "Shortbow", "Light crossbow"}
FULL_CASTER_SLOTS = {1: {1: 2}, 2: {1: 3}, 3: {1: 4, 2: 2}, 4: {1: 4, 2: 3}, 5: {1: 4, 2: 3, 3: 2}}

SPELLS = {  # name: (level, wizard?, cleric?)  SRD 5.1 spells up to level 3 that these classes can use
    # cantrips
    "Acid Splash": (0, 1, 0), "Chill Touch": (0, 1, 0), "Dancing Lights": (0, 1, 0), "Fire Bolt": (0, 1, 0), "Light": (0, 1, 1),
    "Mage Hand": (0, 1, 0), "Mending": (0, 1, 1), "Message": (0, 1, 0), "Minor Illusion": (0, 1, 0), "Poison Spray": (0, 1, 0),
    "Prestidigitation": (0, 1, 0), "Ray of Frost": (0, 1, 0), "Shocking Grasp": (0, 1, 0), "True Strike": (0, 1, 0),
    "Guidance": (0, 0, 1), "Resistance": (0, 0, 1), "Sacred Flame": (0, 0, 1), "Spare the Dying": (0, 0, 1), "Thaumaturgy": (0, 0, 1),
    # level 1
    "Alarm": (1, 1, 0), "Burning Hands": (1, 1, 0), "Charm Person": (1, 1, 0), "Color Spray": (1, 1, 0), "Comprehend Languages": (1, 1, 0),
    "Detect Magic": (1, 1, 1), "Disguise Self": (1, 1, 0), "Expeditious Retreat": (1, 1, 0), "False Life": (1, 1, 0),
    "Feather Fall": (1, 1, 0), "Find Familiar": (1, 1, 0), "Fog Cloud": (1, 1, 0), "Grease": (1, 1, 0), "Identify": (1, 1, 0),
    "Jump": (1, 1, 0), "Longstrider": (1, 1, 0), "Mage Armor": (1, 1, 0), "Magic Missile": (1, 1, 0),
    "Protection from Evil and Good": (1, 1, 1), "Shield": (1, 1, 0), "Silent Image": (1, 1, 0), "Sleep": (1, 1, 0),
    "Thunderwave": (1, 1, 0), "Unseen Servant": (1, 1, 0), "Witch Bolt": (1, 1, 0),
    "Bane": (1, 0, 1), "Bless": (1, 0, 1), "Command": (1, 0, 1), "Create or Destroy Water": (1, 0, 1), "Cure Wounds": (1, 0, 1),
    "Detect Evil and Good": (1, 0, 1), "Detect Poison and Disease": (1, 0, 1), "Guiding Bolt": (1, 0, 1), "Healing Word": (1, 0, 1),
    "Inflict Wounds": (1, 0, 1), "Purify Food and Drink": (1, 0, 1), "Sanctuary": (1, 0, 1), "Shield of Faith": (1, 0, 1),
    # level 2
    "Alter Self": (2, 1, 0), "Arcane Lock": (2, 1, 0), "Blur": (2, 1, 0), "Darkness": (2, 1, 0), "Darkvision": (2, 1, 0),
    "Detect Thoughts": (2, 1, 0), "Flaming Sphere": (2, 1, 0), "Gust of Wind": (2, 1, 0), "Hold Person": (2, 1, 1),
    "Invisibility": (2, 1, 0), "Knock": (2, 1, 0), "Levitate": (2, 1, 0), "Mirror Image": (2, 1, 0), "Misty Step": (2, 1, 0),
    "Scorching Ray": (2, 1, 0), "See Invisibility": (2, 1, 0), "Shatter": (2, 1, 0), "Suggestion": (2, 1, 0), "Web": (2, 1, 0),
    "Aid": (2, 0, 1), "Augury": (2, 0, 1), "Calm Emotions": (2, 0, 1), "Enhance Ability": (2, 0, 1), "Lesser Restoration": (2, 0, 1),
    "Prayer of Healing": (2, 0, 1), "Silence": (2, 0, 1), "Spiritual Weapon": (2, 0, 1), "Warding Bond": (2, 0, 1), "Zone of Truth": (2, 0, 1),
    # level 3
    "Animate Dead": (3, 1, 1), "Blink": (3, 1, 0), "Counterspell": (3, 1, 0), "Dispel Magic": (3, 1, 1), "Fear": (3, 1, 0),
    "Fireball": (3, 1, 0), "Fly": (3, 1, 0), "Haste": (3, 1, 0), "Hypnotic Pattern": (3, 1, 0), "Lightning Bolt": (3, 1, 0),
    "Major Image": (3, 1, 0), "Slow": (3, 1, 0), "Stinking Cloud": (3, 1, 0), "Tongues": (3, 1, 1), "Vampiric Touch": (3, 1, 0),
    "Beacon of Hope": (3, 0, 1), "Create Food and Water": (3, 0, 1), "Daylight": (3, 0, 1), "Mass Healing Word": (3, 0, 1),
    "Remove Curse": (3, 1, 1), "Revivify": (3, 0, 1), "Spirit Guardians": (3, 0, 1), "Speak with Dead": (3, 0, 1),
}
LIFE_DOMAIN = {1: ["Bless", "Cure Wounds"], 3: ["Lesser Restoration", "Spiritual Weapon"], 5: ["Beacon of Hope", "Revivify"]}

PRIMARY = {"Fighter": "str", "Rogue": "dex", "Cleric": "wis", "Wizard": "int"}
SUBCLASS = {"Fighter": "Champion", "Rogue": "Thief", "Cleric": "Life", "Wizard": "Evocation"}  # the only ones in the tables
CLASSES = {
    "Fighter": {"die": 10, "saves": ["str", "con"], "pick": 2,
                "skills": ["Acrobatics", "Animal Handling", "Athletics", "History", "Insight", "Intimidation", "Perception", "Survival"],
                "armor": {"light", "medium", "heavy"}, "shield": True, "default_armor": "Chain mail"},
    "Rogue": {"die": 8, "saves": ["dex", "int"], "pick": 4,
              "skills": ["Acrobatics", "Athletics", "Deception", "Insight", "Intimidation", "Investigation", "Perception",
                         "Performance", "Persuasion", "Sleight of Hand", "Stealth"],
              "armor": {"light"}, "shield": False, "default_armor": "Leather armor"},
    "Cleric": {"die": 8, "saves": ["wis", "cha"], "pick": 2,
               "skills": ["History", "Insight", "Medicine", "Persuasion", "Religion"],
               "armor": {"light", "medium"}, "shield": True, "default_armor": "Scale mail", "caster": "wis"},
    "Wizard": {"die": 6, "saves": ["int", "wis"], "pick": 2,
               "skills": ["Arcana", "History", "Insight", "Investigation", "Medicine", "Religion"],
               "armor": set(), "shield": False, "default_armor": None, "caster": "int"},
}
DEFAULT_CANTRIPS = {
    "Cleric": ["Sacred Flame", "Guidance", "Spare the Dying", "Light", "Thaumaturgy"],
    "Wizard": ["Fire Bolt", "Mage Hand", "Prestidigitation", "Ray of Frost", "Light"],
}
DEFAULT_PREPARED = {
    "Cleric": ["Healing Word", "Guiding Bolt", "Shield of Faith", "Sanctuary", "Prayer of Healing", "Aid", "Spirit Guardians",
               "Dispel Magic", "Mass Healing Word", "Command", "Hold Person", "Silence"],
    "Wizard": ["Magic Missile", "Shield", "Detect Magic", "Mage Armor", "Misty Step", "Scorching Ray", "Fireball", "Counterspell",
               "Thunderwave", "Web", "Sleep", "Burning Hands", "Invisibility", "Lightning Bolt", "Dispel Magic", "Hold Person"],
}
# Feature text is a short paraphrase of the 2014 PHB; the DM reads these on the sheet instead of recalling them.
FEATURES = {
    "Fighter": {
        1: [("Fighting Style: Dueling", "+2 damage with a melee weapon held in one hand and no other weapon (a shield is fine)."),
            ("Second Wind", "Bonus action: regain 1d10 + fighter level HP. Once per short or long rest.")],
        2: [("Action Surge", "Once per short or long rest: take one extra action on your turn (not another Attack bonus action).")],
        5: [("Extra Attack", "Attack twice, not once, when you take the Attack action.")],
    },
    "Rogue": {
        1: [("Sneak Attack", "Once per turn, +{sneak}d6 damage with a finesse or ranged weapon if you have advantage or an ally is within 5 ft of the target."),
            ("Expertise", "Double proficiency bonus on the chosen skills / thieves' tools."),
            ("Thieves' Cant", "A secret mix of dialect, jargon, and code; you can hide messages in apparently normal conversation.")],
        2: [("Cunning Action", "Bonus action: Dash, Disengage, or Hide.")],
        5: [("Uncanny Dodge", "Reaction: halve the damage of one attack from an attacker you can see.")],
    },
    "Cleric": {
        1: [("Spellcasting", "Wisdom casting. Prepares WIS mod + level spells; domain spells are always prepared.")],
        2: [("Channel Divinity", "Once per short or long rest (twice from level 6): Turn Undead, or the domain option.")],
        5: [("Destroy Undead", "Turned undead of CR 1/2 or lower are destroyed.")],
    },
    "Wizard": {
        1: [("Spellcasting", "Intelligence casting from a spellbook. Prepares INT mod + level spells."),
            ("Arcane Recovery", "Once per day on a short rest: recover expended slots totalling up to half your wizard level (rounded up), none of 6th level or higher.")],
    },
}
SUBCLASS_FEATURES = {
    "Champion": {3: [("Improved Critical", "Weapon attacks score a critical hit on a roll of 19 or 20.")]},
    "Thief": {3: [("Fast Hands", "Cunning Action bonus action can also be Sleight of Hand, use thieves' tools, or Use an Object."),
                  ("Second-Story Work", "Climbing costs no extra movement; running jumps add DEX mod feet.")]},
    "Life": {1: [("Disciple of Life", "Healing spells of level 1+ heal an extra 2 + spell level HP."),
                 ("Bonus Proficiency: heavy armor", "Proficient with heavy armor.")],
             2: [("Channel Divinity: Preserve Life", "Action: restore up to 5 x cleric level HP total, split among creatures within 30 ft, each no higher than half their max HP.")]},
    "Evocation": {2: [("Evocation Savant", "Half cost and time to copy evocation spells into the spellbook."),
                      ("Sculpt Spells", "When you cast an evocation spell, protect 1 + spell level creatures you can see from it.")]},
}

# Monsters used by fight rescaling: name -> data. `family` groups creatures that can stand in for each other without
# changing the story; rescale_ok false means "different story" (intelligent, a boss, a changed element) and is never auto-picked.
# `source`: "SRD 5.1" for every creature in this table (the free System Reference Document, CC-BY-4.0). Keep it that way:
# add only SRD 5.1 creatures. Any creature NOT in this table can still be
# rescaled by changing counts only (rescale.py), so every monster the card checker accepts has a path.
MONSTERS = {
    "Wolf": {"cr": "1/4", "family": "wolves", "ac": 13, "hp": 11, "stat": "bite +4, 2d4+2, knock prone DC 11 STR; pack tactics", "rescale_ok": True},
    "Dire Wolf": {"cr": "1", "family": "wolves", "ac": 14, "hp": 37, "stat": "bite +5, 2d6+3, knock prone DC 13 STR; pack tactics", "rescale_ok": True},
    "Worg": {"cr": "1/2", "family": "wolves", "ac": 13, "hp": 26, "stat": "bite +5, 2d6+3, knock prone DC 13 STR", "rescale_ok": False},
    "Winter Wolf": {"cr": "3", "family": "wolves", "ac": 13, "hp": 75, "stat": "bite +6, 2d6+4, prone DC 14 STR; cold breath 4d8 DC 12 DEX (recharge 5-6)", "rescale_ok": False},
    "Awakened Shrub": {"cr": "0", "family": "awakened plants", "ac": 9, "hp": 10, "stat": "rake +1, 1d4-1, vulnerable to fire", "rescale_ok": True},
    "Violet Fungus": {"cr": "1/4", "family": "awakened plants", "ac": 5, "hp": 18, "stat": "1d4 rotting touches per turn, +2, 1d8 necrotic, reach 10 ft; rooted in place; immune to blinded and frightened", "rescale_ok": False},
    "Awakened Tree": {"cr": "2", "family": "awakened plants", "ac": 13, "hp": 59, "stat": "slam +6, 3d6+4, vulnerable to fire", "rescale_ok": True},
    "Shambling Mound": {"cr": "5", "family": "awakened plants", "ac": 15, "hp": 136, "stat": "two slams +7, 2d8+4, engulf", "rescale_ok": False},
    # 0.2.7 (playtest M3): common SRD undead, goblinoids, humanoids and others, so mid-campaign re-tuning covers them
    # (confirmed against SRD 5.1 by the owner, 2026-12-12).
    "Skeleton": {"cr": "1/4", "family": "undead", "ac": 13, "hp": 13, "stat": "shortsword +4, 1d6+2; shortbow +4, 1d6+2; vulnerable to bludgeoning", "rescale_ok": True},
    "Zombie": {"cr": "1/4", "family": "undead", "ac": 8, "hp": 22, "stat": "slam +3, 1d6+1; Undead Fortitude", "rescale_ok": True},
    "Ghoul": {"cr": "1", "family": "undead", "ac": 12, "hp": 22, "stat": "bite +2, 2d6+2; claws +4, 2d4+2, paralysed DC 10 CON (not elves or undead)", "rescale_ok": True},
    "Ghast": {"cr": "2", "family": "undead", "ac": 13, "hp": 36, "stat": "bite +3, 2d8+3; claws +5, 2d6+3, paralysed DC 10 CON; stench DC 10 CON; turning defiance", "rescale_ok": False},
    "Wight": {"cr": "3", "family": "undead", "ac": 14, "hp": 45, "stat": "two longsword +4, 1d8+2 or life drain +4, 1d6+2 necrotic; longbow +4, 1d8+2", "rescale_ok": False},
    "Goblin": {"cr": "1/4", "family": "goblinoids", "ac": 15, "hp": 7, "stat": "scimitar +4, 1d6+2; shortbow +4, 1d6+2; Nimble Escape", "rescale_ok": True},
    "Hobgoblin": {"cr": "1/2", "family": "goblinoids", "ac": 18, "hp": 11, "stat": "longsword +3, 1d8+1; longbow +3, 1d8+1; Martial Advantage +2d6 once per turn", "rescale_ok": True},
    "Bugbear": {"cr": "1", "family": "goblinoids", "ac": 16, "hp": 27, "stat": "morningstar +4, 2d8+2; javelin +4, 2d6+2 melee / 1d6+2 ranged; Brute; Surprise Attack +2d6", "rescale_ok": True},
    "Bandit": {"cr": "1/8", "family": "bandits", "ac": 12, "hp": 11, "stat": "scimitar +3, 1d6+1; light crossbow +3, 1d8+1", "rescale_ok": True},
    "Thug": {"cr": "1/2", "family": "bandits", "ac": 11, "hp": 32, "stat": "two maces +4, 1d6+2; heavy crossbow +2, 1d10; pack tactics", "rescale_ok": True},
    "Bandit Captain": {"cr": "2", "family": "bandits", "ac": 15, "hp": 65, "stat": "three attacks: two scimitar +5, 1d6+3 and dagger +5, 1d4+3; parry +2 AC", "rescale_ok": False},
    "Cultist": {"cr": "1/8", "family": "cultists", "ac": 12, "hp": 9, "stat": "scimitar +3, 1d6+1; Dark Devotion", "rescale_ok": True},
    "Cult Fanatic": {"cr": "2", "family": "cultists", "ac": 13, "hp": 33, "stat": "two daggers +4, 1d4+2; spells (DC 11): hold person, spiritual weapon, inflict wounds", "rescale_ok": False},
    "Orc": {"cr": "1/2", "family": "orcs", "ac": 13, "hp": 15, "stat": "greataxe +5, 1d12+3; javelin +5, 1d6+3; Aggressive", "rescale_ok": True},
    "Ogre": {"cr": "2", "family": "giants", "ac": 11, "hp": 59, "stat": "greatclub +6, 2d8+4; javelin +6, 2d6+4", "rescale_ok": False},
    "Giant Crab": {"cr": "1/8", "family": "shore", "ac": 15, "hp": 13, "stat": "claw +3, 1d6+1, grappled DC 11", "rescale_ok": True},
    # 0.2.9 (round-3 playtests): common low-CR creatures the crit check missed. Checked against the SRD 5.1 monster data
    # (dnd5eapi.co 2014 SRD endpoint, 2026-12-12). A saving-throw rider is written after "then save" so the crit check never doubles it.
    "Giant Rat": {"cr": "1/8", "family": "rats", "ac": 12, "hp": 7, "stat": "bite +4, 1d4+2 piercing; keen smell; pack tactics", "rescale_ok": True},
    "Swarm of Rats": {"cr": "1/4", "family": "rats", "ac": 10, "hp": 24, "stat": "bites +2, 2d6 piercing (1d6 at half HP or less); resists bludgeoning, piercing and slashing; swarm", "rescale_ok": True},
    "Kobold": {"cr": "1/8", "family": "kobolds", "ac": 12, "hp": 5, "stat": "dagger +4, 1d4+2 piercing; sling +4, 1d4+2 bludgeoning; pack tactics; sunlight sensitivity", "rescale_ok": True},
    "Giant Wolf Spider": {"cr": "1/4", "family": "spiders", "ac": 13, "hp": 11, "stat": "bite +3, 1d6+1 piercing, then save DC 11 CON vs 2d6 poison (half on a success; brought to 0 HP by the poison: stable but poisoned and paralysed for 1 hour); spider climb; web walker", "rescale_ok": True},
    "Giant Spider": {"cr": "1", "family": "spiders", "ac": 14, "hp": 26, "stat": "bite +5, 1d8+3 piercing, then save DC 11 CON vs 2d8 poison (half on a success; brought to 0 HP by the poison: stable but poisoned and paralysed for 1 hour); web +5 ranged, restrained, escape DC 12 STR; spider climb", "rescale_ok": True},
    "Ettercap": {"cr": "2", "family": "spiders", "ac": 13, "hp": 44, "stat": "multiattack (bite and claws); bite +4, 1d8+2 piercing plus 1d8 poison, then save DC 11 CON or poisoned 1 minute; claws +4, 2d4+2 slashing; web +4 ranged, restrained, escape DC 11 STR", "rescale_ok": False},
    "Specter": {"cr": "1", "family": "undead", "ac": 12, "hp": 22, "stat": "life drain +4, 3d6 necrotic, then save DC 10 CON or max HP reduced by the damage; incorporeal; resists nonmagical weapons; immune to necrotic and poison; sunlight sensitivity", "rescale_ok": False},
    "Merrow": {"cr": "2", "family": "shore", "ac": 13, "hp": 45, "stat": "bite +6, 1d8+4 and claws +6, 2d4+4; harpoon +6, 2d6+4, pull 20 ft", "rescale_ok": False},
}
SOURCE_DEFAULT = "SRD 5.1"


def source(name):
    """'SRD 5.1' or 'Monster Manual' for a table creature; None for a creature not in the table."""
    m = MONSTERS.get(name)
    return None if m is None else m.get("source", SOURCE_DEFAULT)
~~~~~~

<!-- FILE: scripts/supplies.py sha256=36456fa9504ef531c18351d2327d12a1ee5a449678a6818155ecdfa813b580f3 -->
~~~~~~python
#!/usr/bin/env python3
"""Supplies: every rule pack is a labeled file under $CB_HOME/supplies/, listed in supplies/manifest.json.
Audiences: builder (the builder reads these itself), dm-all (every DM), dm-ondemand (every DM, but read only when the topic comes up; not counted in the dm-all size cap), dm-card-NN (only the DM for card NN).

  supplies.py list [--audience builder|dm-all|dm-card-NN]
  supplies.py verify                          manifest vs files (ids, paths, audiences, sha256, no unlisted files)
  supplies.py refresh --version X             after editing a supply file: recompute sha256, set versions (build/maintenance)
  supplies.py --root R pin [--version X]      snapshot the DM-audience items into R/builder/supplies_pinned/X/ (never edited)
  supplies.py --root R kit --card NN --dest D copy that DM's kit (dm-all + dm-card-NN) from the pinned snapshot into D, plus KIT.md
  supplies.py kit-verify --dest D             a DM checks its own kit copy (exit 0 = every file present and unaltered)
"""
import argparse
import json
import re
import shutil
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from cb_common import atomic_write_json, atomic_write_text, campaign_root, cb_home, paths, read_json, sha256_file  # noqa: E402

AUD_RE = re.compile(r"^(builder|dm-all|dm-ondemand|dm-card-\d\d)$")
ITEM_KEYS = ("id", "version", "audience", "path", "purpose")
PREFIX = {"builder": "CB-BUILDER-", "dm-all": "CB-DM-", "dm-ondemand": "CB-DM-"}


def load_manifest(home):
    m = read_json(Path(home) / "supplies" / "manifest.json")
    if m is None:
        raise SystemExit(f"ERROR: no supplies/manifest.json under {home}")
    return m


def verify(home, manifest=None):
    home = Path(home)
    m = manifest or load_manifest(home)
    errs, seen = [], set()
    if not m.get("supplies_version"):
        errs.append("manifest has no supplies_version")
    for it in m.get("items", []):
        iid = it.get("id", "?")
        for k in ITEM_KEYS:
            if not it.get(k):
                errs.append(f"{iid}: missing {k}")
        if iid in seen:
            errs.append(f"{iid}: duplicate id")
        seen.add(iid)
        aud = it.get("audience", "")
        if not AUD_RE.match(aud):
            errs.append(f"{iid}: bad audience {aud!r}")
            continue
        if it.get("path") != f"supplies/{aud}/{iid}.md":
            errs.append(f"{iid}: path must be supplies/{aud}/{iid}.md, got {it.get('path')}")
        if not iid.startswith(PREFIX.get(aud, "CB-DM-")):
            errs.append(f"{iid}: id must start with {PREFIX.get(aud, 'CB-DM-')}")
        f = home / it.get("path", "")
        if not f.is_file():
            errs.append(f"{iid}: file missing {it.get('path')}")
        elif sha256_file(f) != it.get("sha256"):
            errs.append(f"{iid}: sha256 differs (file edited without `supplies.py refresh`)")
        elif not f.read_text(encoding="utf-8").startswith(f"# {iid}\n"):
            errs.append(f"{iid}: file does not start with its own label '# {iid}'")
    listed = {it.get("path") for it in m.get("items", [])}
    for f in sorted((home / "supplies").glob("*/*.md")):
        if f.relative_to(home).as_posix() not in listed:
            errs.append(f"unlisted supply file {f.relative_to(home).as_posix()}")
    return errs


def select(m, audiences):
    items = [it for it in m["items"] if it["audience"] in audiences]
    return sorted(items, key=lambda it: (it["audience"] != "dm-all", it["audience"], it.get("order", 999), it["id"]))


def refresh(home, version):
    home = Path(home)
    m = load_manifest(home)
    m["supplies_version"] = version
    for it in m["items"]:
        f = home / it["path"]
        if not f.is_file():
            raise SystemExit(f"ERROR: {it['id']}: file missing {it['path']}")
        s = sha256_file(f)
        if s != it.get("sha256"):
            it["version"] = version
            it["sha256"] = s
    atomic_write_json(home / "supplies" / "manifest.json", m)
    return verify(home)


def pin(root, home, version=None):
    P = paths(root)
    m = load_manifest(home)
    errs = verify(home, m)
    if errs:
        raise SystemExit("ERROR: supplies do not verify:\n  " + "\n  ".join(errs))
    version = version or m["supplies_version"]
    dst = P["supplies_pinned"] / version
    if dst.exists():
        raise SystemExit(f"ERROR: supplies {version} already pinned for this campaign; use a new version")
    items = [it for it in m["items"] if it["audience"] != "builder"]
    for it in items:
        (dst / it["audience"]).mkdir(parents=True, exist_ok=True)
        shutil.copyfile(Path(home) / it["path"], dst / it["path"].split("/", 1)[1])
    pm = {"schema": m.get("schema", 1), "supplies_version": version, "items": items}
    atomic_write_json(dst / "manifest.json", pm)
    lc = read_json(P["lifecycle"])
    if lc is not None:
        lc["supplies_version"] = version
        atomic_write_json(P["lifecycle"], lc)
    return dst, len(items)


def kit(root, card, dest):
    """Copy DM card's kit from the campaign's pinned snapshot (per its manifest), verify, write KIT.md."""
    P = paths(root)
    lc = read_json(P["lifecycle"]) or {}
    version = lc.get("supplies_version")
    if not version:
        raise SystemExit("ERROR: supplies are not pinned for this campaign; run `supplies.py pin` first")
    snap = P["supplies_pinned"] / version
    pm = read_json(snap / "manifest.json")
    if pm is None:
        raise SystemExit(f"ERROR: pinned snapshot {snap} has no manifest")
    items = select(pm, {"dm-all", "dm-ondemand", f"dm-card-{card}"})
    if not items:
        raise SystemExit("ERROR: no DM items in the pinned manifest")
    dest = Path(dest)
    dest.mkdir(parents=True, exist_ok=True)
    for it in items:
        src = snap / it["path"].split("/", 1)[1]
        if sha256_file(src) != it["sha256"]:
            raise SystemExit(f"ERROR: pinned {it['id']} was altered (sha256)")
        shutil.copyfile(src, dest / f"{it['id']}.md")
    rp = Path(root) / "shared" / "rules_profile.md"
    if rp.is_file():  # 0.2.5: a campaign carried over from earlier play ships the player's standing rules in every DM's kit
        shutil.copyfile(rp, dest / "CB-DM-RULES-PROFILE.md")
        items = list(items) + [{"id": "CB-DM-RULES-PROFILE", "version": "campaign", "audience": "dm-all",
                                "purpose": "This player's standing table rules carried from earlier play (campaign file shared/rules_profile.md).",
                                "sha256": sha256_file(dest / "CB-DM-RULES-PROFILE.md")}]
    kit_items = [{k: it[k] for k in ("id", "version", "audience", "purpose", "sha256")} for it in items]
    atomic_write_json(dest / "kit_manifest.json", {"supplies_version": version, "card": card, "items": kit_items})
    always = [it for it in items if it["audience"] != "dm-ondemand"]
    ondemand = [it for it in items if it["audience"] == "dm-ondemand"]
    lines = [f"# KIT for the DM of card {card} (supplies {version})", "",
             "Read every file below, in this order, at the start of every session. CB-DM-CORE first.", ""]
    lines += [f"{i}. `{it['id']}.md`: {it['purpose']}" for i, it in enumerate(always, 1)]
    if ondemand:
        lines += ["", "## On demand (do NOT read at session start; open only when the topic comes up)", ""]
        lines += [f"- `{it['id']}.md`: {it['purpose']}" for it in ondemand]
    atomic_write_text(dest / "KIT.md", "\n".join(lines) + "\n")
    errs = kit_verify(dest)
    if errs:
        raise SystemExit("ERROR: kit copy failed verification: " + "; ".join(errs))
    return items, version


def kit_verify(dest):
    dest = Path(dest)
    km = read_json(dest / "kit_manifest.json")
    if km is None:
        return [f"no kit_manifest.json in {dest}"]
    errs = []
    if not (dest / "KIT.md").is_file():
        errs.append("KIT.md missing")
    for it in km["items"]:
        f = dest / f"{it['id']}.md"
        if not f.is_file():
            errs.append(f"{it['id']}: missing")
        elif sha256_file(f) != it["sha256"]:
            errs.append(f"{it['id']}: altered")
    return errs


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--root"); ap.add_argument("--home")
    sub = ap.add_subparsers(dest="cmd", required=True)
    ls = sub.add_parser("list"); ls.add_argument("--audience")
    sub.add_parser("verify")
    rf = sub.add_parser("refresh"); rf.add_argument("--version", required=True)
    pn = sub.add_parser("pin"); pn.add_argument("--version")
    k = sub.add_parser("kit"); k.add_argument("--card", required=True); k.add_argument("--dest", required=True)
    kv = sub.add_parser("kit-verify"); kv.add_argument("--dest", required=True)
    a = ap.parse_args(argv)
    home = Path(a.home).resolve() if a.home else cb_home()
    if a.cmd == "list":
        for it in sorted(load_manifest(home)["items"], key=lambda i: (i["audience"], i.get("order", 999))):
            if not a.audience or it["audience"] == a.audience:
                print(f"{it['id']}\t{it['audience']}\t{it['path']}\t{it['purpose']}")
        return 0
    if a.cmd == "verify":
        errs = verify(home)
        if errs:
            print("PROBLEMS:\n  " + "\n  ".join(errs)); return 1
        print(f"supplies OK: {len(load_manifest(home)['items'])} items, version {load_manifest(home)['supplies_version']}"); return 0
    if a.cmd == "refresh":
        errs = refresh(home, a.version)
        print("PROBLEMS:\n  " + "\n  ".join(errs) if errs else f"refreshed to {a.version}"); return 1 if errs else 0
    if a.cmd == "kit-verify":
        errs = kit_verify(a.dest)
        if errs:
            print("KIT PROBLEMS: " + "; ".join(errs)); return 1
        print(f"KIT OK {len(read_json(Path(a.dest) / 'kit_manifest.json')['items'])} files"); return 0
    root = campaign_root(a.root)
    if a.cmd == "pin":
        dst, n = pin(root, home, a.version)
        print(f"supplies pinned at {dst} ({n} DM items)"); return 0
    items, version = kit(root, a.card, a.dest)
    print(f"kit for card {a.card}: {len(items)} files, supplies {version}, at {a.dest}"); return 0


if __name__ == "__main__":
    sys.exit(main())
~~~~~~

<!-- FILE: scripts/traveltime.py sha256=faff911839423c76a3cd24b5c9b8ac16166f38e178e6f700bae8e3be55810cb0 -->
~~~~~~python
#!/usr/bin/env python3
"""Reads the ride-time chart (shared/map_times.md); adds rows. The chart is the ONLY source for route times.

  traveltime.py get "Marlow Crossing" "Thistle Hollow" --mode foot
  traveltime.py add "Thistle Hollow" "Old Shrine" --foot 2h --horse 1h --cart 1.5h
  traveltime.py add "Gullhaven" "Bell Rocks" --foot 0.5h          (0.2.7: a mode left out is written "-": no route that way)
  traveltime.py list
Times are written like 5 h, 2.5 h, 2 d (1 d = 24 h of travel time as stated, not rolled).
"""
import argparse
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from cb_common import atomic_write_text, campaign_root, paths  # noqa: E402

HEADER = "Route                                   Foot     Horse    Cart"
T_ = r"(\S+ [hd]|-)"  # 0.2.7 (playtest easy B1): "-" means no route by this mode (a footpath, a cliff stair)
ROW = re.compile(r"^(.+?)\s+<->\s+(.+?)\s{2,}" + T_ + r"\s+" + T_ + r"\s+" + T_ + r"\s*$")
MODES = ("foot", "horse", "cart")


def to_hours(t):
    n, u = t.split()
    return float(n) * (24 if u == "d" else 1)


def parse_time(s):
    if s is None or str(s).strip() in ("-", ""):
        return "-"
    m = re.fullmatch(r"\s*([\d.]+)\s*([hd])\s*", s)
    if not m:
        raise SystemExit(f"ERROR: bad time '{s}' (use like 5h or 2d)")
    return f"{float(m.group(1)):g} {m.group(2)}"


def rows(root):
    p = paths(root)["map_times"]
    out = []
    if p.exists():
        for line in p.read_text(encoding="utf-8").splitlines():
            m = ROW.match(line)
            if m:
                out.append((m.group(1).strip(), m.group(2).strip(), m.group(3), m.group(4), m.group(5)))
    return out


def get(root, a, b, mode):
    for r in rows(root):
        if {r[0].lower(), r[1].lower()} == {a.lower(), b.lower()}:
            return r[2 + MODES.index(mode)]
    return None


def route_modes(root, a, b):
    """{mode: time} for a listed route (modes with '-' left out), or None when the route is not on the chart."""
    for r in rows(root):
        if {r[0].lower(), r[1].lower()} == {a.lower(), b.lower()}:
            return {m: r[2 + i] for i, m in enumerate(MODES) if r[2 + i] != "-"}
    return None


def write_rows(root, rs):
    lines = ["# Ride-time chart (text only; the only source for route times)", "", "```", HEADER]
    for r in rs:
        lines.append(f"{(r[0] + ' <-> ' + r[1]):<40}{r[2]:<9}{r[3]:<9}{r[4]}")
    lines += ["```", ""]
    atomic_write_text(paths(root)["map_times"], "\n".join(lines))


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--root")
    sub = ap.add_subparsers(dest="cmd", required=True)
    g = sub.add_parser("get"); g.add_argument("a"); g.add_argument("b"); g.add_argument("--mode", choices=MODES, required=True)
    ad = sub.add_parser("add"); ad.add_argument("a"); ad.add_argument("b")
    for m in MODES:
        ad.add_argument(f"--{m}", default=None, help="time, or leave out / '-' when there is no route this way")
    sub.add_parser("list")
    x = ap.parse_args(argv)
    root = campaign_root(x.root)
    if x.cmd == "get":
        t = get(root, x.a, x.b, x.mode)
        if t is None:
            print(f"NO ROW: add '{x.a} <-> {x.b}' before narrating the trip"); return 1
        if t == "-":
            ok = route_modes(root, x.a, x.b)
            print(f"NO ROUTE by {x.mode} on the chart for {x.a} <-> {x.b}; possible: " + (", ".join(f"{k} {v}" for k, v in ok.items()) or "none")); return 1
        print(f"{t} ({to_hours(t):g} h)"); return 0
    if x.cmd == "list":
        for r in rows(root):
            print(f"{r[0]} <-> {r[1]}: " + ", ".join(f"{m} {r[2 + i] if r[2 + i] != '-' else 'no route'}" for i, m in enumerate(MODES)))
        return 0
    rs = rows(root)
    if any({r[0].lower(), r[1].lower()} == {x.a.lower(), x.b.lower()} for r in rs):
        print("row exists; the chart never changes a listed route"); return 1
    tt = (parse_time(x.foot), parse_time(x.horse), parse_time(x.cart))
    if all(v == "-" for v in tt):
        raise SystemExit("ERROR: give at least one of --foot, --horse, --cart")
    rs.append((x.a, x.b) + tt)
    write_rows(root, rs)
    print("row added"); return 0


if __name__ == "__main__":
    sys.exit(main())
~~~~~~

<!-- FILE: scripts/usage_guard.py sha256=d438b7b9df201b5e95efd7eaa1a12f3739dec59aa608692f9d16d20699f58076 -->
~~~~~~python
#!/usr/bin/env python3
"""Play comes first: before any heavy builder step, check the player's remaining plan usage and downgrade the optional parts.

  usage_guard.py --root R record --left 18          the builder read its usage tool (e.g. CheckSubscriptionUsage): percent of the plan left
  usage_guard.py --root R decide --step STEP [--left 18]
        STEP: full_test | quick_check | lore_export | lore_import | builder_package | write_card | optional_extra
        prints JSON {"step","action","line"}; line (when set) is the one plain sentence to tell the player.

Rules (LOW = under 25% left; unknown or unreadable usage counts as normal):
  full_test       -> low: run the quick check instead (the state-integrity and spoiler checks run either way)
  optional_extra  -> low: skip it (the peek, extra recaps, a world-bible markdown re-render, anything the story does not need)
  quick_check, lore_export, lore_import, builder_package -> always proceed (they are small, and the story needs them)
  write_card      -> ALWAYS proceed at full quality. Low usage never makes a card leaner or the story worse: only testing and
                     optional non-story extras are ever downgraded.
Nothing here ever blocks play. A reading older than 30 minutes is ignored.
"""
import argparse
import json
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from cb_common import atomic_write_json, campaign_root, now_iso, paths, read_json  # noqa: E402

LOW = 25.0
STALE_SECONDS = 30 * 60
STEPS = {"full_test", "quick_check", "lore_export", "lore_import", "builder_package", "write_card", "optional_extra"}


def reading_file(root):
    return paths(root)["builder"] / "usage_reading.json"


def current_left(root, left=None):
    """Percent left: the --left argument, else a fresh recorded reading, else None (unknown)."""
    if left is not None:
        return float(left)
    try:
        r = read_json(reading_file(root)) if root else None
        if r and time.time() - float(r.get("epoch", 0)) <= STALE_SECONDS:
            return float(r["left"])
    except Exception:  # unreadable, malformed or partial: counts as unknown (normal), never an error that blocks play
        pass
    return None


def decide(root, step, left=None):
    if step not in STEPS:
        raise SystemExit(f"ERROR: unknown step {step!r}; one of {sorted(STEPS)}")
    pct = current_left(root, left)
    low = pct is not None and pct < LOW
    action, line = "proceed", ""
    if step == "full_test" and low:
        action = "downgrade_to_quick_check"
        line = f"Your usage is low ({pct:g}% left), so I'm running the quick check instead of the full test, to save usage for playing."
    elif step == "optional_extra" and low:
        action = "skip"
        line = f"Your usage is low ({pct:g}% left), so I'm skipping an optional extra to save usage for playing."
    return {"step": step, "usage_left_percent": pct, "low": low, "action": action, "line": line}


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--root")
    sub = ap.add_subparsers(dest="cmd", required=True)
    r = sub.add_parser("record"); r.add_argument("--left", type=float, required=True)
    d = sub.add_parser("decide"); d.add_argument("--step", required=True); d.add_argument("--left", type=float)
    a = ap.parse_args(argv)
    root = campaign_root(a.root)
    if a.cmd == "record":
        if not 0 <= a.left <= 100:
            raise SystemExit("ERROR: --left is a percent from 0 to 100")
        paths(root)["builder"].mkdir(parents=True, exist_ok=True)
        atomic_write_json(reading_file(root), {"left": a.left, "epoch": time.time(), "at": now_iso(root)})
        print(f"recorded {a.left:g}% left"); return 0
    print(json.dumps(decide(root, a.step, a.left), indent=2)); return 0


if __name__ == "__main__":
    sys.exit(main())
~~~~~~

<!-- FILE: scripts/watchdog.py sha256=30b61090602027c25bd616aa5901931390526c470fc9c9fb2c8e67b8034631f8 -->
~~~~~~python
#!/usr/bin/env python3
"""Manual stuck-handoff check (the scheduled watchdog routine was retired 2026-12-05). Flags any
trusted handoff (.done) with no .ack older than the threshold (default 60 min), and any orphan .tmp
older than the threshold. Prints NOTHING and exits 0 when nothing is stuck, or when
watchdog_enabled is false in settings.json (the default; keep it false).

  watchdog.py [--root R] [--threshold-min 60] [--now EPOCH]     exit 0 quiet, exit 10 = something flagged
"""
import argparse
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from cb_common import campaign_root, paths, settings  # noqa: E402

MAX_FILES = 10000  # stop condition for the scan


def scan(root, threshold_min=None, now=None):
    s = settings(root)
    if not s.get("watchdog_enabled", False):
        return []
    thr = (threshold_min if threshold_min is not None else s.get("watchdog_threshold_minutes", 60)) * 60
    now = now if now is not None else time.time()
    d = paths(root)["handoffs"]
    if not d.exists():
        return []
    flags = []
    for i, done in enumerate(sorted(d.glob("handoff_*.done"))):
        if i >= MAX_FILES:
            break
        card = done.stem.split("_", 1)[1]
        ack = d / f"handoff_{card}.ack"
        age = now - done.stat().st_mtime
        if not ack.exists() and age > thr:
            flags.append(f"STUCK: handoff card {card} has had no ACK for {int(age // 60)} min. "
                         f"Builder: run `lifecycle.py receive --card {card}` and then `lifecycle.py resume`.")
    for i, tmp in enumerate(sorted(d.glob("handoff_*.json.tmp"))):
        if i >= MAX_FILES:
            break
        card = tmp.name.split("_", 1)[1].split(".", 1)[0]
        age = now - tmp.stat().st_mtime
        if not (d / f"handoff_{card}.done").exists() and age > thr:
            flags.append(f"STALLED: handoff card {card} was started {int(age // 60)} min ago but never finished "
                         f"(.tmp without .done). The DM for card {card} should rerun `handoff.py write --card {card}`.")
    return flags


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--root"); ap.add_argument("--threshold-min", type=float); ap.add_argument("--now", type=float)
    a = ap.parse_args(argv)
    flags = scan(campaign_root(a.root), a.threshold_min, a.now)
    for f in flags:
        print(f)
    return 10 if flags else 0


if __name__ == "__main__":
    sys.exit(main())
~~~~~~

