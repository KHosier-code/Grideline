import itertools, json, sys
import numpy as np, pandas as pd
from game2_kalman import load_games, kalman, predictive_loglik
D = sys.argv[1]
games = load_games(D); tg = pd.read_parquet('kf_teamgames.parquet')
SCALE = {"epa": 0.08, "wepa": 0.08, "pass_epa": 0.12, "rush_epa": 0.06, "success": 0.03, "pts": 4.0}
best = {}
for metric, s in SCALE.items():
    res = []
    for qm, sm, rho in itertools.product([0.05, 0.1, 0.2, 0.35], [0.3, 0.6, 0.9], [0.4, 0.6, 0.8]):
        params = (s, qm * s, rho, sm * s)
        mse = predictive_loglik(games, tg, metric, params, range(2020, 2025))
        res.append((mse, params))
    res.sort()
    best[metric] = res[0][1]
    print(metric, "best", res[0], "worst", res[-1][0], "2nd", res[1])
json.dump(best, open("kf_best.json", "w"))
