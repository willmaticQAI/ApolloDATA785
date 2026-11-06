import sqlite3
from pathlib import Path

from apollo import plays

T = Path(__file__).resolve().parents[1] / "data" / "plays" / "templates"


def test_success_definition():
    assert plays.is_success(1, 10, 5) == 1 and plays.is_success(1, 10, 4) == 0
    assert plays.is_success(2, 10, 7) == 1 and plays.is_success(2, 10, 6) == 0
    assert plays.is_success(3, 4, 4) == 1 and plays.is_success(3, 4, 3) == 0
    assert plays.is_success(3, 4, 0, turnover=1) == 0 and plays.is_success(3, 9, 1, touchdown=1) == 1
    assert plays.is_success(None, 4, 3) is None


def test_football_play_text_parsing():
    c = plays.classify_football("No Huddle-Shotgun Hood,Caleb rush middle for 2 yards gain to the Duke20 (Franklin,Ja'Mion).")
    assert c["play_type"] == "run" and c["yards"] == 2 and c["shotgun"] == 1 and c["no_huddle"] == 1
    c = plays.classify_football("Maye,Drake rush middle for 8 yards loss to the Duke28.")
    assert c["yards"] == -8
    c = plays.classify_football("Maye,Drake pass incomplete short right to Downs,Josh.")
    assert c["play_type"] == "pass" and c["yards"] == 0 and c["result"] == "incomplete"
    assert plays.classify_football("Burnette,Noah kickoff 65 yards to the Duke00, Touchback.")["play_type"] == "kick"


def test_ingest_and_stats(tmp_path):
    con = plays.connect(tmp_path / "t.db")
    rep = plays.ingest_football_csv(con, T / "football_example_SYNTHETIC.csv", "demo", ours="UNC")
    assert rep["accepted"] == 6 and rep["rejected"] == 0
    rows = plays.situation_stats(con, {"dataset": "demo", "ours_offense": 1}, ["blitz"])
    assert sum(r["n"] for r in rows) == 5
    rows = plays.situation_stats(con, {"dataset": "demo"}, ["def_front"])
    assert {r["def_front"] for r in rows} == {"4-3", "3-4", "Nickel"}
    # shrinkage pulls small groups toward the overall rate
    r = plays.situation_stats(con, {"dataset": "demo"}, ["def_front"])[-1]
    assert abs(r["shrunk_rate"] - r["overall_rate"]) < abs(r["success_rate"] - r["overall_rate"]) + 1e-9


def test_ingest_rejects_bad_rows(tmp_path):
    f = tmp_path / "bad.csv"
    f.write_text("DN,DIST,GN/LS,OFF FORM,DEF FRONT\n1,10,5,Ace,4-3\nx,10,5,Ace,4-3\n2,abc,3,Ace,34\n3,5,1,Trips,3 4\n")
    con = plays.connect(tmp_path / "t.db")
    rep = plays.ingest_football_csv(con, f, "bad")
    assert rep["accepted"] == 2 and rep["rejected"] == 2
    assert {r["def_front"] for r in con.execute("select distinct def_front from plays")} == {"4-3", "3-4"}


def test_missing_required_column(tmp_path):
    f = tmp_path / "x.csv"
    f.write_text("foo,bar\n1,2\n")
    try:
        plays.ingest_football_csv(plays.connect(tmp_path / "t.db"), f, "x")
    except ValueError as e:
        assert "down" in str(e)
    else:
        raise AssertionError("expected ValueError")


def test_lacrosse_ingest_and_shot_stats(tmp_path):
    con = plays.connect(tmp_path / "t.db")
    rep = plays.ingest_lacrosse_csv(con, T / "lacrosse_example_SYNTHETIC.csv", "demo")
    assert rep["accepted"] == 3
    r = plays.shot_stats(con, {"dataset": "demo"})[0]
    assert r["shots"] == 3 and r["goals"] == 1 and abs(r["on_goal_pct"] - 2 / 3) < 1e-9


def test_lacrosse_public_parser_halves_duplicate_render():
    html = ("<p>Play-by-play</p><p>1st</p><p>GOAL by NC A B, Assist by C D, goal number 1 for season.</p><p>10:00</p>"
            "<p>GOAL by NC A B, Assist by C D, goal number 1 for season.</p><p>10:00</p><p>Shot by NC E F, SAVE G H.</p><p>9:00</p><p>Shot by NC E F, SAVE G H.</p><p>9:00</p>")
    s = plays.parse_lacrosse_shots(html)
    assert [x["outcome"] for x in s] == ["goal", "save"]
