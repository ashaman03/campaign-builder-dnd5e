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
