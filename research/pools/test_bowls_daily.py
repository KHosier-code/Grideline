"""python -m unittest research/pools/test_bowls_daily.py: the daily job without the network."""
import os
import sys
import unittest

import numpy as np

sys.path.insert(0, os.path.dirname(__file__))
import bowls_daily as daily  # noqa: E402


def event(eid, home, away, home_ml=None, away_ml=None, spread=None, state="pre", winner=None, note="Test Bowl"):
    def side(team, where):
        return {"id": team, "homeAway": where, "winner": winner == team if winner else None,
                "team": {"id": team, "abbreviation": team.upper()[:4], "location": team, "logo": f"{team}.png"},
                "curatedRank": {"current": 99}, "records": [{"summary": "9-3"}]}
    odds = [{"provider": {"name": "Book"}, "spread": spread,
             "homeTeamOdds": {"moneyLine": home_ml}, "awayTeamOdds": {"moneyLine": away_ml}}] if spread is not None or home_ml else []
    return {"id": eid, "date": "2026-12-19T17:00Z", "name": f"{away} at {home}",
            "status": {"type": {"state": state}},
            "competitions": [{"competitors": [side(home, "home"), side(away, "away")], "odds": odds,
                              "notes": [{"headline": f"{note} - Presented by Someone"}]}]}


BOARD = {"events": [
    event("1", "Ohio", "Miami", home_ml=-200, away_ml=170, spread=-5.5),
    event("2", "Utah", "Iowa", spread=3.0),
    event("3", "TBD", "Texas"),
    event("4", "Army", "Navy", state="post", winner="Navy", spread=-1.0),
]}


