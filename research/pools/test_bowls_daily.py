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


def prop(name, spread, away, home, event_id, lines=(None, None), ids=None):
    """A Bowl Mania proposition shaped like the Dec 2026 challenge."""
    ids = ids or (int(event_id) * 10 + 1, int(event_id) * 10 + 2)
    def outcome(abbr, sub, competitor, line):
        maps = [{"type": "COMPETITOR_ID", "value": str(competitor)}, {"type": "EVENT_ID", "value": event_id}]
        if line is not None:
            maps.append({"type": "BETTING_LINE", "value": str(line)})
        return {"id": f"{event_id}-{abbr}", "abbrev": abbr, "name": abbr.title(), "subType": sub, "mappings": maps,
                "choiceCounters": [{"scoringFormatId": 1, "percentage": 0.5, "count": 10}]}
    return {"id": f"p{event_id}", "description": name, "name": f"{away} @ {home}", "status": "OPEN",
            "date": 1797976800000, "spread": spread,
            "possibleOutcomes": [outcome(away, "AWAY", ids[0], lines[0]), outcome(home, "HOME", ids[1], lines[1])]}


CHALLENGE = {"propositions": [
    prop("Gasparilla Bowl", -15.5, "CIN", "ALA", "11"),                       # spread only: home Alabama favored
    prop("New Orleans Bowl", 1.5, "UL", "JXST", "12"),                        # spread only: away Louisiana favored
    prop("CFP First Round Game", -20.5, "BOIS", "TEX", "13", lines=(850, -1450)),
    prop("College Football Playoff Quarterfinal", -0.5, "IOWA/TEN", "ND", "14"),
    prop("College Football Playoff Semifinal", -0.5, "Rose Bowl Winner", "Peach Bowl Winner", "15", ids=(-2, -1)),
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


    def test_bowl_mania_spread_prices_bowls_with_no_other_line(self):
        games = daily.games_from_bowlmania(CHALLENGE)
        self.assertEqual([g["id"] for g in games], ["11", "12", "13"])  # undecided playoff games left out
        games = daily.attach_win_chances(games, {})
        by_id = {g["id"]: g for g in games}
        # Spreads are from the home team's side: Alabama -15.5 at home, Louisiana favored on the road.
        self.assertEqual(by_id["11"]["lineSource"], "ESPN Bowl Mania spread")
        self.assertTrue(1 - by_id["11"]["winA"] > 0.8)  # team A is Cincinnati, the away underdog
        self.assertTrue(0.5 < by_id["12"]["winA"] < 0.6)  # team A is Louisiana, home team +1.5
        # A moneyline still wins over the spread.
        self.assertEqual(by_id["13"]["lineSource"], "ESPN Bowl Mania")
        self.assertTrue(by_id["13"]["winA"] < 0.15)

    def test_a_scoreboard_line_wins_over_bowl_mania_spread(self):
        games = daily.games_from_bowlmania(CHALLENGE)
        alabama = games[0]["teams"][1]["id"]
        fresh = {"11": {"home": alabama, "away": games[0]["teams"][0]["id"], "home_ml": None, "away_ml": None,
                        "home_spread": -10.0, "provider": "Book"}}
        game = daily.attach_win_chances(games, fresh)[0]
        self.assertEqual(game["lineSource"], "ESPN spread")
        self.assertAlmostEqual(game["winA"], daily.engine.spread_win_chance(10.0))

if __name__ == "__main__":
    unittest.main()
