#!/usr/bin/env python3
"""Rough Monte Carlo of FIGHT_01_A (level 5 party of 4 that charges: build-only sanity check, not shipped to the builder's home).
Run: python3 sim_fight_01.py   (4000 runs per row, fixed seed). NOT a rules engine: positions are three zones (LANE, FRONT, UP).
"party wiped" = all four are down or dead when the fight ends; "someone died" = a downed character is hit twice more (melee hits on a
downed target are crits, 2 failed death saves each) with no healer standing. Cassian uses Healing Word on a downed ally when he can.
All creature numbers are the SRD 5.1 values typed from memory (UNVERIFIED). Party tactics are deliberately generous to the party
(Fireball hits every wolf in the lane/front zones, Sculpt Spells keeps allies safe, sneak attack always lands)."""
import random, statistics, sys, json

D = lambda n, s: sum(random.randint(1, s) for _ in range(n))
MON = {  # name: hp, ac, dex_save, attack bonus, (dice n, sides, mod), speed note, init mod
    "Wolf": dict(hp=11, ac=13, dex=2, atk=4, dmg=(2, 4, 2), init=2),
    "Dire Wolf": dict(hp=37, ac=14, dex=2, atk=5, dmg=(2, 6, 3), init=2),
    "Alpha": dict(hp=37, ac=14, dex=2, atk=5, dmg=(2, 6, 3), init=2),
    "Winter Wolf": dict(hp=75, ac=13, dex=1, atk=6, dmg=(2, 6, 4), init=1),
}
PARTY = {  # unarmoured (asleep) and armoured AC
    "Bram": dict(hp=44, ac_off=11, ac_on=18, init=1), "Nessa": dict(hp=33, ac_off=15, ac_on=16, init=5),
    "Cassian": dict(hp=38, ac_off=10, ac_on=18, init=0), "Ivo": dict(hp=27, ac_off=12, ac_on=12, init=2)}


def adv(mod):
    return max(random.randint(1, 20), random.randint(1, 20)) + mod


