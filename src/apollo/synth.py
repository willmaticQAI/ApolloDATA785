"""SYNTHETIC football play generator for testing the play-level engine at realistic scale. NOTHING here is real game data.

Teams run named playbooks (offense: Spread, West Coast, Air Raid; defense: 4-3, 3-4, 4-2-5). Each play is simulated from a small
set of planted effects (GROUND_TRUTH below), so we know what the analytics *should* find and can test whether the engine recovers it.
Players are not modelled (no names). Formation vocabularies follow standard football usage (trips, empty, 2x2, I-form, pro set;
Mesh / Four Verticals / Y-Cross for Air Raid; fronts 4-3 / 3-4 / 4-2-5; Cover 0-4). They are not copies of any team's real playbook.
"""
from __future__ import annotations

import random
from typing import Any, Dict, List, Optional, Tuple

# ---- playbooks: formations (name, personnel, shotgun?) with weights; run/pass concepts; tendencies
OFFENSES: Dict[str, Dict[str, Any]] = {
    "Spread": {"pass_rate": 0.52, "shotgun": 0.85,
               "formations": [("2x2 Spread", "11", 0.30), ("Trips Right", "11", 0.14), ("Trips Left", "11", 0.12), ("3x1 Spread", "11", 0.10), ("Empty", "10", 0.07),
                              ("Pistol 2x2", "11", 0.12), ("Ace 2x2", "12", 0.15)],
               "runs": [("Inside Zone", 0.30), ("Outside Zone", 0.15), ("Read Option", 0.22), ("QB Draw", 0.08), ("Jet Sweep", 0.10), ("Power", 0.15)],
               "passes": [("Stick", 0.14), ("Slant-Flat", 0.14), ("Smash", 0.12), ("Snag", 0.10), ("Mesh", 0.08), ("RPO Bubble", 0.14), ("Four Verticals", 0.06), ("Screen", 0.10), ("Play Action Post", 0.12)]},
    "Air Raid": {"pass_rate": 0.70, "shotgun": 0.97,
                 "formations": [("Trips Right", "10", 0.18), ("Trips Left", "10", 0.14), ("2x2 Doubles", "10", 0.26), ("Empty", "10", 0.14), ("Bunch Right", "11", 0.10), ("3x1 Spread", "11", 0.18)],
                 "runs": [("Inside Zone", 0.40), ("Draw", 0.30), ("Jet Sweep", 0.15), ("Counter", 0.15)],
                 "passes": [("Mesh", 0.20), ("Four Verticals", 0.14), ("Y-Cross", 0.16), ("Shallow Cross", 0.14), ("All Hitches", 0.12), ("Stick", 0.10), ("Screen", 0.07), ("Deep Post", 0.07)]},
    "West Coast": {"pass_rate": 0.50, "shotgun": 0.35,
                   "formations": [("I-Formation", "21", 0.18), ("Pro Set", "21", 0.12), ("Ace Slot", "12", 0.20), ("2x2 Slot", "11", 0.28), ("Trips Right", "11", 0.10), ("Singleback Wing", "12", 0.12)],
                   "runs": [("Outside Zone", 0.30), ("Power", 0.28), ("Counter", 0.14), ("Inside Zone", 0.28)],
                   "passes": [("Slant", 0.18), ("Curl-Flat", 0.16), ("Drive", 0.12), ("Texas", 0.10), ("Stick", 0.12), ("Flat-Hitch", 0.12), ("Bootleg", 0.10), ("Deep Cross", 0.10)]},
}
DEFENSES: Dict[str, Dict[str, Any]] = {
    "4-3": {"blitz": 0.22, "fronts": [("4-3 Over", 0.55), ("4-3 Under", 0.45)], "coverages": [("Cover 3", 0.42), ("Cover 1", 0.20), ("Cover 2", 0.20), ("Cover 4", 0.14), ("Cover 0", 0.04)]},
    "3-4": {"blitz": 0.34, "fronts": [("3-4 Okie", 0.55), ("3-4 Odd", 0.45)], "coverages": [("Cover 3", 0.36), ("Cover 1", 0.24), ("Cover 2", 0.12), ("Cover 4", 0.14), ("Cover 0", 0.14)]},
    "4-2-5": {"blitz": 0.20, "fronts": [("4-2-5 Base", 0.6), ("4-2-5 Over", 0.4)], "coverages": [("Cover 3", 0.30), ("Cover 4", 0.30), ("Cover 2", 0.18), ("Cover 1", 0.16), ("Cover 0", 0.06)]},
}

