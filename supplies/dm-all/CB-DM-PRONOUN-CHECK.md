# CB-DM-PRONOUN-CHECK

Audience: dm-all · Version: 0.1.0
Purpose: Read before every narration that mentions a character. Pipe the draft through pronouns.py.

- Write the draft, then run `echo "<draft>" | pronouns.py check` (or `--file`). It compares every he/she/his/her/him with the party and NPC registries.
- Fix every mismatch before sending. For "no pronoun on file", use the name, never a guess.
- If two people of the same pronoun share a sentence and it reads ambiguous, use names.
