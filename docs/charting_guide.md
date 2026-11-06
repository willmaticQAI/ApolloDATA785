# Charting guide: what to record, and how to upload it

APOLLO's play engine (`src/apollo/plays.py`) turns play-level data into situational success rates with sample sizes and uncertainty.
Public pages give situation and result only. **Formation, defensive front, coverage and blitz must be charted** (from film, Hudl or similar) and uploaded.
Templates (headers only): `data/plays/templates/football_play_chart.csv` and `lacrosse_shot_chart.csv`.
Example files with fabricated rows, for testing only: `*_SYNTHETIC.csv`.

Uploaded data stays on the local machine in `data/plays/plays.db`. Each upload is its own `dataset`, so one team's data is never mixed into another's.
Do not commit uploaded data to a shared repository.

## Football: one row per scrimmage play
| Column | Required | Meaning / allowed values |
|---|---|---|
| game_id, date, opponent | no (recommended) | Lets you separate games; used for the "how much data" curve |
| odk | no | `O` our offense, `D` our defense (opponent's offense), `K` kicking. Blank = our offense |
| quarter, clock | no | Quarter 1-4 (5 = OT); clock as mm:ss |
| **down** | **yes** | 1-4 |
| **distance** | **yes** | Yards to go for a first down |
| yard_line | no | Yards to the opponent's goal line (1-99) |
| play_type | no | run, pass, sack, penalty, kick (run/rush/pass/screen/RPO/play action are understood) |
| off_formation | no | Your own vocabulary, used consistently: Ace, Trips right, 2x2, Empty, I-form |
| personnel | no | 11, 12, 21, ... |
| off_play | no | Play concept: Inside zone, Curl, Draw |
| shotgun, no_huddle | no | Y/N |
| def_front | no | 4-3, 3-4, Nickel, Dime, 46 ("34" and "3 4" are normalized to 3-4) |
| coverage | no | Cover 0/1/2/3/4, man, zone... one consistent vocabulary |
| blitz | no | Y/N (extra rushers beyond the standard front) |
| rushers | no | Number of pass rushers |
| **yards** | **yes** | Yards gained (negative for a loss; 0 for incomplete) |
| result | no | gain, incomplete, touchdown, interception, fumble lost, sack... |

Header names do not have to match exactly: `DN`, `DIST`, `GN/LS`, `YARD LN`, `OFF FORM`, `DEF FRONT`, `ODK` and similar are recognized (see `ALIASES` in `plays.py`; add to it for a new export format).
Rows with a missing or impossible down, distance or yards are rejected and counted in the upload report, never silently dropped.

**Success** (standard): gain at least 50% of the yards needed on 1st down, 70% on 2nd, 100% on 3rd/4th; turnovers are failures, touchdowns successes.
**Explosive**: 10+ yards on a run, 20+ on a pass.

## Lacrosse: one row per shot
| Column | Required | Meaning |
|---|---|---|
| **outcome** | **yes** | goal, save, wide, high, blocked, post |
| team, opponent, shooter, assist, goalie | no | Names |
| period, clock | no | |
| situation | no | even, man-up, man-down |
| shot_type | no | Overhand, sidearm, underhand, bounce, quick stick |
| location | no | Your own zone labels (e.g. left wing, crease, X) |

Reported: shooting % (goals / shots), on-goal % ((goals + saves) / shots), save % (saves / on-goal shots), each with a 90% interval and a confidence label.
Public pages give shooter, outcome, assist, goalie, period and clock; man-up/even, shot type and location are not in them and need charting.

## Using it
```
python -m apollo.plays_cli build-public                                  # parse the public play-by-play already downloaded
python -m apollo.plays_cli ingest --sport football --file chart.csv --dataset staff_2025 --ours UNC
python -m apollo.plays_cli query --dataset staff_2025 --down 3 --dist 4-7 --group-by def_front,blitz
python -m apollo.plays_cli shots --dataset unc_public --team UNC --group-by shooter
python -m apollo.plays_cli curve --down 3 --dist 4-7                     # how uncertainty shrinks as games are added
```

## How to read the output
- `n` is the number of plays in that slice. Under 20 is "very low" confidence; treat it as an anecdote.
- `success_rate` is the raw rate; `shrunk_rate` pulls small slices toward the overall rate so they do not look extreme.
- `ci90` is a 90% interval. If two slices' intervals overlap heavily, the data does not show a real difference.
- Every extra filter (down x distance x formation x front x blitz) splits the data further. A situation like "3rd and 4-7, trips, 3-4, blitz" needs hundreds of games to fill.