# ---- planted effects (percentage-point changes in pass-success probability unless noted). Used to test that the engine can recover them.
GROUND_TRUTH = {
    "base_pass_success": 0.46, "base_run_success": 0.44,
    "blitz_pass_success_delta": -0.07, "blitz_explosive_pass_delta": +0.05, "blitz_run_success_delta": +0.04,
    "empty_pass_success_delta": +0.03, "four_deep_coverage_vs_vertical_delta": -0.06, "cover0_vs_mesh_delta": -0.09, "cover3_vs_mesh_delta": +0.05,
    "425_run_success_delta": -0.03, "425_pass_success_delta": -0.02, "34_run_success_delta": +0.03,
    "third_long_pass_success_delta": -0.12,
}


def _pick(rng: random.Random, items: List[Tuple]) -> Tuple:
    r, acc = rng.random() * sum(i[-1] for i in items), 0.0
    for it in items:
        acc += it[-1]
        if r <= acc:
            return it
    return items[-1]


def _success_prob(ptype: str, formation: str, concept: str, front: str, cov: str, blitz: int, down: int, dist: int, defense: str) -> float:
    G = GROUND_TRUTH
    p = G["base_pass_success"] if ptype == "pass" else G["base_run_success"]
    if blitz:
        p += G["blitz_pass_success_delta"] if ptype == "pass" else G["blitz_run_success_delta"]
    if ptype == "pass":
        if formation == "Empty":
            p += G["empty_pass_success_delta"]
        if concept in ("Four Verticals", "Deep Post") and cov in ("Cover 4", "Cover 2"):
            p += G["four_deep_coverage_vs_vertical_delta"]
        if concept == "Mesh":
            p += G["cover0_vs_mesh_delta"] if cov == "Cover 0" else (G["cover3_vs_mesh_delta"] if cov == "Cover 3" else 0)
        if defense == "4-2-5":
            p += G["425_pass_success_delta"]
        if down == 3 and dist >= 8:
            p += G["third_long_pass_success_delta"]
    else:
        if defense == "4-2-5":
            p += G["425_run_success_delta"]
        if defense == "3-4":
            p += G["34_run_success_delta"]
    return min(max(p, 0.05), 0.9)


def _yards(rng: random.Random, ptype: str, success: bool, explosive_boost: float, dist: int, down: int) -> int:
    if ptype == "pass":
        if rng.random() < 0.06:  # sack
            return -rng.randint(3, 9)
        if not success:
            return 0 if rng.random() < 0.55 else rng.randint(1, max(2, int(dist * 0.45)))
        return int(min(60, max(dist * (0.7 if down < 3 else 1.0), rng.gammavariate(2.2, 5.0)) + (rng.randint(15, 40) if rng.random() < 0.10 + explosive_boost else 0)))
    if not success:
        return rng.randint(-3, max(1, int(dist * 0.4)))
    return int(min(40, max(dist * (0.55 if down == 1 else 0.75 if down == 2 else 1.0), rng.gammavariate(2.0, 3.0)) + (rng.randint(10, 30) if rng.random() < 0.06 else 0)))


