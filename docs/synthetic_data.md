# Synthetic play data (testing only)

**Nothing in the `*_synthetic` datasets is real game data.** They exist because the public pages do not contain formations, defensive fronts, coverages or blitz flags,
and the play-level engine needs data at realistic scale to be built and tested. Every row's notes start with `SYNTHETIC`, the dataset source is `synthetic`, and every
chat answer that uses them begins "SYNTHETIC DATA (simulated for testing, not real games)". There are no player names in them.

## What is real and what is simulated
| Part | Virginia Union (`vuu_synthetic`) | N.C. A&T (`ncat_synthetic`) |
|---|---|---|
| Game schedule (dates, opponents, home/away) | real, from vuusports.com | real, from ncataggies.com |
| Filler games (so each season has at least 10) | synthetic CIAA-style opponents, ids start `SYN-` (one game in 2026) | same |
| Plays, formations, fronts, coverages, blitzes, yards, results | simulated | simulated |
| Final scores | **not** matched to the real scores | **not** matched |
| Team offense / defense | Spread / 4-2-5 | Air Raid / 4-3 (the 4-3 is my assumption) |

Volume per game: 60 offensive scrimmage plays and 55 defensive plays (plus punts and field-goal tries between drives).
Opponent schemes are mixed per opponent (a stable random choice): offense Spread 40% / Air Raid 35% / West Coast 25%; defense 4-3 40% / 4-2-5 35% / 3-4 25%.

## Playbooks (`src/apollo/synth.py`)
Formation and concept lists follow standard football usage; they are not copies of any team's real playbook.
- **Spread:** 2x2, trips right/left, 3x1, empty, pistol, ace; inside/outside zone, read option, QB draw, jet sweep, power; stick, slant-flat, smash, snag, mesh, RPO bubble, four verticals, screen, play-action post.
- **Air Raid:** trips, 2x2 doubles, empty, bunch, 3x1; Mesh, Four Verticals, Y-Cross, Shallow Cross, All Hitches, stick, screen, deep post; inside zone, draw, jet sweep, counter.
- **West Coast:** I-formation, pro set, ace slot, 2x2 slot, trips, singleback wing; slant, curl-flat, drive, Texas, stick, flat-hitch, bootleg, deep cross; outside zone, power, counter, inside zone.
- **Defenses:** 4-3 (over/under; blitz about 22%), 3-4 (Okie/Odd; blitz about 34%), 4-2-5 (base/over; blitz about 20%); coverages Cover 0/1/2/3/4.

## Planted effects (`GROUND_TRUTH`)
The simulator builds in known effects so we can check that the engine recovers them: blitz lowers pass success by 7 points and raises run success by 4; empty sets add 3 points of pass success;
Cover 0 hurts Mesh by 9 points and Cover 3 helps it by 5; deep coverages (Cover 2/4) hurt four-verticals by 6; the 4-2-5 lowers run success by 3 and pass success by 2; the 3-4 raises run success by 3;
third-and-long lowers pass success by 12. Recovery check (VUU synthetic): pass success 45.5% with no blitz vs 38.2% with a blitz (planted: about 7 points lower).
Real football does not necessarily behave this way; these numbers test the software, not the sport.

## Regenerating
`PYTHONPATH=src python scripts/make_synthetic_teams.py` rewrites `data/plays/synthetic/*_synthetic.csv` (Hudl-style columns, so they also exercise the upload engine) and reloads the datasets.
