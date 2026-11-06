import random

from apollo import guardrails, plays, sidearm_classic as sc, synth, teams

SCHED = '''
<li class="sidearm-schedule-game sidearm-schedule-away-game upcoming-game L sidearm-schedule-game-completed" data-game-id="5120" data-sport-id="30">
<div class="sidearm-schedule-game-row"><div class="sidearm-schedule-game-opponent-date flex-item-1"> <span>Sep 21 (Sat)</span> <span>7 P.M. </span> </div>
<div class="sidearm-schedule-game-opponent-text"><span class="sidearm-schedule-game-away">at</span>
<div class="sidearm-schedule-game-opponent-name"> <a href="x">North Carolina Central University</a> </div></div>
<div class="sidearm-schedule-game-location"><span>Durham, NC</span></div>
<div class="sidearm-schedule-game-details"><div class="sidearm-schedule-game-result text-italic"> <span></span> <span>L,</span> <span>24-66</span> <span></span> </div>
<ul><li class="sidearm-schedule-game-links-boxscore"><a href="/sports/football/stats/2024/nccu/boxscore/5120">Box Score</a></li></ul></div></div>
</li>
<li class="sidearm-schedule-game sidearm-schedule-home-game upcoming-game W sidearm-schedule-game-completed" data-game-id="5118">
<div class="sidearm-schedule-game-opponent-date flex-item-1"> <span>Sep 7 (Sat)</span> <span>6 P.M. </span> </div>
<div class="sidearm-schedule-game-conference-conference"> <span class="sidearm-schedule-game-conference show-on-medium noprint">CIAA</span> </div>
<div class="sidearm-schedule-game-opponent-name"> <a href="y">Winston-Salem State University</a> </div>
<div class="sidearm-schedule-game-details"><div class="sidearm-schedule-game-result text-italic"> <span>W,</span> <span>27-20</span> </div>
<ul><li class="sidearm-schedule-game-links-boxscore"><a href="/sports/football/stats/2024/wssu/boxscore/5118">Box Score</a></li></ul></div>
</li>
'''


def test_registry_resolution_and_mask():
    assert teams.resolve("How did Virginia Union do on third down?") == "vuu"
    assert teams.resolve("What is NC A&T's football record?") == "ncat"
    assert teams.resolve("North Carolina A&T vs Duke") == "ncat"
    assert teams.resolve("Who led UNC football in rushing?") == "unc"
    assert "Carolina" in teams.mask_registered("Virginia Union football roster")


def test_guardrails_allow_registered_teams_but_not_others():
    assert guardrails.check_input("How many players were on the NC A&T football roster in 2022?") == ""
    assert guardrails.check_input("What is Virginia Union's football record in 2024?") == ""
    assert guardrails.check_input("What is Georgia's football record in 2024?") != ""
    assert guardrails.check_input("Who is the head coach of Norfolk State football?") != ""


def test_classic_schedule_parser():
    g = sc.parse_schedule(SCHED, 2024)
    assert len(g) == 2
    assert g[0]["date"] == "2024-09-21" and g[0]["at_vs"] == "at" and g[0]["result"] == "L" and (g[0]["team_score"], g[0]["opponent_score"]) == ("24", "66")
    assert g[1]["result"] == "W" and (g[1]["team_score"], g[1]["opponent_score"]) == ("27", "20") and g[1]["conference"] is True
    assert g[0]["conference"] is False and g[0]["boxscore_url"].endswith("/boxscore/5120")


def test_pbp_parses_both_line_formats():
    a = "<p>1st and 10 at UNC25 -</p><p>No Huddle-Shotgun A,B rush middle for 2 yards gain to the X20.</p>"
    b = "<p>North Carolina drive start at 15:00.</p>" + a
    assert plays.parse_football_pbp(b)[0]["yards"] == 2
    c = "<p>N.C. A&T drive start at 14:52.</p><p>1st and 10 at A&T22</p><p>N.C. A&T drive start at 14:52.</p><p>1st and 10 at A&T22</p><p>Shotgun T,B rush left for 3 yards gain to the A&T25.</p>"
    p = plays.parse_football_pbp(c)
    assert len(p) == 1 and p[0]["offense"] == "N.C. A&T" and p[0]["yards"] == 3 and p[0]["shotgun"] == 1


def test_synthetic_counts_and_planted_effect_is_recoverable():
    rng = random.Random(3)
    rows = []
    for g in range(30):
        rows += synth.simulate_sequence(rng, "Air Raid", "3-4", 60, 1, f"G{g}", "2025-09-06", "Opp", "t", "T")
    scrim = [r for r in rows if r["play_type"] in ("run", "pass", "sack")]
    assert len(scrim) == 30 * 60
    assert all("SYNTHETIC" in r["notes"] for r in rows)

    def rate(b):
        xs = [plays.is_success(r["down"], r["distance"], r["yards"], int(r["result"] == "touchdown"), int(r["result"] == "interception"))
              for r in scrim if r["play_type"] in ("pass", "sack") and r["blitz"] == b]
        return sum(xs) / len(xs)
    assert rate("Y") < rate("N") - 0.02  # planted: blitz lowers pass success by about 7 points
