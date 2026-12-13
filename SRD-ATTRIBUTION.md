# SRD 5.1 attribution

This work includes material taken from the System Reference Document 5.1 ("SRD 5.1") by Wizards of the Coast LLC and available at https://dnd.wizards.com/resources/systems-reference-document. The SRD 5.1 is licensed under the Creative Commons Attribution 4.0 International License available at https://creativecommons.org/licenses/by/4.0/legalcode.

## What in this repository comes from the SRD 5.1

- Monster names and stat lines in `scripts/srd_data.py` and the sample campaign in `content/`.
- Rules terms and numbers: spells, class features, subclasses (Champion, Thief, Life, Evocation), armor, weapons, skills and the experience value of each challenge rating, used by the sheet builder and fight checker (`scripts/party_build.py`, `scripts/srd_data.py`, `scripts/difficulty.py`).

The encounter-difficulty thresholds the fight checker uses are plain game arithmetic from the 5e 2014 rules; no rulebook text is included.

Campaign Builder itself (scripts, rule files, tests and documentation) is a separate work under the MIT license in `LICENSE`. It is an unofficial fan tool and is not affiliated with or endorsed by Wizards of the Coast. "D&D" and "Dungeons & Dragons" are trademarks of Wizards of the Coast.
