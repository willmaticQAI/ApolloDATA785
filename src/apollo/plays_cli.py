"""Command line for the play-level engine.
  python -m apollo.plays_cli build-public
  python -m apollo.plays_cli ingest --sport football --file my_chart.csv --dataset staff_2025 --ours UNC
  python -m apollo.plays_cli query --dataset staff_2025 --down 3 --dist 4-7 --group-by def_front,blitz
  python -m apollo.plays_cli shots --team UNC --group-by shooter
  python -m apollo.plays_cli curve --down 3 --dist 4-7
  python -m apollo.plays_cli datasets
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path

from . import plays

ROOT = Path(__file__).resolve().parents[2]
DB = ROOT / "data" / "plays" / "plays.db"


def _fmt(rows, cols):
    if not rows:
        print("(no matching rows)")
        return
    for r in rows:
        print("  ".join(f"{c}={r[c]}" for c in cols if c in r), f"| ci90={r['ci90'][0]:.2f}-{r['ci90'][1]:.2f}" if "ci90" in r else "")


def main(argv=None):
    ap = argparse.ArgumentParser(prog="plays")
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("build-public")
    sub.add_parser("datasets")
    ing = sub.add_parser("ingest")
    ing.add_argument("--sport", choices=["football", "lacrosse"], required=True)
    ing.add_argument("--file", required=True)
    ing.add_argument("--dataset", required=True)
    ing.add_argument("--ours", default=None, help="name of the team the data belongs to")
    ing.add_argument("--lax-sport", default="lacrosse", help="mens-lacrosse or womens-lacrosse (lacrosse uploads)")
    q = sub.add_parser("query")
    q.add_argument("--dataset"); q.add_argument("--down", type=int); q.add_argument("--dist", help="e.g. 4-7 or 3")
    q.add_argument("--off-formation"); q.add_argument("--def-front"); q.add_argument("--coverage"); q.add_argument("--blitz", choices=["yes", "no"])
    q.add_argument("--ours-offense", choices=["yes", "no"]); q.add_argument("--play-type"); q.add_argument("--group-by", default="")
    s = sub.add_parser("shots")
    s.add_argument("--dataset"); s.add_argument("--team"); s.add_argument("--situation"); s.add_argument("--group-by", default="")
    c = sub.add_parser("curve")
    c.add_argument("--dataset", default="unc_public"); c.add_argument("--down", type=int); c.add_argument("--dist")
    a = ap.parse_args(argv)
    con = plays.connect(DB)
    if a.cmd == "build-public":
        rep = plays.build_public(ROOT / "data" / "unc", DB)
        rep.pop("validation", None)
        print(json.dumps(rep, indent=2))
    elif a.cmd == "datasets":
        for t, key in (("plays", "football plays"), ("shots", "lacrosse shots")):
            for r in con.execute(f"SELECT dataset, source, COUNT(*) n, COUNT(DISTINCT game_id) g FROM {t} GROUP BY dataset, source"):
                print(f"{key}: dataset={r['dataset']} source={r['source']} rows={r['n']} games={r['g']}")
    elif a.cmd == "ingest":
        fn = plays.ingest_football_csv if a.sport == "football" else plays.ingest_lacrosse_csv
        kw = {"ours": a.ours} if a.sport == "football" else {"sport": a.lax_sport}
        print(json.dumps(fn(con, a.file, a.dataset, **kw), indent=2))
    elif a.cmd == "query":
        f = {"dataset": a.dataset, "down": a.down, "off_formation": a.off_formation, "def_front": a.def_front, "coverage": a.coverage, "play_type": a.play_type}
        if a.blitz:
            f["blitz"] = int(a.blitz == "yes")
        if a.ours_offense:
            f["ours_offense"] = int(a.ours_offense == "yes")
        if a.dist:
            lo, _, hi = a.dist.partition("-")
            f["dist_min"], f["dist_max"] = int(lo), int(hi or lo)
        g = [x for x in a.group_by.split(",") if x]
        _fmt(plays.situation_stats(con, f, g), g + ["n", "success_rate", "shrunk_rate", "avg_yards", "confidence"])
    elif a.cmd == "shots":
        g = [x for x in a.group_by.split(",") if x]
        _fmt(plays.shot_stats(con, {"dataset": a.dataset, "team": a.team, "situation": a.situation}, g), g + ["shots", "goals", "shooting_pct", "on_goal_pct", "save_pct", "confidence"])
    elif a.cmd == "curve":
        f = {"dataset": a.dataset, "ours_offense": 1, "down": a.down}
        if a.dist:
            lo, _, hi = a.dist.partition("-")
            f["dist_min"], f["dist_max"] = int(lo), int(hi or lo)
        for r in plays.precision_curve(con, f, [3, 5, 10, 20, 30, 40, 60, 100]):
            print({k: round(v, 3) for k, v in r.items()})


if __name__ == "__main__":
    main()
