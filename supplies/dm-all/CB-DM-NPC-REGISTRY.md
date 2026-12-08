# CB-DM-NPC-REGISTRY

Audience: dm-all · Version: 0.2.2
Purpose: Read whenever a named NPC appears. Names, genders, pronouns and stats are fixed in the registry.

- Before narrating an NPC, look them up with `campaign.py get npcs` (read-only): confirm name, pronouns, role, alive, and the latest stance.
- Gender, pronouns and stat block are fixed at creation. Register a new NPC the moment they get a name: `campaign.py npc-add NPC-0NN "Name" --pronouns she/her --role ...`. The script runs `name_check` and refuses duplicate or confusable uncommon names.
- When the player refers to an NPC by title alone ("the warden"), resolve it to the NPC in the scene, the one talking, or the one just mentioned. Ask only if it's unclear. A title never implies a gender.
- `npc-meet ID` changes state: run it only on a turn where the player acts toward that NPC, never on a question turn. Naming an NPC from the registry in an answer needs no npc-meet.
- Record stance changes with `campaign.py npc-update ID --stance "..."`.
