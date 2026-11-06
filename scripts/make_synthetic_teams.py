"""Generate SYNTHETIC play-level datasets for the added programs (Virginia Union, N.C. A&T), 2022-2026.
The schedule backbone (dates, opponents, home/away) is REAL; if a season has fewer than 10 completed games, synthetic CIAA-style opponents fill the gap
(game ids start with SYN-). Everything on the play side is simulated (see src/apollo/synth.py). Per game: 60 team offensive plays and 55 defensive plays.
Writes data/plays/synthetic/<team>_synthetic.csv (Hudl-style columns), ingests it as dataset <team>_synthetic with source 'synthetic',
and writes data/plays/synthetic/GROUND_TRUTH.json. Usage: PYTHONPATH=src python scripts/make_synthetic_teams.py"""
import csv, datetime, hashlib, json, random
from pathlib import Path
from apollo import plays, synth

ROOT = Path(__file__).resolve().parents[1]
TEAMS = json.loads((ROOT / "data/teams/teams.json").read_text())
CIAA_FILL = ["Bowie State", "Elizabeth City State", "Fayetteville State", "Johnson C. Smith", "Livingstone", "Shaw", "Virginia State", "Winston-Salem State",
             "Lincoln (PA)", "Claflin", "Saint Augustine's"]
OPP_OFF = [("Spread", 0.40), ("West Coast", 0.25), ("Air Raid", 0.35)]
OPP_DEF = [("4-3", 0.40), ("3-4", 0.25), ("4-2-5", 0.35)]
COLS = ["dataset", "game_id", "date", "opponent", "odk", "quarter", "down", "distance", "yard_line", "play_type", "off_formation", "personnel", "off_play", "shotgun",
        "no_huddle", "def_front", "coverage", "blitz", "rushers", "yards", "result", "notes"]


def pick_scheme(opp: str, kind: str, table):
    r = random.Random(int(hashlib.md5((opp + kind).encode()).hexdigest(), 16) % (2 ** 32)).random()
    acc = 0
    for name, w in table:
        acc += w
        if r <= acc:
            return name
    return table[-1][0]


for key in ("vuu", "ncat"):
    t = TEAMS[key]
    d = ROOT / t["data_dir"]
    rng = random.Random(abs(hash(key)) % 1000 + 7 if False else (11 if key == "vuu" else 29))
    rows, summary = [], {}
    for season in range(2022, 2027):
        f = d / f"football_{season}_schedule.json"
        games = [g for g in (json.loads(f.read_text()) if f.exists() else []) if g.get("result") and not (2 <= int(g["date"][5:7]) <= 7)]
        real_n = len(games)
        spec = [(g["date"], g["opponent"], str(g["id"]), False) for g in games]
        used = {g["opponent"] for g in games}
        pool = [o for o in CIAA_FILL if o not in used]
        rng.shuffle(pool)
        k = 0
        d0 = datetime.date(season, 9, 4)
        while len(spec) < 10 and pool:
            dt = (d0 + datetime.timedelta(days=7 * (len(spec) + 1))).isoformat()
            spec.append((dt, pool.pop(), f"SYN-{key}-{season}-{k}", True)); k += 1
        for date, opp, gid, filler in sorted(spec):
            my_off, my_def = t["playbook"]["offense"], t["playbook"]["defense"]
            rows += synth.simulate_sequence(rng, my_off, pick_scheme(opp, "def", OPP_DEF), 60, 1, gid, date, opp, t["synthetic_dataset"], t["short"])
            rows += synth.simulate_sequence(rng, pick_scheme(opp, "off", OPP_OFF), my_def, 55, 0, gid, date, opp, t["synthetic_dataset"], t["short"])
        summary[season] = {"real_completed_games": real_n, "synthetic_filler_games": k, "total_games": len(spec)}
    out = ROOT / "data/plays/synthetic" / f"{key}_synthetic.csv"
    with open(out, "w", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=COLS, extrasaction="ignore")
        w.writeheader(); w.writerows(rows)
    con = plays.connect(ROOT / "data/plays/plays.db")
    rep = plays.ingest_football_csv(con, out, t["synthetic_dataset"], ours=t["short"], source="synthetic")
    print(key, t["playbook"], summary, {k: rep[k] for k in ("rows_read", "accepted", "rejected")})
(ROOT / "data/plays/synthetic/GROUND_TRUTH.json").write_text(json.dumps(synth.GROUND_TRUTH, indent=2))