def sim(design, armoured=False, party_plan="charge"):
    # design: list of waves: (round_arrives, zone, [names]) ; alpha_no_flee, flee rule
    wolves = []
    for rnd, zone, names in design["waves"]:
        for n in names:
            m = MON[n]
            wolves.append(dict(name=n, hp=m["hp"], ac=m["ac"], zone="OUT", arrive=rnd, goal=zone, alpha=(n == "Alpha"),
                               breath=True, fled=False))
    P = {k: dict(hp=v["hp"], max=v["hp"], ac=v["ac_on"] if armoured else v["ac_off"], zone="UP" if k in ("Ivo", "Nessa") else "FRONT",
                 down=False, hits_at_zero=0, dead=False) for k, v in PARTY.items()}
    if party_plan == "charge":
        # Nessa shoots from the window, Ivo fireballs from the window; Bram and Cassian go out the front door
        pass
    slots = {"ivo3": 2, "ivo2": 3, "cas1": 4, "cas2": 3, "cas3": 1}
    state = dict(sg=False, sg_conc=False)  # spirit guardians
    init = [(random.randint(1, 20) + v["init"], k) for k, v in PARTY.items()]
    wi = [(random.randint(1, 20) + MON[w["name"]]["init"], i) for i, w in enumerate(wolves)]
    order = sorted([("P", k, s) for s, k in init] + [("W", i, s) for s, i in wi], key=lambda x: -x[2])
    alive = lambda: [w for w in wolves if w["hp"] > 0 and not w["fled"]]
    ranged_ok = lambda: any(w["zone"] != "OUT" for w in wolves if w["hp"] > 0 and not w["fled"])
    rounds, breath_used = 0, 0
    pack_broken = False
    while rounds < 12:
        rounds += 1
        # arrivals at start of round
        for w in wolves:
            if w["hp"] > 0 and w["zone"] == "OUT" and w["arrive"] <= rounds:
                w["zone"] = w["goal"]
        for kind, who, _ in order:
            if not alive() or all(p["down"] or p["dead"] for p in P.values()):
                break
            if kind == "P":
                p = P[who]
                if p["down"] or p["dead"]:
                    continue
                tgt = [w for w in alive() if w["zone"] != "OUT"]
                if who == "Ivo":
                    cluster = [w for w in tgt if w["zone"] in ("FRONT", "LANE")]
                    if slots["ivo3"] and len(cluster) >= 3:
                        slots["ivo3"] -= 1
                        for w in cluster:
                            dmg = D(8, 6); save = random.randint(1, 20) + MON[w["name"]]["dex"] >= 16
                            w["hp"] -= dmg // 2 if save else dmg
                    elif tgt:
                        w = random.choice(tgt)
                        if slots["ivo2"]:
                            slots["ivo2"] -= 1
                            for _r in range(3):
                                if random.randint(1, 20) + 8 >= w["ac"]:
                                    w["hp"] -= D(2, 6)
                        else:
                            if random.randint(1, 20) + 8 >= w["ac"]:
                                w["hp"] -= D(2, 10) if random.random() < .5 else D(1, 10)
                elif who == "Cassian":
                    downed = [k for k, q in P.items() if q["down"] and not q["dead"]]
                    if downed and slots["cas1"]:  # Healing Word bonus action
                        slots["cas1"] -= 1; q = P[downed[0]]; q["hp"] = D(1, 4) + 4 + 3; q["down"] = False; q["hits_at_zero"] = 0
                    if not state["sg"] and slots["cas3"] and tgt:
                        slots["cas3"] -= 1; state["sg"] = True
                    elif tgt:
                        w = random.choice(tgt)
                        if random.randint(1, 20) + w["ac"] * 0 >= 0:  # Sacred Flame 2d8 WIS DC15 (cantrip, lvl5)
                            if random.randint(1, 20) + 1 < 15:
                                w["hp"] -= D(2, 8)
                elif who == "Bram":
                    tg = [w for w in tgt if w["zone"] in ("FRONT",)]
                    if not tg and tgt:
                        tg = tgt
                    for _ in range(2):
                        tg = [w for w in tg if w["hp"] > 0]
                        if not tg:
                            break
                        w = tg[0]
                        r = random.randint(1, 20)
                        if r >= 19 or (r != 1 and r + 7 >= w["ac"]):
                            dice = 2 if r >= 19 else 1
                            w["hp"] -= D(dice, 8) + 6
                elif who == "Nessa":
                    tg = [w for w in tgt]
                    if tg:
                        w = random.choice(tg)
                        r = random.randint(1, 20)
                        if r == 20 or (r != 1 and r + 8 >= w["ac"]):
                            c = 2 if r == 20 else 1
                            w["hp"] -= D(c, 6) + 5 + D(c * 3, 6)
            else:
                w = wolves[who]
                if w["hp"] <= 0 or w["fled"] or w["zone"] == "OUT":
                    continue
                # Spirit Guardians: wolves starting turn in FRONT zone take 3d8 (WIS DC 15; wolves wis +1)
                if state["sg"] and w["zone"] == "FRONT":
                    dmg = D(3, 8); w["hp"] -= dmg // 2 if random.randint(1, 20) + 1 >= 15 else dmg
                    if w["hp"] <= 0:
                        continue
                # flee/morale
                if design["flee"] == "old":
                    n_alive = len([x for x in wolves if x["hp"] > 0 and not x["fled"]])
                    if w["name"] == "Dire Wolf" and w["hp"] <= 10:
                        w["fled"] = True; continue
                    if w["name"] == "Wolf" and n_alive <= len(wolves) / 2:
                        w["fled"] = True; continue
                elif design["flee"] == "alpha":
                    if pack_broken:
                        w["fled"] = True; continue
                # move to goal zone this round if lane
                if w["zone"] == "LANE":
                    w["zone"] = "FRONT"
                # pick target in zone
                zone = w["zone"]
                cands = [k for k, p in P.items() if p["zone"] == zone and not p["dead"]]
                if not cands:  # reach other zone: front -> up the stairs after one round ; up-> front
                    other = [k for k, p in P.items() if not p["dead"]]
                    if w["goal"] == "UP" or random.random() < .5:
                        if w.get("moved"):
                            cands = [k for k in other]
                        else:
                            w["moved"] = True; continue
                    else:
                        cands = other
                live = [k for k in cands if not P[k]["down"]]
                pool = live or cands
                k = min(pool, key=lambda x: P[x]["ac"] + random.random() * 3) if random.random() < .5 else random.choice(pool)
                p = P[k]
                helpers = [x for x in alive() if x is not w and x["zone"] == w["zone"]]
                m = MON[w["name"]]
                # winter wolf breath
                if w["name"] == "Winter Wolf" and (w["breath"] or random.random() < 1 / 3):
                    w["breath"] = False
                    hit = [q for q in P.values() if q["zone"] == p["zone"] and not q["dead"]][:2]
                    for q in hit:
                        dmg = D(4, 8); dex = {"Bram": 1, "Nessa": 5, "Cassian": 0, "Ivo": 2}[[kk for kk, vv in P.items() if vv is q][0]]
                        if random.randint(1, 20) + dex >= 12:
                            dmg //= 2
                        apply(q, dmg, state, P)
                    continue
                r = adv(m["atk"]) if helpers else random.randint(1, 20) + m["atk"]
                nat = r - m["atk"]
                if (p["down"]):
                    crit = True; r = 99
                if r >= p["ac"] or p["down"]:
                    n, s, mod = m["dmg"]
                    crit = p["down"] or (max(0, r - m["atk"]) >= 20)
                    dmg = D(n * (2 if crit else 1), s) + mod
                    apply(p, dmg, state, P)
        if not alive():
            break
        # alpha dead -> pack breaks (alpha rule)
        if design["flee"] == "alpha" and not any(w["alpha"] and w["hp"] > 0 for w in wolves):
            pack_broken = True
    lost = sum(v["max"] - max(0, v["hp"]) for v in P.values())
    return dict(rounds=rounds, lost_pct=100 * lost / sum(v["max"] for v in P.values()),
                any_down=any(v["down"] or v["dead"] or v.get("was_down") for v in P.values()),
                any_dead=any(v["dead"] for v in P.values()), tpk=all(v["dead"] or v["down"] for v in P.values()),
                killed=len([w for w in wolves if w["hp"] <= 0]), total=len(wolves))