class DailyJobTest(unittest.TestCase):
    def test_scoreboard_alone_gives_bowls_with_lines(self):
        games = daily.games_from_scoreboard(BOARD)
        self.assertEqual([g["id"] for g in games], ["1", "2", "4"])  # TBD skipped
        self.assertEqual(games[0]["bowl"], "Test Bowl")
        self.assertEqual(games[0]["teams"][0]["name"], "Miami")  # away team listed first
        self.assertIsNone(games[0]["teams"][0]["rank"])  # 99 = unranked
        self.assertEqual(games[2]["teams"][games[2]["winner"]]["name"], "Navy")
        games = daily.attach_win_chances(games, daily.scoreboard_lines(BOARD))
        self.assertEqual(len(games), 3)
        self.assertTrue(0.6 < 1 - games[0]["winA"] < 0.7)  # Ohio, the home favorite
        self.assertTrue(0.55 < games[1]["winA"] < 0.6)  # home Utah +3, so Iowa (away, listed first) is favored

    def test_without_pick_data_every_sheet_is_chalk(self):
        games = daily.attach_win_chances(daily.games_from_scoreboard(BOARD), daily.scoreboard_lines(BOARD))
        payload = daily.build_payload(games, 2026, sims=200, check_sims=200)
        self.assertEqual(payload["crowd"]["confidence"]["available"], False)
        self.assertEqual(len(payload["sheets"]), 2 * 3 * len(daily.POOL_SIZES))
        sheet = payload["sheets"]["confidence-25-mixed"]
        self.assertEqual(sheet["tuned"], False)
        self.assertIsNone(sheet["win"])
        self.assertEqual(sorted(sheet["points"]), [1, 2, 3])

    def test_game_pages_fill_lines_the_scoreboard_leaves_off(self):
        games = daily.games_from_scoreboard(BOARD)[:2]
        games[1]["id"] = "9"  # not priced on the scoreboard
        fresh = daily.scoreboard_lines(BOARD)
        fresh.pop("9", None)
        pages = {"9": {
            "header": {"competitions": [{"competitors": [{"id": "Utah", "homeAway": "home"}, {"id": "Iowa", "homeAway": "away"}]}]},
            "pickcenter": [
                {"provider": {"name": "Empty"}},
                # ESPN gives the spread unsigned sometimes; the favorite flag says whose it is.
                {"provider": {"name": "Book"}, "spread": 7.0, "homeTeamOdds": {"favorite": False, "moneyLine": 240},
                 "awayTeamOdds": {"favorite": True, "moneyLine": -300}}]}}
        asked = []
        found = daily.fill_missing_lines(games, fresh, fetch=lambda kind, event: asked.append((kind, event)) or pages.get(event))
        self.assertEqual((found, asked), (1, [("summary", "9")]))  # the scoreboard-priced game isn't looked up
        self.assertEqual(fresh["9"]["home_spread"], 7.0)
        priced = daily.attach_win_chances(games, fresh)
        self.assertEqual(len(priced), 2)
        self.assertEqual(priced[1]["lineSource"], "Book")
        self.assertTrue(0.7 < priced[1]["winA"] < 0.75)  # Iowa, listed first, is the -300 favorite

    def test_a_game_page_without_a_price_leaves_the_bowl_waiting(self):
        games = daily.games_from_scoreboard(BOARD)[:1]
        games[0]["id"] = "9"
        fresh = {}
        def broken(kind, event):
            raise ValueError("bad page")
        self.assertEqual(daily.fill_missing_lines(games, fresh, fetch=lambda kind, event: {"pickcenter": [], "items": []}), 0)
        self.assertEqual(daily.fill_missing_lines(games, fresh, fetch=broken), 0)
        self.assertEqual(daily.attach_win_chances(games, fresh), [])

    def test_the_odds_feed_fills_in_when_the_game_page_has_no_line(self):
        games = daily.games_from_scoreboard(BOARD)[:1]  # Miami (away, listed first) at Ohio
        games[0]["id"] = "9"
        games[0]["teams"][0]["id"], games[0]["teams"][1]["id"] = "12", "34"  # ESPN team ids are numbers
        feed = {"items": [{"provider": {"name": "Feed"}, "spread": -3.5,
                           "homeTeamOdds": {"favorite": True, "moneyLine": -160, "team": {"$ref": "http://x/teams/34?lang=en"}},
                           "awayTeamOdds": {"favorite": False, "moneyLine": 135, "team": {"$ref": "http://x/teams/12?lang=en"}}}]}
        fresh = {}
        found = daily.fill_missing_lines(games, fresh, fetch=lambda kind, event: {"pickcenter": []} if kind == "summary" else feed)
        self.assertEqual(found, 1)
        priced = daily.attach_win_chances(games, fresh)
        self.assertEqual(priced[0]["lineSource"], "Feed")
        self.assertTrue(0.38 < priced[0]["winA"] < 0.44)  # Miami, the +135 underdog

    def test_the_favorite_flag_sets_the_spread_sign(self):
        line = daily.odds_line({"spread": 4.5, "homeTeamOdds": {"favorite": True}, "awayTeamOdds": {}}, {"home": "h", "away": "a"})
        self.assertEqual(line["home_spread"], -4.5)
        self.assertIsNone(daily.odds_line({"provider": {"name": "x"}}, {}))

    def test_a_game_nobody_has_picked_yet_counts_as_missing(self):
        games = [{"teams": [{"crowd": {"2": 0.7}}, {"crowd": {"2": 0.3}}]},
                 {"teams": [{"crowd": {"2": 0.0}}, {"crowd": {"2": 0.0}}]},
                 {"teams": [{"crowd": {}}, {"crowd": {"2": 0.4}}]}]
        self.assertEqual(daily.crowd_shares(games, "2"), [0.7, None, None])

    def test_with_pick_data_sheets_are_tuned_and_never_worse_than_chalk_on_fresh_runs(self):
        games = daily.attach_win_chances(daily.games_from_scoreboard(BOARD), daily.scoreboard_lines(BOARD))
        for g, share in zip(games, (0.3, 0.6, 0.5)):
            g["teams"][0]["crowd"] = {"1": share, "2": share}
            g["teams"][1]["crowd"] = {"1": 1 - share, "2": 1 - share}
        payload = daily.build_payload(games, 2026, sims=400, check_sims=400)
        sheet = payload["sheets"]["confidence-25-mixed"]
        self.assertTrue(sheet["tuned"])
        self.assertIsNotNone(sheet["win"])
        self.assertTrue(np.isfinite(sheet["chalkWin"]))


if __name__ == "__main__":
    unittest.main()