def simulate_sequence(rng: random.Random, offense: str, defense: str, n_plays: int, ours_offense: int, game_id: str, date: str, opponent: str,
                      dataset: str, team_short: str) -> List[Dict[str, Any]]:
    """n_plays scrimmage plays by `offense` against `defense`, with punts/field goals/kickoffs between drives. All rows are marked synthetic."""
    O, D = OFFENSES[offense], DEFENSES[defense]
    rows: List[Dict[str, Any]] = []
    scrim = 0
    ytg, down, dist = 75, 1, 10
    while scrim < n_plays:
        form, pers, _ = _pick(rng, O["formations"])
        passing = rng.random() < min(0.95, O["pass_rate"] + (0.22 if (down >= 3 and dist >= 7) else -0.12 if dist <= 3 else 0.0) + (0.05 if form == "Empty" else 0))
        if form == "Empty":
            passing = rng.random() < 0.93
        ptype = "pass" if passing else "run"
        concept = _pick(rng, O["passes"] if passing else O["runs"])[0]
        front = _pick(rng, D["fronts"])[0]
        cov = _pick(rng, D["coverages"])[0]
        blitz = int(rng.random() < min(0.6, D["blitz"] + (0.10 if (down == 3 and dist >= 5) else 0.0)))
        rushers = 4 + (rng.randint(1, 3) if blitz else 0) if defense != "3-4" else 3 + (rng.randint(1, 3) if blitz else 0)
        p = _success_prob(ptype, form, concept, front, cov, blitz, down, dist, defense)
        success_roll = rng.random() < p
        boost = GROUND_TRUTH["blitz_explosive_pass_delta"] if (blitz and passing) else 0.0
        yds = _yards(rng, ptype, success_roll, boost, dist, down)
        result, turnover, td = "gain" if yds > 0 else ("incomplete" if (passing and yds == 0) else "no_gain" if yds == 0 else "loss"), 0, 0
        if passing and yds < 0:
            result, ptype_row = "sack", "sack"
        else:
            ptype_row = ptype
        if passing and rng.random() < 0.022:
            result, yds, turnover = "interception", 0, 1
        if yds >= ytg:
            yds, td, result = ytg, 1, "touchdown"
        suc = plays_success(down, dist, yds, td, turnover)
        rows.append({"dataset": dataset, "game_id": game_id, "date": date, "opponent": opponent, "odk": "O" if ours_offense else "D", "quarter": min(4, 1 + scrim * 4 // n_plays),
                     "down": down, "distance": dist, "yard_line": ytg, "play_type": ptype_row, "off_formation": form, "personnel": pers, "off_play": concept,
                     "shotgun": "Y" if rng.random() < O["shotgun"] else "N", "no_huddle": "Y" if rng.random() < 0.18 else "N", "def_front": front, "coverage": cov,
                     "blitz": "Y" if blitz else "N", "rushers": rushers, "yards": yds, "result": result,
                     "notes": f"SYNTHETIC | {team_short} {'offense' if ours_offense else 'defense'} | {offense} vs {defense}"})
        scrim += 1
        # advance the drive
        ytg -= yds
        if td or turnover:
            ytg, down, dist = 75, 1, 10
            continue
        if yds >= dist:
            down, dist = 1, 10 if ytg > 10 else max(1, ytg)
        else:
            down, dist = down + 1, dist - yds if yds > 0 else dist - yds
            if down > 4:
                ytg, down, dist = 100 - rng.randint(20, 45), 1, 10  # turnover on downs / punt
                continue
        if down == 4 and scrim < n_plays:
            if ytg <= 35:
                rows.append({"dataset": dataset, "game_id": game_id, "date": date, "opponent": opponent, "odk": "K", "quarter": rows[-1]["quarter"], "down": 4, "distance": dist,
                             "yard_line": ytg, "play_type": "kick", "yards": 0, "result": "field goal attempt", "notes": "SYNTHETIC"})
                ytg, down, dist = 75, 1, 10
            elif dist > 2 and ytg > 45:
                rows.append({"dataset": dataset, "game_id": game_id, "date": date, "opponent": opponent, "odk": "K", "quarter": rows[-1]["quarter"], "down": 4, "distance": dist,
                             "yard_line": ytg, "play_type": "kick", "yards": 0, "result": "punt", "notes": "SYNTHETIC"})
                ytg, down, dist = 100 - rng.randint(25, 45), 1, 10
    return rows


def plays_success(down, dist, yds, td, to):
    from .plays import is_success
    return is_success(down, dist, yds, td, to)