def apply(p, dmg, state, P):
    if p["dead"]:
        return
    if p["down"]:
        p["hits_at_zero"] += 1
        if p["hits_at_zero"] >= 2:
            p["dead"] = True
        return
    p["hp"] -= dmg
    if p["hp"] <= 0:
        if -p["hp"] >= p["max"]:
            p["dead"] = True; return
        p["hp"] = 0; p["down"] = True; p["was_down"] = True
        if p is P["Cassian"]:
            state["sg"] = False
    elif p is P["Cassian"] and state["sg"]:
        if random.randint(1, 20) + 2 < max(10, dmg // 2):
            state["sg"] = False


DESIGNS = {
    "OLD (0.2.0): 6 Dire Wolf + 2 Wolf arrive together, flee rules": dict(waves=[(1, "FRONT", ["Dire Wolf"] * 6 + ["Wolf"] * 2)], flee="old"),
    "STAGED, same XP: 6 Dire Wolf + 2 Wolf, 3 groups, no flee until the alpha dies": dict(
        waves=[(1, "LANE", ["Dire Wolf"] * 2 + ["Wolf"] * 2), (2, "UP", ["Dire Wolf"] * 2), (3, "FRONT", ["Dire Wolf"] * 2)], flee="none"),
    "NEW (0.2.1): 7 Dire Wolf (1 alpha) + 2 Wolf, groups 4/2/3, no flee until the alpha dies": dict(
        waves=[(1, "LANE", ["Dire Wolf"] * 2 + ["Wolf"] * 2), (2, "UP", ["Dire Wolf"] * 2), (3, "FRONT", ["Dire Wolf"] * 2 + ["Alpha"])], flee="alpha"),
    "TOO HARD (rejected): 8 Dire Wolf (1 alpha) + 2 Wolf": dict(
        waves=[(1, "LANE", ["Dire Wolf"] * 2 + ["Wolf"] * 2), (2, "UP", ["Dire Wolf"] * 3), (3, "FRONT", ["Dire Wolf"] * 2 + ["Alpha"])], flee="alpha"),
    "MILDER (rejected): 6 Dire Wolf (1 alpha) + 2 Wolf, groups 4/2/2": dict(
        waves=[(1, "LANE", ["Dire Wolf"] * 2 + ["Wolf"] * 2), (2, "UP", ["Dire Wolf"] * 2), (3, "FRONT", ["Dire Wolf"] * 1 + ["Alpha"])], flee="alpha"),
}


def run(name, design, armoured, n=4000):
    random.seed(20261206)
    rs = [sim(design, armoured) for _ in range(n)]
    f = lambda k: statistics.mean(r[k] for r in rs)
    print(f"{name} [{'armoured' if armoured else 'unarmoured'}]: rounds {f('rounds'):.1f}, party HP lost {f('lost_pct'):.0f}%, "
          f"someone dropped {100*f('any_down'):.0f}%, someone died {100*f('any_dead'):.0f}%, party wiped {100*f('tpk'):.1f}%, wolves killed {f('killed'):.1f}/{rs[0]['total']}")


if __name__ == "__main__":
    for nm, d in DESIGNS.items():
        for arm in (False, True):
            run(nm, d, arm)
